# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""The ``buttereye`` command (SCOPE §4.1) over FakeCore: commands, ``--json``,
exit codes, and no Qt in the CLI process."""

from __future__ import annotations

import asyncio
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from buttereye import cli
from buttereye.core.testing import FakeCore


def opener(scenario: str, after_open: Any = None) -> Any:
    fake = FakeCore.for_scenario(scenario)

    async def open_fake(paths: Any) -> Any:
        core = await fake.open(paths)
        if after_open is not None:
            asyncio.get_running_loop().create_task(after_open(core))
        return core

    return open_fake


def run(*argv: str, scenario: str = "all_ready", after_open: Any = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), opener=opener(scenario, after_open), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def doc(text: str) -> dict[str, Any]:
    d = json.loads(text)
    assert d["v"] == cli.JSON_VERSION
    return d  # type: ignore[no-any-return]


def test_version_and_usage() -> None:
    code, out, _ = run("--version")
    assert code == 0 and out.startswith("ButterEye ") and "Affero" in out
    code, out, _ = run()
    assert code == cli.EXIT_USAGE and "COMMAND" in out
    code, _, _ = run("bench", "--fps", "zero")
    assert code == cli.EXIT_USAGE


def test_doctor_human_and_json() -> None:
    code, out, _ = run("doctor")
    assert code == 0 and "blocking" in out
    code, out, _ = run("doctor", "--json")
    d = doc(out)
    assert code == 0 and d["command"] == "doctor" and d["ok"] is True
    assert isinstance(d["data"]["findings"], list)


def test_doctor_blocking_exits_3() -> None:
    code, out, _ = run("doctor", "--json", scenario="blocking_mpv")
    assert code == cli.EXIT_BLOCKING
    assert doc(out)["ok"] is False


def test_unimplemented_command_says_so() -> None:
    code, _, err = run("attach", "--socket", "/tmp/x")
    assert code == 1 and "BE-9001" in err
    code, out, _ = run("detach", "--orphans", "--json")
    d = doc(out)
    assert code == 1 and d["ok"] is False and d["error"]["code"] == "BE-9001"


def test_profiles_list_and_explain() -> None:
    code, out, _ = run("profiles", "list", "--json")
    d = doc(out)
    assert code == 0 and any(p["id"] == "quality" for p in d["data"]["profiles"])
    code, out, _ = run("profiles", "explain", "--fps", "24000/1001", "--height", "2160")
    assert code == 0 and "→ profile" in out


def test_plugins_models_clean_licence() -> None:
    for argv in (("plugins",), ("models",), ("clean", "--dry-run"), ("licence",)):
        code, out, _ = run(*argv, "--json")
        assert code == 0, argv
        assert doc(out)["command"] == argv[0]
    code, out, _ = run("licence")
    assert "Third-party components" in out and "Affero" in out


def test_bench_prints_the_core_s_notices() -> None:
    """A failed in-mpv pass is reported as a Notice; the table alone showed the
    vspipe speed with "real time: no", which reads like a slow engine."""
    from buttereye.core.events import Notice
    from buttereye.core.types import Msg

    async def once_benching(core: Any) -> None:
        while not core.fake_call_count("bench"):
            await asyncio.sleep(0)
        core.fake_emit(Notice(Msg("In-mpv speed of mvgpu could not be measured")))

    code, out, _ = run("bench", scenario="bench_results", after_open=once_benching)
    assert code == 0 and "In-mpv speed of mvgpu could not be measured" in out


def test_bench_runs_and_lists() -> None:
    code, out, _ = run("bench", "--json", scenario="bench_results")
    d = doc(out)
    assert code == 0 and d["data"]["measurements"]
    code, out, _ = run("bench", "--history", scenario="bench_results")
    assert code == 0 and "recommended" in out


@pytest.mark.parametrize("has_report", [False, True])
def test_bench_runs_the_checks_first_without_a_report(has_report: bool) -> None:
    """Which GPU a run is saved under, and whether TensorRT has an NVIDIA GPU,
    come from the doctor report; a CLI process starts without one."""
    fake = FakeCore.for_scenario("bench_results")
    opened: list[Any] = []

    async def open_fake(paths: Any) -> Any:
        core = await fake.open(paths)
        if not has_report:
            core._report = None
        opened.append(core)
        return core

    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["bench", "--json"], opener=open_fake, stdout=out, stderr=err) == 0
    assert opened[0].fake_call_count("doctor") == (0 if has_report else 1)


def test_render_follows_the_job_to_the_end(tmp_path: Path) -> None:
    src = tmp_path / "film.mkv"
    src.write_bytes(b"x")
    code, out, _ = run("render", str(src), "--json")
    d = doc(out)
    assert code == 0 and d["data"]["state"] == "succeeded"
    assert d["data"]["spec"]["output"] == str(tmp_path / "film.smooth.mkv")


def test_render_hands_the_core_absolute_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """vspipe and ffmpeg run in another directory: a relative source failed every
    render with "Can't open" (BE-4005, measured on the M2)."""
    (tmp_path / "film.mkv").write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    code, out, _ = run("render", "film.mkv", "-o", "out.mkv", "--json")
    spec = doc(out)["data"]["spec"]
    assert code == 0
    assert spec["source"] == str(tmp_path / "film.mkv")
    assert spec["output"] == str(tmp_path / "out.mkv")


def test_play_stays_until_the_session_ends(tmp_path: Path) -> None:
    video = tmp_path / "film.mkv"
    video.write_bytes(b"x")

    async def detach_soon(core: Any) -> None:
        for _ in range(100):
            await asyncio.sleep(0.05)
            sessions = await core.sessions()
            if sessions:
                await core.detach(sessions[0].sid)
                return

    code, out, _ = run("play", str(video), after_open=detach_soon)
    assert code == 0 and "Playing film.mkv" in out and "mpv closed" in out


def test_play_refused_without_live_play(tmp_path: Path) -> None:
    video = tmp_path / "film.mkv"
    video.write_bytes(b"x")
    code, _, err = run("play", str(video), scenario="fresh_box")
    assert code != 0 and err


def test_json_values_are_plain() -> None:
    from fractions import Fraction

    from buttereye.core.types import BackendId, Msg

    assert cli.plain({"r": Fraction(24000, 1001), "b": BackendId.MVTOOLS, "m": Msg("Hi")}) == {
        "r": "24000/1001",
        "b": "mvtools",
        "m": "Hi",
    }


def test_cli_imports_no_qt() -> None:
    code = (
        "import sys, buttereye.cli;"
        "assert not [m for m in sys.modules if m.startswith(('PySide6', 'shiboken6'))]"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.parametrize("argv", [("doctor", "-q"), ("plugins", "-q")])
def test_quiet_prints_nothing_on_success(argv: tuple[str, ...]) -> None:
    code, out, _ = run(*argv)
    assert code == 0 and out == ""


def test_render_depth_choice(tmp_path: Path) -> None:
    src = tmp_path / "film.mkv"
    src.write_bytes(b"x")
    code, out, _ = run("render", str(src), "--depth", "10", "--json")
    spec = doc(out)["data"]["spec"]
    assert code == 0 and spec["depth"] == "10" and spec["ten_bit"] is True
    code, out, _ = run("render", str(src), "--overwrite", "--json")
    spec = doc(out)["data"]["spec"]
    assert spec["depth"] == "source" and spec["ten_bit"] is False  # the settings' default
    code, out, _ = run("render", str(src), "--overwrite")
    assert "-bit). Ctrl+C cancels." in out
    code, _, _ = run("render", str(src), "--depth", "16")
    assert code == cli.EXIT_USAGE


def test_doctor_report(tmp_path: Path) -> None:
    dest = tmp_path / "r.tar.gz"
    code, out, _ = run("doctor", "--report", str(dest))
    assert code == cli.EXIT_OK and "Nothing was sent" in out
    code, out, _ = run("doctor", "--report", str(dest), "--json", "--include-names")
    assert code == cli.EXIT_OK and doc(out)["data"] == {"path": str(dest), "redacted": False}
    dest.write_text("mine")
    code, _, err = run("doctor", "--report", str(dest))
    assert code == cli.EXIT_USAGE and "BE-4008" in err and dest.read_text() == "mine"
