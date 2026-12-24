# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""``doctor --report``: what the archive holds, and what it never holds."""

from __future__ import annotations

import dataclasses
import json
import os
import tarfile
from pathlib import Path

import pytest

from buttereye.core.api import ButterEye
from buttereye.core.errors import ButterEyeError
from buttereye.core.testing import scenarios as sc
from buttereye.core.types import Paths, Rule, RuleMatch

TITLE = "Zanzibar Heist (2024) - part 1.mkv"


def _read(path: Path) -> dict[str, str]:
    with tarfile.open(path, "r:gz") as tar:
        out = {}
        for m in tar.getmembers():
            assert (m.uid, m.gid, m.uname, m.gname) == (0, 0, "", "")
            f = tar.extractfile(m)
            assert f is not None
            out[m.name.removeprefix("buttereye-report/")] = f.read().decode()
    return out


async def _core(tmp: Path) -> tuple[ButterEye, Paths]:
    paths = sc.fake_paths(tmp)
    core = await ButterEye.open(paths)
    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    (paths.logs_dir / "gui.log").write_text(
        "2026-11-04 22:54:49,704 INFO buttereye-core buttereye.core.mpvctl.session: "
        f"{TITLE}: smoothing 23.98 → 47.959 fps\n", "utf-8"
    )  # fmt: skip
    (paths.logs_dir / "mpv-ab.log").write_text(
        "[demux] Zanzibar Heist (2024) - part 1 is odd\nExiting... (Quit)\n", "utf-8"
    )
    (paths.logs_dir / "render-j1.log").write_text(f"/mnt/films/{TITLE}: Input/output error\n")
    return core, paths


async def test_redacted_report(tmp_path: Path) -> None:
    core, paths = await _core(tmp_path)
    try:
        load = await core.load_config()
        cfg = load.config
        rule = Rule(RuleMatch(path_glob="*/Zanzibar/**"), cfg.profiles[0].id)
        await core.save_config(
            dataclasses.replace(cfg, rules=(rule, *cfg.rules)), expected_revision=load.revision
        )
        for private in ("engines/x.engine", "mpv.conf"):
            p = paths.data_dir / private
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("never included")
        if hasattr(os, "symlink") and os.name != "nt":
            (paths.logs_dir / "mpv-link.log").symlink_to(paths.data_dir / "mpv.conf")
        dest = tmp_path / "r.tar.gz"
        assert await core.report_bundle(dest).result() == dest
    finally:
        await core.close(cancel_jobs=True)
    files = _read(dest)
    everything = "\n".join([*files, *files.values()])
    assert "zanzibar" not in everything.lower()
    assert str(Path.home()) not in everything
    assert "never included" not in everything
    assert "<file-1>.mkv: smoothing 23.98" in files["logs/gui.log"]
    assert files["logs/mpv-ab.log"].startswith("[demux] <file-1> is odd\nExiting")
    assert files["logs/render-j1.log"] == "<path>/<file-1>.mkv: Input/output error\n"
    assert json.loads(files["settings.json"])["rules"][0]["match"]["path_glob"] == "<path pattern>"
    assert "What happened instead?" in files["report.txt"]
    assert "The checks had not run" in files["report.txt"]
    assert not list(tmp_path.glob(".r.tar.gz*"))
    if os.name != "nt":
        assert dest.stat().st_mode & 0o777 == 0o600


async def test_report_with_names_says_so(tmp_path: Path) -> None:
    core, _paths = await _core(tmp_path)
    try:
        dest = await core.report_bundle(tmp_path / "r.tar.gz", redact=False).result()
    finally:
        await core.close(cancel_jobs=True)
    files = _read(dest)
    assert TITLE in files["logs/gui.log"]
    assert "CONTAINS FILE NAMES" in files["report.txt"]


async def test_no_logs_when_opted_out(tmp_path: Path) -> None:
    core, _paths = await _core(tmp_path)
    try:
        load = await core.load_config()
        general = dataclasses.replace(load.config.general, keep_logs=False)
        await core.save_config(
            dataclasses.replace(load.config, general=general), expected_revision=load.revision
        )
        dest = await core.report_bundle(tmp_path / "r.tar.gz").result()
    finally:
        await core.close(cancel_jobs=True)
    assert not [n for n in _read(dest) if n.startswith("logs/")]


async def test_a_folder_that_is_missing(tmp_path: Path) -> None:
    core, _paths = await _core(tmp_path)
    try:
        with pytest.raises(ButterEyeError) as err:
            await core.report_bundle(tmp_path / "gone" / "r.tar.gz").result()
    finally:
        await core.close(cancel_jobs=True)
    assert "couldn't be saved" in err.value.cause.key
