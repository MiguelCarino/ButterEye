# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""The bug report: one .tar.gz the user saves and attaches themselves (SCOPE §2).

Nothing is sent. File names, folders and the user's name are taken out by
default (``core.redact``). TensorRT engines, ``mpv.conf`` and the generated
scripts are never read. What is in the archive is listed in its ``report.txt``.
"""

from __future__ import annotations

import asyncio
import dataclasses
import enum
import errno
import gzip
import io
import json
import logging
import os
import platform
import sys
import tarfile
import time
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

import buttereye
from buttereye.core import capabilities, filelog
from buttereye.core.errors import ButterEyeError, ErrorCode
from buttereye.core.i18n import render
from buttereye.core.ops import OpContext
from buttereye.core.redact import Redactor
from buttereye.core.types import (
    BackendId,
    Config,
    DoctorReport,
    Msg,
    Paths,
    RenderJobState,
    SessionSnapshot,
    Severity,
)

if TYPE_CHECKING:
    from buttereye.core.api import ProviderContext

_log = logging.getLogger(__name__)

#: log files per kind (newest first), and how much of the end of each
LOGS: tuple[tuple[str, int], ...] = (
    ("gui.log*", 3),
    ("mpv-*.log", 5),
    ("render-*.log", 5),
    ("engine-*.log", 3),
    ("setup-*.log", 2),
)
LOG_LINES = 4000
LOG_BYTES = 512 * 1024

_ORDER = (Severity.BLOCKING, Severity.DEGRADED, Severity.INFO, Severity.OK)


def plain(value: Any) -> Any:
    """JSON-safe form of core values."""
    if isinstance(value, Msg):
        return render(value)
    if isinstance(value, ErrorCode):
        return value.code
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, ButterEyeError):
        return {"code": value.code.code, "cause": render(value.cause), "detail": value.detail}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(plain(k)): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [plain(v) for v in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (Path, Fraction)):
        return str(value)
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _config(cfg: Config, *, redact: bool) -> Any:
    data = plain(cfg)
    if redact:
        for rule in data["rules"]:
            if rule["match"].get("path_glob"):
                rule["match"]["path_glob"] = "<path pattern>"
        # keys this version doesn't know: their meaning, so their privacy, is unknown
        data["unknown"] = sorted(data["unknown"])
    return data


def _log_files(paths: Paths) -> list[Path]:
    out: list[Path] = []
    for pattern, count in LOGS:
        found: list[tuple[float, Path]] = []
        for p in paths.logs_dir.glob(pattern):
            try:
                if p.is_file() and not p.is_symlink():
                    found.append((p.stat().st_mtime, p))
            except OSError:
                continue
        out += [p for _t, p in sorted(found, reverse=True)[:count]]
    return out


def _system() -> list[str]:
    name = platform.platform()
    try:
        name = f"{platform.freedesktop_os_release()['PRETTY_NAME']} ({name})"
    except OSError, KeyError:
        pass
    rows = [
        ("ButterEye", buttereye.__version__),
        ("System", name),
        ("Machine", platform.machine()),
        ("Python", sys.version.split()[0]),
        ("Session", " ".join(
            os.environ.get(v, "") for v in ("XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP")
        ).strip()),
        ("Language", os.environ.get("LANG", "")),
    ]  # fmt: skip
    return [f"{k}: {v}" for k, v in rows if v]


def _checks(report: DoctorReport | None) -> list[str]:
    if report is None:
        return ["The checks had not run. Open the System page and press F5, then try again."]
    out: list[str] = []
    for f in sorted(report.findings, key=lambda f: _ORDER.index(f.severity)):
        code = f" ({f.code.code})" if f.code is not None else ""
        tag = " (experimental)" if f.experimental else ""
        out.append(f"[{f.severity.value}] {f.section.value}: {render(f.title)}{code}{tag}")
        if f.severity is Severity.OK:
            continue
        for label, msg in (("Cause", f.cause), ("Fix", f.fix)):
            if render(msg):
                out.append(f"  {label}: {render(msg)}")
        out += [f"  > {e}" for e in f.evidence]
    hw = report.hardware
    out += ["", f"CPU threads: {hw.cpu_threads}"]
    out += [f"GPU: {g.name}, driver {g.driver or 'unknown'}" for g in hw.gpus]
    out += [f"Vulkan: {d.name} ({d.device_type})" for d in hw.vulkan]
    return out


def _engine(backend: BackendId | None) -> str:
    if backend is None:
        return ""
    return backend.value + (" (experimental)" if backend is BackendId.RIFE_TRT else "")


def _activity(
    sessions: tuple[SessionSnapshot, ...], jobs: tuple[RenderJobState, ...]
) -> list[str]:
    out: list[str] = []
    for s in sessions:
        src = s.source
        facts = [
            f"{src.width}x{src.height} {float(src.fps):.3f} fps" if src else "",
            src.hdr_class.value if src else "",
            s.filter.value,
            _engine(s.backend),
            s.health.value + (f" {s.health_code.code}" if s.health_code else ""),
            filelog.exit_words(s.exit_code) if s.exit_code is not None else "",
        ]  # fmt: skip
        out.append(f"Player {s.sid}: {s.title}: " + ", ".join(f for f in facts if f))
    for j in jobs:
        err = f", {j.error.code.code}: {render(j.error.cause)}" if j.error is not None else ""
        out.append(f"Copy {j.id}: {j.spec.source.name}: {j.spec.encoder}, {j.state.value}{err}")
    return out or ["No video or copy since ButterEye started."]


def _collect(
    paths: Paths,
    report: DoctorReport | None,
    cfg: Config | None,
    sessions: tuple[SessionSnapshot, ...],
    jobs: tuple[RenderJobState, ...],
    *,
    redact: bool,
) -> dict[str, str]:
    """Archive member -> its text."""
    red = Redactor(paths) if redact else None
    if red is not None:
        for s in sessions:
            red.learn(s.title)
            if s.source is not None:
                red.learn(s.source.path)
        for j in jobs:
            red.learn(os.fspath(j.spec.source))
            red.learn(os.fspath(j.spec.output))

    logs: dict[str, str] = {}
    if cfg is None or cfg.general.keep_logs:  # opted out of logs: none are handed on
        # gui.log comes first: the titles in it are then known in the other logs
        for p in _log_files(paths):
            lines = filelog.tail(p, lines=LOG_LINES, max_bytes=LOG_BYTES)
            if red is not None:
                if p.name.startswith("gui.log"):
                    lines = red.app_log(lines)
                else:
                    lines = red.tool_log(lines, mpv=p.name.startswith("mpv-"))
            if lines:
                logs[f"logs/{p.name}"] = "\n".join(lines) + "\n"

    def dump(value: Any) -> str:
        data = plain(value)
        return json.dumps(red.value(data) if red else data, ensure_ascii=False, indent=1) + "\n"

    files: dict[str, str] = {}
    if report is not None:
        files["checks.json"] = dump(report)
    if cfg is not None:
        files["settings.json"] = dump(_config(cfg, redact=redact))
    try:
        files["speed-tests.json"] = dump(json.loads(paths.bench_file.read_text("utf-8")))
    except OSError, ValueError:
        pass
    files |= logs

    privacy = (
        "File names, folders, your user name and your computer's name were taken out\n"
        "automatically. Please look through the files before you share them."
        if redact
        else "THIS REPORT CONTAINS FILE NAMES AND FOLDERS, as you chose."
    )
    text = [
        "ButterEye bug report",
        time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "",
        privacy,
        "Nothing was sent anywhere.",
        "",
        "== Please fill in ==",
        "What did you do?",
        "",
        "What did you expect?",
        "",
        "What happened instead?",
        "",
    ]
    body = ["== System ==", *_system(), "", "== Checks ==", *_checks(report), ""]
    body += ["== Videos and copies ==", *_activity(sessions, jobs), ""]
    text += red.text("\n".join(body)).split("\n") if red else body
    text += ["== Files ==", "report.txt", *files]
    return {"report.txt": "\n".join(text) + "\n", **files}


def _write(tmp: Path, dest: Path, files: Mapping[str, str]) -> None:
    now = int(time.time())
    # no user, group or file name in the archive's own headers
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with (
        os.fdopen(fd, "wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=now) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar,
    ):
        for name, text in files.items():
            data = text.encode("utf-8", "replace")
            info = tarfile.TarInfo(f"buttereye-report/{name}")
            info.size, info.mtime, info.mode = len(data), now, 0o644
            tar.addfile(info, io.BytesIO(data))
    os.replace(tmp, dest)


async def _ask(ctx: ProviderContext, module: str, attr: str) -> tuple[Any, ...]:
    fn = capabilities.resolve(capabilities.ProviderRef("buttereye.core." + module, attr))
    if fn is None:
        return ()
    try:
        return tuple(await fn(ctx))
    except Exception:  # a broken part must not stop the report about it
        _log.warning("report: %s.%s failed", module, attr, exc_info=True)
        return ()


async def bundle(ctx: ProviderContext, dest: Path, *, redact: bool, op: OpContext) -> Path:
    """Write the report to ``dest`` (replaced if it exists) and return it."""
    op.report(Msg("Collecting logs"), done=0, total=2)
    live = await _ask(ctx, "mpvctl.session", "sessions")
    ended = await _ask(ctx, "mpvctl.session", "recent_sessions")
    sessions = tuple({s.sid: s for s in (*ended, *live)}.values())
    jobs = await _ask(ctx, "render.jobs", "jobs")
    try:
        cfg: Config | None = ctx.config()
    except ButterEyeError:
        cfg = None
    files = await asyncio.to_thread(
        _collect, ctx.paths, ctx.last_report(), cfg, sessions, jobs, redact=redact
    )
    op.report(Msg("Writing the report"), done=1, total=2)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.part")
    op.add_partial(tmp)
    try:
        await asyncio.to_thread(_write, tmp, dest, files)
    except OSError as exc:
        full = exc.errno == errno.ENOSPC
        raise ButterEyeError(
            ErrorCode.NO_SPACE if full else ErrorCode.INTERNAL,
            Msg("The report couldn't be saved: {error}", {"error": exc.strerror or str(exc)}),
            Msg("Choose another folder and try again."),
            detail=str(exc),
        ) from exc
    op.keep(tmp)
    return dest


__all__ = ["bundle", "plain"]
