# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""The simple window and the Details dialog (docs/design/GUI.md §12).

Over FakeCore: the three choices become one ``simple`` profile with a single
catch-all rule; live sessions get ``apply_profile``; the switch drives
``set_interpolation``; rows follow sessions and events in plain words (no
error codes); GPU choices hide when RIFE can't run; a first run sets up and
starts the speed test silently; Details has four tabs; accessibility and the
dark palette.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from buttereye.core import api as core_api
from buttereye.core.api import (
    BackendId,
    BypassReason,
    ErrorCode,
    FilterState,
    HdrClass,
    Health,
    HealthChanged,
    Msg,
    Notice,
    Rule,
    RuleMatch,
    Section,
    SessionEnded,
    SessionId,
    Severity,
    Target,
    TargetKind,
    osapi,
)
from buttereye.core.testing import scenarios as sc
from buttereye.gui import app as gui_app
from buttereye.gui import simple_window as sw
from buttereye.gui import theme
from buttereye.gui.details_dialog import TABS, DetailsDialog
from tests.gui.helpers import fake_core
from tests.gui.test_a11y_sweep import check_names_and_buddies, check_tab_cycle
from tests.gui.test_sessions_page import in_core

CODE = re.compile(r"BE-\d+")

Make = Callable[..., Any]
#: three weeks after the scenarios' speed test (2026-10-07): current, not stale
NOW = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sw, "_now", lambda: NOW)


@pytest.fixture
def make_simple(qtbot: Any, make_bridge: Make, tmp_path: Path) -> Make:
    def factory(scenario: Any = "all_ready", *, ready: bool = True, **kw: Any) -> Any:
        bridge = make_bridge(scenario)
        settings = QSettings(str(tmp_path / f"gui-{id(bridge)}.ini"), QSettings.Format.IniFormat)
        kw.setdefault("auto_bench", False)
        win = sw.SimpleWindow(bridge, settings, log_path=tmp_path / "gui.log", **kw)
        qtbot.addWidget(win, before_close_func=_force_close)
        win.show()
        qtbot.waitExposed(win)
        if ready:
            qtbot.waitUntil(lambda: win.status_text() == "Ready.", timeout=5000)
        return win

    return factory


def _force_close(win: Any) -> None:
    win._may_close = True
    if win.details is not None:
        win.details.close()


def calls(win: Any, name: str) -> list[Any]:
    return [c for c in fake_core(win.bridge).fake_calls if c.name == name]


def saved(win: Any) -> Any:
    return calls(win, "save_config")[-1].args[0]


def pick(combo: Any, key: str) -> None:
    i = combo.findData(key)
    assert i >= 0, key
    combo.setCurrentIndex(i)


def texts(root: QWidget) -> list[str]:
    out = [w.text() for w in root.findChildren(QLabel) if w.isVisibleTo(root)]
    out += [w.accessibleName() for w in root.findChildren(QWidget) if w.isVisibleTo(root)]
    return out


# ---------------------------------------------------------------------------
# pure helpers
# ---------------------------------------------------------------------------


def test_profile_mapping() -> None:
    p = sw.simple_profile("best", "x2")
    assert (p.id, p.name, p.builtin) == ("simple", "ButterEye", False)
    assert (p.backend, p.model) == (BackendId.RIFE_NCNN, "rife-v4.26_ensembleFalse")
    assert (p.sc_threshold, p.buffered_frames, p.concurrent_frames, p.hdr) == (
        0.12,
        None,
        None,
        "skip",
    )
    assert sw.simple_profile("light", "x2").model == "rife-v4.22_lite_ensembleFalse"
    assert sw.simple_profile("cpu", "x2").backend is BackendId.MVTOOLS
    assert sw.simple_profile("auto", "x2").backend == "auto"
    assert sw.target_for("x2") == Target(TargetKind.X2)
    assert sw.target_for("fps60") == Target(TargetKind.FPS, Fraction(60))
    assert sw.target_for("display") == Target(TargetKind.DISPLAY)
    assert sw.target_for("display-max") == Target(TargetKind.DISPLAY_MAX)
    for key in ("x2", "fps60", "display", "display-max"):
        assert sw.target_key(sw.target_for(key)) == key
    for key in ("auto", "best", "light", "fast-gpu", "cpu"):
        assert sw.smoothness_key(sw.simple_profile(key, "x2")) == key
    fast = sw.simple_profile("fast-gpu", "x2", trt=True)  # TensorRT never applies to it
    assert (fast.backend, fast.model) == (BackendId.MVGPU, None)


def test_text_helpers() -> None:
    assert sw.short_rate(Fraction(24000, 1001)) == "24"
    assert sw.short_rate(Fraction(120000, 1001)) == "120"
    assert sw.short_rate(59.94) == "60"
    assert sw.short_rate(143.856) == "144"
    assert sw.short_rate(25) == "25"
    assert sw.short_rate(12.5) == "12.5"
    assert sw.without_code("Only local files can be opened. (BE-3007)") == (
        "Only local files can be opened."
    )


def test_row_view_flags_uneven_pacing() -> None:
    """B3: 2x of 23.976 on a 60 Hz panel holds frames 1-1-1-2; the row says so
    when nothing more urgent is to be said. 24 -> 120 on 120 Hz is even."""
    active = sc.session(1)
    assert sw.row_view(active).notice == ""
    uneven = dataclasses.replace(active, target_fps=Fraction(48000, 1001), display_fps=60.0)
    assert sw.row_view(uneven).notice.startswith("47.952 fps doesn't divide evenly into your 60 Hz")
    assert core_api.pacing_notice(dataclasses.replace(uneven, filter=FilterState.OFF)) is None
    assert core_api.pacing_notice(dataclasses.replace(uneven, display_fps=None)) is None


def test_row_view_plain_words() -> None:
    active = sc.session(1)
    v = sw.row_view(active)
    assert (v.kind, v.word, v.rates) == ("ok", "Smooth", "24 → 120 fps")
    assert v.engine == "RIFE v4.26 on the GPU with Vulkan, full size 1920 × 1080"
    cpu = dataclasses.replace(active, backend=BackendId.MVTOOLS, model=None, mv_block=True)
    assert sw.row_view(cpu).engine == "MVTools on the CPU, fast block mode, full size 1920 × 1080"
    mvgpu = dataclasses.replace(active, backend=BackendId.MVGPU, model=None)
    assert sw.row_view(mvgpu).engine == "GPU motion vectors, full size 1920 × 1080"
    assert active.source is not None
    trt = dataclasses.replace(
        active,
        backend=BackendId.RIFE_TRT,
        model="rife-v4.22_lite_ensembleFalse",
        smooth_size=(1280, 720),
        source=dataclasses.replace(active.source, hdr_class=HdrClass.HDR10),
    )
    assert sw.row_view(trt).engine == (
        "RIFE v4.22 lite on the GPU with TensorRT, smoothed at 1280 × 720, scaled up, HDR10"
    )
    # the screen's size is not a step down, and the row does not call it one
    fit = dataclasses.replace(active, smooth_size=(2560, 1440), smooth_at_screen=True)
    assert sw.row_view(fit).engine == (
        "RIFE v4.26 on the GPU with Vulkan, smoothed at your screen's size, 2560 × 1440"
    )
    off = sc.session(2, filter=FilterState.OFF)
    v = sw.row_view(off)
    assert (v.kind, v.word, v.paused, v.rates) == ("off", "Paused", True, "24 fps")
    assert (
        v.engine == ""
        and v.notice == "Smoothing is paused for this video. Resume turns it back on."
    )
    for snap in sc.get("live_bypassed_each").sessions:
        v = sw.row_view(snap)
        assert v.word and v.kind
        assert not CODE.search(" ".join((v.word, v.rates, v.engine, v.notice)))
    stalled = sc.session(3, filter=FilterState.ROLLED_BACK, health=Health.STALLED)
    v = sw.row_view(stalled)
    assert v.word == "Not smoothed" and v.notice and v.kind == "degraded"


# ---------------------------------------------------------------------------
# settings -> config
# ---------------------------------------------------------------------------


def test_startup_adopts_the_simple_profile(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready")
    qtbot.waitUntil(lambda: bool(calls(win, "save_config")))
    cfg = saved(win)
    assert cfg.rules == (Rule(RuleMatch(), "simple"),)
    simple = [p for p in cfg.profiles if p.id == "simple"]
    assert simple == [sw.simple_profile("auto", "x2")]
    builtins = {p.id for p in cfg.profiles if p.builtin}
    assert builtins == {p.id for p in sc.builtin_profiles()}
    assert calls(win, "save_config")[-1].kwargs["expected_revision"] == "rev-1"
    assert win.smooth_combo.currentData() == "auto"
    assert win.target_combo.currentData() == "x2"


def test_choices_save_one_profile(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) == 1)
    pick(win.smooth_combo, "best")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) == 2)
    pick(win.target_combo, "fps60")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) == 3)
    cfg = saved(win)
    simple = [p for p in cfg.profiles if p.id == "simple"]
    assert simple == [sw.simple_profile("best", "fps60")]
    assert simple[0].target == Target(TargetKind.FPS, Fraction(60))
    assert cfg.rules == (Rule(RuleMatch(), "simple"),)
    # each save names the revision the previous one produced
    revs = [c.kwargs["expected_revision"] for c in calls(win, "save_config")]
    assert revs[0] == "rev-1" and len(set(revs)) == 3
    pick(win.target_combo, "display")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) == 4)
    assert sw.find_simple(saved(win)).target == Target(TargetKind.DISPLAY)  # type: ignore[union-attr]


def test_saved_config_shows_its_choices(make_simple: Make, qtbot: Any) -> None:
    base = sc.get("all_ready")
    cfg = sw.simple_config(base.config_load.config, sw.simple_profile("cpu", "fps60"))
    scenario = dataclasses.replace(base, config_load=sc.config_load(cfg))
    win = make_simple(scenario)
    assert win.smooth_combo.currentData() == "cpu"
    assert win.target_combo.currentData() == "fps60"
    assert calls(win, "save_config") == []  # already simple: nothing to write


def test_live_sessions_get_the_profile(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    qtbot.waitUntil(lambda: bool(calls(win, "apply_profile")))  # startup adoption
    before = len(calls(win, "apply_profile"))
    pick(win.smooth_combo, "light")
    qtbot.waitUntil(lambda: len(calls(win, "apply_profile")) > before)
    last = calls(win, "apply_profile")[-1]
    assert last.args == (SessionId("s1"), "simple")


def test_config_conflict_reloads_and_retries(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("config_conflict")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) == 2, timeout=5000)
    first, second = calls(win, "save_config")
    assert first.kwargs["expected_revision"] == "rev-1"
    assert second.kwargs["expected_revision"] == "rev-disk"
    assert sw.is_simple(second.args[0])
    assert calls(win, "load_config")  # reloaded after the conflict
    qtbot.waitUntil(lambda: win.config_load.revision not in ("rev-1", "rev-disk"))
    assert dict(second.args[0].unknown) == dict(
        sc.get("config_conflict").config_load.config.unknown
    )


# ---------------------------------------------------------------------------
# smooth switch, playing
# ---------------------------------------------------------------------------


def test_switch_drives_set_interpolation(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    assert win.smooth_switch.isChecked()
    win.smooth_switch.setChecked(False)
    qtbot.waitUntil(lambda: bool(calls(win, "set_interpolation")))
    assert calls(win, "set_interpolation")[-1].args == (SessionId("s1"), False)
    assert win.settings.value(sw.SMOOTH_KEY) in (False, "false")
    qtbot.waitUntil(lambda: win.rows[SessionId("s1")].view.paused)
    row = win.rows[SessionId("s1")]
    assert row.pause_button.text() == "Resume"
    assert row.pause_button.accessibleName().startswith("Resume smoothing for ")
    win.smooth_switch.setChecked(True)
    qtbot.waitUntil(lambda: calls(win, "set_interpolation")[-1].args == (SessionId("s1"), True))
    assert win.smooth_switch.accessibleName() == "Smooth motion"


def test_switch_off_new_videos_play_normally(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready")
    win.smooth_switch.setChecked(False)
    win.drop.fileChosen.emit(Path("/videos/movie.mkv"))
    qtbot.waitUntil(lambda: bool(calls(win, "play")))
    assert calls(win, "play")[0].kwargs["profile_id"] == "simple"
    qtbot.waitUntil(lambda: bool(calls(win, "set_interpolation")), timeout=3000)
    sid = calls(win, "set_interpolation")[0].args[0]
    assert calls(win, "set_interpolation")[0].args == (sid, False)
    qtbot.waitUntil(lambda: sid in win.rows)
    assert win.rows[sid].title.text() == "movie.mkv"


def test_open_button_and_ctrl_o_use_the_chooser(make_simple: Make, qtbot: Any) -> None:
    chosen: list[int] = []

    def chooser(_parent: QWidget) -> Path | None:
        chosen.append(1)
        return Path("/videos/clip.mkv")

    win = make_simple("all_ready", chooser=chooser)
    win.open_button.click()
    qtbot.waitUntil(lambda: bool(calls(win, "play")))
    win.act_open.trigger()
    qtbot.waitUntil(lambda: len(calls(win, "play")) == 2)
    assert len(chosen) == 2
    assert win.act_open.shortcut().toString() == "Ctrl+O"


def _copy_and_job(win: Any, qtbot: Any) -> Any:
    from buttereye.core.types import RenderJobSpec

    qtbot.waitUntil(lambda: SessionId("s1") in win.rows)
    spec = RenderJobSpec(Path("/videos/a.mkv"), Path("/videos/a.smooth.mkv"), "simple", "libx265")
    win.bridge.call(lambda core: core.render_enqueue(spec), owner=win, ok=lambda _j: None)
    qtbot.waitUntil(lambda: bool(win.job_rows), timeout=5000)
    return next(iter(win.job_rows.values()))


def test_copy_log_per_file(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    job_row = _copy_and_job(win, qtbot)
    clip = QApplication.clipboard()
    clip.clear()
    row = win.rows[SessionId("s1")]
    assert row.log_button.accessibleName() == "Copy the log for film.mkv"
    row.log_button.click()
    qtbot.waitUntil(lambda: "Session: s1" in clip.text(), timeout=5000)
    assert clip.text().startswith("ButterEye ") and "log for film.mkv" in clip.text()
    assert win.status_text() == "Log for film.mkv copied, without file names."
    assert job_row.log_button.accessibleName() == "Copy the log for a.smooth.mkv"
    job_row.log_button.click()
    qtbot.waitUntil(lambda: "log for a.smooth.mkv" in clip.text(), timeout=5000)
    assert [c.args[0] for c in calls(win, "job_log")] == [job_row.job.id]


def test_finish_the_copy_queues_the_spec_again_and_drops_the_row(
    make_simple: Make, qtbot: Any
) -> None:
    win = make_simple("live_active")
    job_row = _copy_and_job(win, qtbot)
    assert job_row.on_retry == win.retry_job  # the row can offer "Finish the copy"
    old = job_row.job
    win.retry_job(old)
    qtbot.waitUntil(lambda: bool(calls(win, "render_forget")), timeout=5000)
    enq = calls(win, "render_enqueue")
    assert len(enq) == 2 and enq[-1].args[0] == old.spec
    assert [c.args[0] for c in calls(win, "render_forget")] == [old.id]


def test_busy_window_fits_without_squashing(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    _copy_and_job(win, qtbot)
    qtbot.wait(100)
    # a playing video and a copy: the window grew to its content, nothing squashed
    qtbot.waitUntil(lambda: win.height() >= win.sizeHint().height(), timeout=5000)
    assert win.minimumSize().width() >= win.minimumSizeHint().width()
    win.resize(win.width(), win.minimumSize().height())
    snap = win.live_sessions[0]
    # more rows grow the window instead of squashing them (three videos and a copy
    # fit the 800 px test screen; the window never scrolls)
    for i in (2, 3):
        extra = dataclasses.replace(snap, sid=SessionId(f"s{i}"), title=f"film{i}.mkv")
        in_core(qtbot, win.bridge, lambda c, e=extra: c.fake_set_session(e))
    qtbot.waitUntil(lambda: len(win.rows) == 3, timeout=5000)
    qtbot.waitUntil(lambda: win.height() >= win.minimumSizeHint().height(), timeout=5000)


def test_hdr_row_turns_hdr_smoothing_on_and_off(make_simple: Make, qtbot: Any) -> None:
    from buttereye.core.types import BypassReason, FilterState, HdrClass

    win = make_simple("live_active")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    row = win.rows[sid]
    assert row.hdr_button.isHidden()  # SDR video: no HDR choice
    snap = win.live_sessions[0]
    assert snap.source is not None
    hdr_src = dataclasses.replace(snap.source, hdr_class=HdrClass.HDR10)
    skipped = dataclasses.replace(
        snap, source=hdr_src, filter=FilterState.BYPASSED, bypass=BypassReason.HDR_SKIP
    )
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(skipped))
    qtbot.waitUntil(lambda: not row.hdr_button.isHidden(), timeout=5000)
    assert row.hdr_button.text() == "Smooth HDR"
    assert row.hdr_button.accessibleName() == "Smooth HDR videos (experimental)"
    before = len(calls(win, "save_config"))
    row.hdr_button.click()
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) > before, timeout=5000)
    prof = sw.find_simple(saved(win))
    assert prof is not None and prof.hdr == "passthrough"
    assert win.status_text() == "HDR videos will be smoothed (experimental)."
    smoothed = dataclasses.replace(skipped, filter=FilterState.ACTIVE, bypass=None)
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(smoothed))
    qtbot.waitUntil(lambda: row.hdr_button.text() == "Play HDR as is", timeout=5000)
    n = len(calls(win, "save_config"))
    row.hdr_button.click()
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) > n, timeout=5000)
    prof = sw.find_simple(saved(win))
    assert prof is not None and prof.hdr == "skip"


def test_buttons_are_big_enough_and_dead_ones_hidden(make_simple: Make, qtbot: Any) -> None:
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QPushButton

    from buttereye.gui import theme

    theme.install(QApplication.instance())  # type: ignore[arg-type]
    win = make_simple("live_active")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    row = win.rows[sid]
    line = row.fontMetrics().height()
    for b in row.findChildren(QPushButton):
        if b.isVisibleTo(row):
            # WCAG 2.5.8 asks for 24 px; ButterEye's buttons are ~2 lines tall
            assert b.height() >= max(24, round(line * theme.BUTTON_MIN_LINES) - 1), b.text()
            assert b.font().capitalization() == QFont.Capitalization.MixedCase, b.text()
    snap = win.live_sessions[0]
    skipped = dataclasses.replace(
        snap, filter=FilterState.BYPASSED, bypass=BypassReason.NO_REALTIME
    )
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(skipped))
    qtbot.waitUntil(lambda: row.pause_button.isHidden(), timeout=5000)
    assert row.badge.text() == "Not smoothed"
    assert row.notice.text().startswith("Not smoothed: the speed test says")


def test_closed_player_keeps_its_row_and_log(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    snap = win.live_sessions[0]
    crashed = dataclasses.replace(snap, ended=True, exit_code=-11)
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(crashed))
    qtbot.waitUntil(lambda: sid in win.closed_rows, timeout=5000)
    row = win.closed_rows[sid]
    assert sid not in win.rows and win.live_sessions == ()
    assert row.badge.text() == "mpv crashed"
    assert row.notice.text().startswith("mpv crashed (stopped by SIGSEGV).")
    assert row.pause_button.isHidden() and row.let_go_button.isHidden()
    assert not row.log_button.isHidden() and not row.dismiss_button.isHidden()
    clip = QApplication.clipboard()
    clip.clear()
    row.log_button.click()
    qtbot.waitUntil(lambda: "Session: s1" in clip.text(), timeout=5000)
    row.dismiss_button.click()
    qtbot.waitUntil(lambda: sid not in win.closed_rows, timeout=5000)
    assert not win.playing.isVisible()


def test_let_go_removes_the_row(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    let_go = dataclasses.replace(win.live_sessions[0], ended=True, exit_code=None)
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(let_go))
    qtbot.waitUntil(lambda: sid not in win.rows, timeout=5000)
    assert sid not in win.closed_rows


def test_only_the_last_closed_rows_stay() -> None:
    assert sw.CLOSED_KEPT == 3
    snap = sc.session(1)
    assert sw.closed_words(dataclasses.replace(snap, ended=True, exit_code=0))[1] == "Closed"
    assert sw.closed_words(dataclasses.replace(snap, ended=True, exit_code=2))[1] == (
        "Closed with an error"
    )


def test_normal_close_leaves_no_row_but_more_logs_has_it(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    closed = dataclasses.replace(win.live_sessions[0], ended=True, exit_code=0)
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(closed))
    qtbot.waitUntil(lambda: sid not in win.rows, timeout=5000)
    assert sid not in win.closed_rows  # a normal close needs no row
    win.logs_button.click()
    qtbot.waitUntil(lambda: getattr(win, "logs_dialog", None) is not None, timeout=5000)
    dlg = win.logs_dialog
    assert [b.accessibleName() for b in dlg.buttons] == ["Copy the log for film.mkv"]
    clip = QApplication.clipboard()
    clip.clear()
    dlg.buttons[0].click()
    qtbot.waitUntil(lambda: "Session: s1" in clip.text(), timeout=5000)
    dlg.reject()


def test_settings_panel_saves_osd_and_logs(make_simple: Make, qtbot: Any) -> None:
    from buttereye.gui.settings_panel import SettingsPanel

    win = make_simple("live_active")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    panel = SettingsPanel(win.bridge)
    qtbot.addWidget(panel)
    qtbot.waitUntil(lambda: panel.load is not None, timeout=5000)
    assert panel.duration.currentData() == 1.0 and panel.keep_logs.isChecked()
    before = len(calls(win, "save_config"))
    panel.duration.setCurrentIndex(panel.duration.findData(-1.0))  # Always
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) > before, timeout=5000)
    assert saved(win).general.osd_seconds == -1.0
    n = len(calls(win, "save_config"))
    panel.items["size"].setChecked(True)
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) > n, timeout=5000)
    assert saved(win).general.osd_items == ("rates", "engine", "size")
    n = len(calls(win, "save_config"))
    panel.keep_logs.setChecked(False)  # opt out of logs
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) > n, timeout=5000)
    assert saved(win).general.keep_logs is False
    # the window follows: no log buttons, no More logs
    qtbot.waitUntil(lambda: win.logs_button.isHidden(), timeout=5000)
    assert win.rows[sid].log_button.isHidden()


def test_row_pause_and_let_go(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    row = win.rows[sid]
    assert row.pause_button.accessibleName() == "Pause smoothing for film.mkv"
    row.pause_button.click()
    qtbot.waitUntil(lambda: calls(win, "set_interpolation")[-1:] != [])
    assert calls(win, "set_interpolation")[-1].args == (sid, False)
    row.let_go_button.click()
    qtbot.waitUntil(lambda: bool(calls(win, "detach")))
    assert calls(win, "detach")[0].args[0] == sid
    qtbot.waitUntil(lambda: sid not in win.rows)
    assert not win.playing.isVisible()


def test_too_demanding_row_offers_smooth_anyway(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    core = fake_core(win.bridge)
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    row = win.rows[sid]
    assert not row.force_button.isVisibleTo(row)
    snap = dataclasses.replace(
        core._sessions[sid], filter=FilterState.BYPASSED, bypass=BypassReason.NO_REALTIME
    )
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(snap))
    qtbot.waitUntil(lambda: row.force_button.isVisibleTo(row))
    assert row.force_button.accessibleName() == "Smooth film.mkv anyway"
    row.force_button.click()
    qtbot.waitUntil(lambda: calls(win, "set_interpolation")[-1:] != [])
    last = calls(win, "set_interpolation")[-1]
    assert last.args == (sid, True) and last.kwargs == {"force": True}
    qtbot.waitUntil(lambda: not row.force_button.isVisibleTo(row))


def test_rows_follow_events_with_plain_notices(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    core = fake_core(win.bridge)
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    notice = Msg("The GPU couldn't keep up, so ButterEye switched this video to CPU smoothing.")
    snap = dataclasses.replace(
        core._sessions[sid], backend=BackendId.MVTOOLS, model=None, notice=notice
    )
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(snap))
    row = win.rows[sid]
    qtbot.waitUntil(lambda: row.notice.isVisible() and "MVTools on the CPU" in row.detail.text())
    assert row.notice.text() == notice.key
    note = Notice(Msg("Something went sideways (BE-4001)"), ErrorCode.INTERNAL, sid=sid)
    in_core(qtbot, win.bridge, lambda c: c.fake_emit(note))
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(dataclasses.replace(snap, notice=None)))
    qtbot.waitUntil(lambda: row.notice.text() == "Something went sideways")
    in_core(qtbot, win.bridge, lambda c: c.fake_emit(SessionEnded(sid, "mpv_exited")))
    qtbot.waitUntil(lambda: sid not in win.rows)


def test_gpu_fault_row_has_no_codes(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("gpu_fault")
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows and win.rows[sid].notice.isVisible())
    row = win.rows[sid]
    assert row.badge.text() == "Not smoothed"
    assert row.badge.kind() == "degraded"
    for text in texts(win):
        assert not CODE.search(text), text
    ev = HealthChanged(
        sid, Health.GPU_FAULT, ErrorCode.RIFE_GPU_FAULT, Msg("GPU trouble (BE-5003)"), (), None
    )
    in_core(qtbot, win.bridge, lambda c: c.fake_emit(ev))
    qtbot.wait(150)
    for text in texts(win):
        assert not CODE.search(text), text


def test_display_rate_names_the_target(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("live_active")
    i = win.target_combo.findData("display")
    qtbot.waitUntil(lambda: win.target_combo.itemText(i) == "Match your display (120 Hz)")
    assert win.settings.value(sw.DISPLAY_HZ_KEY) is not None


# ---------------------------------------------------------------------------
# GPU options, problems, first run
# ---------------------------------------------------------------------------


def test_gpu_choices_hidden_without_rife(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("cpu_only")
    qtbot.waitUntil(lambda: win.gpu_available is False)
    keys = [win.smooth_combo.itemData(i) for i in range(win.smooth_combo.count())]
    assert keys == ["auto", "cpu"]
    ready = make_simple("all_ready")
    qtbot.waitUntil(lambda: ready.gpu_available is True)
    keys = [ready.smooth_combo.itemData(i) for i in range(ready.smooth_combo.count())]
    assert keys == ["auto", "best", "light", "cpu"]


def _with_mvgpu(severity: Severity = Severity.OK) -> Any:
    base = sc.get("all_ready")
    assert base.report is not None
    extra = sc.finding("packages.mvgpu", Section.PACKAGES, severity, "mvgpu")
    rep = dataclasses.replace(base.report, findings=base.report.findings + (extra,))
    return dataclasses.replace(base, report=rep, doctor_result=rep)


def test_fast_gpu_choice_offered_once_mvgpu_is_found(make_simple: Make, qtbot: Any) -> None:
    assert sw.mvgpu_installed(None) is None
    win = make_simple(_with_mvgpu())
    qtbot.waitUntil(lambda: win.mvgpu_available is True and win.gpu_available is True)
    keys = [win.smooth_combo.itemData(i) for i in range(win.smooth_combo.count())]
    assert keys == ["auto", "best", "light", "fast-gpu", "cpu"]
    i = win.smooth_combo.findData("fast-gpu")
    assert win.smooth_combo.itemText(i) == "Fastest — GPU (motion vectors)"
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) == 1)
    pick(win.smooth_combo, "fast-gpu")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) == 2)
    simple = sw.find_simple(saved(win))
    assert simple is not None and simple.backend is BackendId.MVGPU and simple.model is None


def test_fast_gpu_choice_hidden_without_mvgpu(make_simple: Make, qtbot: Any) -> None:
    win = make_simple(_with_mvgpu(Severity.INFO))
    qtbot.waitUntil(lambda: win.mvgpu_available is False)
    keys = [win.smooth_combo.itemData(i) for i in range(win.smooth_combo.count())]
    assert "fast-gpu" not in keys
    # a saved choice stays visible, marked as not available here
    base = _with_mvgpu(Severity.INFO)
    cfg = sw.simple_config(base.config_load.config, sw.simple_profile("fast-gpu", "x2"))
    kept = make_simple(dataclasses.replace(base, config_load=sc.config_load(cfg)))
    qtbot.waitUntil(lambda: kept.mvgpu_available is False)
    assert kept.smooth_combo.currentData() == "fast-gpu"
    assert "not available here" in kept.smooth_combo.currentText()


def test_fast_gpu_choice_offered_without_rife(make_simple: Make, qtbot: Any) -> None:
    """mvgpu needs a GPU, not RIFE: a missing or broken RIFE leaves it offered."""
    base = _with_mvgpu()
    no_rife = tuple(
        dataclasses.replace(b, available=False, reason=Msg("The RIFE plugin is not installed"))
        if b.id is BackendId.RIFE_NCNN
        else b
        for b in base.backends
    )
    win = make_simple(dataclasses.replace(base, backends=no_rife))
    qtbot.waitUntil(lambda: win.gpu_available is False and win.mvgpu_available is True)
    keys = [win.smooth_combo.itemData(i) for i in range(win.smooth_combo.count())]
    assert keys == ["auto", "fast-gpu", "cpu"]


def test_fast_gpu_choice_hidden_on_a_cpu_only_computer(make_simple: Make, qtbot: Any) -> None:
    base = sc.get("cpu_only")
    assert base.report is not None
    extra = sc.finding("packages.mvgpu", Section.PACKAGES, Severity.OK, "mvgpu")
    rep = dataclasses.replace(base.report, findings=base.report.findings + (extra,))
    assert sw.mvgpu_installed(rep) is True and sw.mvgpu_usable(rep) is False
    win = make_simple(dataclasses.replace(base, report=rep, doctor_result=rep))
    qtbot.waitUntil(lambda: win.mvgpu_available is False and win.gpu_available is False)
    keys = [win.smooth_combo.itemData(i) for i in range(win.smooth_combo.count())]
    assert keys == ["auto", "cpu"]


def test_blocking_problem_is_one_plain_line(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("blocking_mpv")
    qtbot.waitUntil(lambda: "mpv" in win.problem_text())
    qtbot.wait(300)  # later CapabilitiesChanged events keep the doctor's sentence
    assert win.problem_text() == (
        "ButterEye can't smooth video yet: Your mpv was built without VapourSynth."
    )
    assert not CODE.search(win.problem_text())
    assert win.problem_details.isVisible()
    assert calls(win, "bench") == []
    win.problem_details.click()
    qtbot.waitUntil(lambda: win.details is not None and win.details.isVisible())
    assert win.details.current_page_id() == "system"


def _first_run() -> Any:
    return dataclasses.replace(
        sc.get("all_ready"),
        name="first_run",
        config_load=sc.config_load(exists=False),
        report=None,
        bench_history=(),
    )


def test_first_run_sets_up_silently_and_measures(make_simple: Make, qtbot: Any) -> None:
    win = make_simple(_first_run(), ready=False, auto_bench=True)
    qtbot.waitUntil(lambda: bool(calls(win, "bench")), timeout=5000)
    names = [c.name for c in fake_core(win.bridge).fake_calls]
    order = [n for n in names if n in ("doctor", "setup_plan", "setup_apply", "save_config")]
    assert order[:4] == ["doctor", "setup_plan", "setup_apply", "save_config"]
    plan, choices = calls(win, "setup_apply")[0].args
    assert choices.backend is BackendId.RIFE_NCNN
    assert choices.trt_experimental is False and choices.run_smoke_test is True
    assert sw.is_simple(saved(win))
    assert calls(win, "bench")[0].args[0] == sw.FIRST_BENCH
    assert "Measuring your GPU" in win.status_text()
    qtbot.waitUntil(lambda: win.status_text() == "Ready.", timeout=10000)
    assert "apply_bench" not in names
    assert "add_include_to_mpv_conf" not in [c.name for c in fake_core(win.bridge).fake_calls]
    assert not win.problem.isVisible()


def test_first_run_from_the_mac_app_clears_the_download_mark_first(
    make_simple: Make, qtbot: Any, monkeypatch: Any, tmp_path: Path
) -> None:
    res = tmp_path / "ButterEye.app" / "Contents" / "Resources"
    released: list[Path] = []
    monkeypatch.setattr(osapi, "MACOS_APP", res)
    monkeypatch.setattr(osapi, "release_app", lambda r: released.append(r) or True)
    win = make_simple(_first_run(), ready=False)
    qtbot.waitUntil(lambda: bool(calls(win, "setup_apply")), timeout=5000)
    assert released == [res]
    assert len(calls(win, "doctor")) == 1


def test_no_bench_when_history_exists(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready", auto_bench=True)
    qtbot.waitUntil(lambda: bool(calls(win, "bench_history")))
    qtbot.wait(100)
    assert calls(win, "bench") == []


def test_mvgpu_installed_after_the_speed_test_is_measured(make_simple: Make, qtbot: Any) -> None:
    """Results for RIFE and MVTools but none for mvgpu (installed later): Automatic
    trusts only a measured GPU engine, so the speed test runs again once."""
    base = _with_mvgpu()
    assert base.bench_history and sw.mvgpu_unmeasured(base.bench_history)
    win = make_simple(base, auto_bench=True)
    qtbot.waitUntil(lambda: bool(calls(win, "bench")), timeout=5000)
    assert calls(win, "bench")[0].args[0] == sw.FIRST_BENCH
    # mvgpu already measured: no new speed test
    (res,) = base.bench_history[:1]
    mv = dataclasses.replace(
        res.measurements[0], label="mvgpu", backend=BackendId.MVGPU, model=None
    )
    measured = (dataclasses.replace(res, measurements=res.measurements + (mv,)),)
    assert not sw.mvgpu_unmeasured(measured)
    done = make_simple(dataclasses.replace(base, bench_history=measured), auto_bench=True)
    qtbot.waitUntil(lambda: bool(calls(done, "bench_history")))
    qtbot.wait(100)
    assert calls(done, "bench") == []


def test_new_graphics_card_is_measured_again(make_simple: Make, qtbot: Any) -> None:
    base = sc.get("all_ready")
    assert base.bench_history, "all_ready has results for its GPU"
    old_card = tuple(
        dataclasses.replace(r, gpu_uuid="00000000-old-card") for r in base.bench_history
    )
    win = make_simple(
        dataclasses.replace(base, name="new_gpu", bench_history=old_card), auto_bench=True
    )
    qtbot.waitUntil(lambda: bool(calls(win, "bench")), timeout=5000)
    assert calls(win, "bench")[0].args[0] == sw.FIRST_BENCH


def test_live_unavailable_disables_playing(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("devbox_now")
    assert not win.open_button.isEnabled()
    assert win.problem.isVisible() and not CODE.search(win.problem_text())


# ---------------------------------------------------------------------------
# Details, app wiring, accessibility, theme
# ---------------------------------------------------------------------------


def test_details_dialog_tabs(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready")
    win.details_button.click()
    dlg = win.details
    assert isinstance(dlg, DetailsDialog)
    qtbot.waitUntil(dlg.isVisible)
    assert [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())] == [
        "System", "Speed test", "Storage", "Settings", "About",
    ]  # fmt: skip
    assert dlg.page_ids() == tuple(pid for pid, _ in TABS)
    dlg.go("settings")
    assert dlg.current_page_id() == "settings"
    bench = dlg.pages["bench"]
    assert not bench.apply_button.isVisibleTo(dlg)  # type: ignore[attr-defined]
    dlg.go("about")
    assert dlg.current_page_id() == "about"
    dlg.activateWindow()
    qtbot.waitUntil(lambda: QApplication.activeWindow() is dlg, timeout=2000)
    qtbot.keyClick(dlg, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not dlg.isVisible())


def test_details_about_offers_releases_and_the_version(
    make_simple: Make, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from buttereye.core.api import legal_notices
    from buttereye.gui.pages import about as about_mod

    opened: list[str] = []
    monkeypatch.setattr(
        about_mod.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True
    )
    win = make_simple("all_ready")
    win.open_details()
    dlg = win.details
    qtbot.waitUntil(dlg.isVisible)
    dlg.go("about")
    page = dlg.pages["about"]
    btn = page.open_releases  # type: ignore[attr-defined]
    assert btn.isVisibleTo(dlg)
    assert page.name_label.text() == f"ButterEye {legal_notices().version}"  # type: ignore[attr-defined]
    btn.click()
    assert opened == ["https://github.com/MiguelCarino/ButterEye/releases"]


def test_app_opens_the_simple_window_and_gates_classic() -> None:
    with pytest.raises(SystemExit) as exc:
        gui_app.parse_args(["--classic"], {})
    assert exc.value.code == 2
    ns, _ = gui_app.parse_args(["--classic"], {"BUTTEREYE_DEV": "1"})
    assert ns.classic is True
    ns, _ = gui_app.parse_args([], {})
    assert ns.classic is False
    source = Path(gui_app.__file__).read_text(encoding="utf-8")
    assert "SimpleWindow(bridge, settings" in source


def test_window_icon_and_title(make_simple: Make) -> None:
    win = make_simple("all_ready")
    assert win.windowTitle() == "ButterEye"
    assert not win.windowIcon().isNull()
    assert sw.APP_ICON.read_text(encoding="utf-8").startswith(
        "<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->"
    )


@pytest.mark.parametrize("scenario", ["all_ready", "live_active", "blocking_mpv"])
def test_a11y_names_buddies_and_tab_cycle(make_simple: Make, qtbot: Any, scenario: str) -> None:
    win = make_simple(scenario)
    if scenario == "live_active":
        qtbot.waitUntil(lambda: bool(win.rows))
    win.activateWindow()
    qtbot.waitUntil(lambda: QApplication.activeWindow() is win, timeout=2000)
    problems = check_names_and_buddies(win, win)
    start = win.open_button if win.open_button.isEnabled() else win.smooth_switch
    problems += check_tab_cycle(win, start, qtbot)
    assert not problems, "\n".join(problems)
    for w in (win.open_button, win.smooth_switch, win.target_combo, win.smooth_combo):
        assert w.focusPolicy() & Qt.FocusPolicy.TabFocus


def test_details_dialog_a11y(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready")
    win.open_details()
    dlg = win.details
    qtbot.waitUntil(dlg.isVisible)
    dlg.activateWindow()
    qtbot.waitUntil(lambda: QApplication.activeWindow() is dlg, timeout=2000)
    for pid, _ in TABS:
        dlg.go(pid)
        qtbot.wait(100)
        problems = check_names_and_buddies(dlg.tabs.currentWidget(), dlg)
        assert not problems, "\n".join(problems)


def test_switch_shows_state_in_words(qtbot: Any) -> None:
    from buttereye.gui.widgets.switch import Switch

    s = Switch("Smooth motion")
    qtbot.addWidget(s)
    assert s.state_text() == "Off" and s.accessibleDescription() == "Off"
    s.setChecked(True)
    assert s.state_text() == "On" and s.accessibleDescription() == "On"
    s.click()
    assert not s.isChecked()


def test_dark_palette_render(make_simple: Make, qtbot: Any, qapp: Any) -> None:
    controller = theme.install(qapp)
    win = make_simple("live_active")
    qtbot.waitUntil(lambda: bool(win.rows))
    try:
        controller.apply_scheme(Qt.ColorScheme.Dark)
        qtbot.wait(50)
        pal = QApplication.palette()
        assert theme.is_dark(pal)
        R = QPalette.ColorRole  # noqa: N806
        assert theme.contrast_ratio(pal.color(R.HighlightedText), pal.color(R.Highlight)) >= 4.5
        assert theme.contrast_ratio(pal.color(R.Highlight), pal.color(R.Window)) >= 3.0
        btn = win.open_button.palette()
        assert btn.color(R.Button) == pal.color(R.Highlight)
        assert theme.contrast_ratio(btn.color(R.ButtonText), btn.color(R.Button)) >= 4.5
        img = win.grab().toImage()
        assert not img.isNull() and img.width() > 0
        hue = pal.color(R.Highlight).hslHue()
        assert 30 <= hue <= 60  # butter, not the platform blue
    finally:
        controller.apply_scheme(Qt.ColorScheme.Light)
    pal = QApplication.palette()
    assert theme.contrast_ratio(pal.color(R.Highlight), pal.color(R.Window)) >= 3.0


# ---------------------------------------------------------------------------
# experimental NVIDIA TensorRT (SCOPE §5.2)
# ---------------------------------------------------------------------------


def _trt_ready() -> Any:
    """all_ready, where turning TensorRT on finds it set up."""
    from buttereye.core.capabilities import CapState

    return dataclasses.replace(
        sc.get("all_ready"), name="trt_ready", trt_after_optin=CapState(True)
    )


def _turn_on_trt(win: Any, qtbot: Any) -> None:
    rev = win.config_load.revision
    done: list[object] = []
    win.bridge.call(
        lambda core: core.set_trt_experimental(True, expected_revision=rev),
        owner=win,
        ok=done.append,
        err=done.append,
    )
    qtbot.waitUntil(lambda: bool(done), timeout=5000)


def test_profile_maps_gpu_choices_to_tensorrt_only_when_on() -> None:
    assert sw.simple_profile("best", "x2").backend is BackendId.RIFE_NCNN
    assert sw.simple_profile("best", "x2", trt=True).backend is BackendId.RIFE_TRT
    light = sw.simple_profile("light", "x2", trt=True)
    assert light.backend is BackendId.RIFE_TRT and light.model == sw.MODEL_LIGHT
    assert sw.smoothness_key(light) == "light"
    assert sw.simple_profile("auto", "x2", trt=True).backend == "auto"
    assert sw.simple_profile("cpu", "x2", trt=True).backend is BackendId.MVTOOLS


def test_turning_tensorrt_on_relabels_saves_and_measures(make_simple: Make, qtbot: Any) -> None:
    win = make_simple(_trt_ready(), auto_bench=True)
    pick(win.smooth_combo, "best")
    qtbot.waitUntil(lambda: find_backend(saved(win)) is BackendId.RIFE_NCNN, timeout=5000)
    assert "TensorRT" not in win.smooth_combo.currentText()
    _turn_on_trt(win, qtbot)
    qtbot.waitUntil(lambda: "TensorRT" in win.smooth_combo.currentText(), timeout=5000)
    qtbot.waitUntil(lambda: find_backend(saved(win)) is BackendId.RIFE_TRT, timeout=5000)
    # the history has no TensorRT measurement: the speed test runs once
    qtbot.waitUntil(lambda: bool(calls(win, "bench")), timeout=5000)
    assert calls(win, "bench")[0].args[0] == sw.FIRST_BENCH
    assert "TensorRT" in win.status_text()
    qtbot.waitUntil(lambda: win.status_text() == "Ready.", timeout=10000)
    assert len(calls(win, "bench")) == 1


def test_auto_choice_stays_auto_when_tensorrt_turns_on(make_simple: Make, qtbot: Any) -> None:
    win = make_simple(_trt_ready())
    assert win.smoothness() == "auto"
    before = len(calls(win, "save_config"))
    _turn_on_trt(win, qtbot)
    qtbot.wait(200)
    # only the opt-in itself was saved; Auto ranks TensorRT on its own
    assert len(calls(win, "save_config")) == before + 1
    assert sw.find_simple(saved(win)) is None or sw.find_simple(saved(win)).backend == "auto"


def find_backend(cfg: Any) -> Any:
    p = sw.find_simple(cfg)
    return p.backend if p is not None else None


def test_details_system_tab_offers_the_tensorrt_opt_in(make_simple: Make, qtbot: Any) -> None:
    win = make_simple(_trt_ready())
    win.open_details("system")
    page = win.details.pages["system"]
    qtbot.waitUntil(lambda: page.report is not None, timeout=5000)
    assert page.trt_row.isVisibleTo(page)
    assert page.trt_button.accessibleName() == "Turn on experimental NVIDIA TensorRT"


# ---------------------------------------------------------------------------
# upscaling (SCOPE §15.2, spike M0(o))
# ---------------------------------------------------------------------------


def test_picture_choice_saves_upscaling_and_deband(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready")
    combo = win.picture_combo
    assert [combo.itemData(i) for i in range(combo.count())] == [
        "standard", "sharper", "ravu", "deband", "sharper-deband", "ravu-deband",
    ]  # fmt: skip
    assert win.picture() == "standard"
    pick(combo, "sharper")
    qtbot.waitUntil(lambda: saved(win).general.upscaling == "sharper", timeout=5000)
    assert saved(win).general.deband is False
    pick(combo, "sharper-deband")
    qtbot.waitUntil(lambda: saved(win).general.deband is True, timeout=5000)
    assert saved(win).general.upscaling == "sharper"
    pick(combo, "ravu-deband")
    qtbot.waitUntil(lambda: saved(win).general.upscaling == "ravu", timeout=5000)
    assert saved(win).general.deband is True
    pick(combo, "deband")
    qtbot.waitUntil(lambda: saved(win).general.upscaling == "standard", timeout=5000)
    assert saved(win).general.deband is True
    assert sw.is_simple(saved(win))
    tip = Qt.ItemDataRole.ToolTipRole
    assert "1.8×" in str(combo.itemData(combo.findData("sharper"), tip))
    assert "RAVU" in str(combo.itemData(combo.findData("ravu-deband"), tip))
    label = next(w for w in win.findChildren(QLabel) if w.buddy() is combo)
    assert label.text() == "&Picture"


def test_picture_choice_follows_the_config(make_simple: Make, qtbot: Any) -> None:
    base = sc.get("all_ready")
    cfg = base.config_load.config
    general = dataclasses.replace(cfg.general, upscaling="sharper", deband=True)
    scen = dataclasses.replace(
        base, name="sharp", config_load=sc.config_load(dataclasses.replace(cfg, general=general))
    )
    win = make_simple(scen)
    assert win.picture_combo.currentData() == "sharper-deband"


def test_ravu_from_details_survives_a_save_from_here(make_simple: Make, qtbot: Any) -> None:
    base = sc.get("all_ready")
    cfg = base.config_load.config
    general = dataclasses.replace(cfg.general, upscaling="ravu")
    scen = dataclasses.replace(
        base, name="ravu", config_load=sc.config_load(dataclasses.replace(cfg, general=general))
    )
    win = make_simple(scen)
    assert win.picture_combo.currentData() == "ravu"
    before = len(calls(win, "save_config"))
    pick(win.resolution_combo, "full")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) > before, timeout=5000)
    assert saved(win).general.upscaling == "ravu"


def test_resolution_choice_saves_full_size(make_simple: Make, qtbot: Any) -> None:
    win = make_simple("all_ready")
    combo = win.resolution_combo
    assert [combo.itemData(i) for i in range(combo.count())] == ["auto", "full"]
    assert combo.currentData() == "auto"
    before = len(calls(win, "save_config"))
    pick(combo, "full")
    qtbot.waitUntil(lambda: len(calls(win, "save_config")) > before, timeout=5000)
    assert saved(win).general.full_size is True
    label = next(w for w in win.findChildren(QLabel) if w.buddy() is combo)
    assert label.text() == "&Resolution"


def test_video_type_choice_saves_the_profiles_content(make_simple: Make, qtbot: Any) -> None:
    """Auto (ButterEye looks at each video), 2D animation, 3D or live action."""
    win = make_simple("all_ready")
    combo = win.content_combo
    assert [combo.itemData(i) for i in range(combo.count())] == ["auto", "animation", "live"]
    assert [combo.itemText(i) for i in range(combo.count())] == [
        "Auto",
        "2D animation",
        "3D or live action",
    ]
    assert combo.currentData() == "auto"
    label = next(w for w in win.findChildren(QLabel) if w.buddy() is combo)
    assert label.text() == "&Video type"
    for key in ("animation", "live", "auto"):
        before = len(calls(win, "save_config"))
        pick(combo, key)
        qtbot.waitUntil(lambda b=before: len(calls(win, "save_config")) > b, timeout=5000)
        prof = sw.find_simple(saved(win))
        assert prof is not None and prof.content.value == key
    # every other choice is kept when only the video type changes
    assert sw.find_simple(saved(win)) == win.profile()


def test_picture_keys_round_trip() -> None:
    for key in sw.PICTURE_CHOICES:
        assert sw.picture_key(*sw.picture_settings(key)) == key


# ---------------------------------------------------------------------------
# videos on the command line ("Open with ButterEye", desktop Exec %F)
# ---------------------------------------------------------------------------


def test_command_line_files_are_split_from_qt_options(tmp_path: Path) -> None:
    video = tmp_path / "film one.mkv"
    video.write_bytes(b"x")
    ns, rest = gui_app.parse_args([str(video), "-platform", "offscreen", "nofile.mkv"], {})
    assert ns.files == [video]
    # a Qt option's value or a missing path is never taken for a video
    assert rest == ["-platform", "offscreen", "nofile.mkv"]


def test_files_play_once_the_window_is_ready(make_simple: Make, qtbot: Any, tmp_path: Path) -> None:
    video = tmp_path / "film.mkv"
    video.write_bytes(b"x")
    win = make_simple("all_ready", ready=False)
    win.play_when_ready([video])
    qtbot.waitUntil(lambda: bool(calls(win, "play")), timeout=5000)
    assert calls(win, "play")[0].args[0] == video
    win._ready()  # a later "Ready." doesn't play it again
    assert len(calls(win, "play")) == 1


# ---------------------------------------------------------------- speed test review fixes
def _failed_mvgpu(res: Any) -> Any:
    """An mvgpu row whose in-mpv pass failed: the runner stored the vspipe speed
    as mpv_fps (and the vspipe reload time as startup), realtime False."""
    m = res.measurements[0]
    return dataclasses.replace(
        m, label="mvgpu", backend=BackendId.MVGPU, model=None, mpv_fps=m.vspipe_fps,
        startup_s=m.reload_s, realtime=False,
    )  # fmt: skip


def test_mvgpu_unmeasured_counts_only_real_measurements() -> None:
    """B10: a failed in-mpv pass or a GPU fault is no measurement of mvgpu."""
    res = sc.bench_result_4090()
    failed = dataclasses.replace(res, measurements=res.measurements + (_failed_mvgpu(res),))
    assert sw.mvgpu_unmeasured((failed,))
    good = dataclasses.replace(
        res.measurements[0], label="mvgpu", backend=BackendId.MVGPU, model=None, gpu_faults=0
    )
    faulted = dataclasses.replace(good, gpu_faults=2)
    assert not sw.mvgpu_unmeasured((dataclasses.replace(res, measurements=(good,)),))
    assert sw.mvgpu_unmeasured((dataclasses.replace(res, measurements=(faulted,)),))


def test_bench_reason_and_backoff() -> None:
    res = sc.bench_result_4090()
    assert sw.bench_reason((), mvgpu=False, now=NOW) == "none"
    assert sw.bench_reason((res,), mvgpu=False, now=NOW) is None
    assert sw.bench_reason((res,), mvgpu=True, now=NOW) == "mvgpu"
    later = res.when + timedelta(days=61)
    assert sw.bench_reason((res,), mvgpu=False, now=later) == "stale"
    newer = dataclasses.replace(res, when=later - timedelta(days=1))
    assert sw.bench_reason((res, newer), mvgpu=False, now=later) is None
    assert [sw.retry_backoff(n).days for n in range(7)] == [1, 2, 4, 8, 16, 30, 30]


def test_mvgpu_rerun_backs_off(make_simple: Make, qtbot: Any, tmp_path: Path) -> None:
    """B10: the re-run for an unmeasured mvgpu is recorded; until its backoff ends
    the app does not measure again at every start."""
    base = _with_mvgpu()
    win = make_simple(base, auto_bench=True)
    qtbot.waitUntil(lambda: bool(calls(win, "bench")), timeout=5000)
    after = datetime.fromisoformat(str(win.settings.value(sw.BENCH_RETRY_KEY)))
    assert after == NOW + timedelta(days=1)
    assert int(win.settings.value(sw.BENCH_TRIES_KEY)) == 1
    # the fake's result has no mvgpu row: the reason stands, the backoff holds
    qtbot.waitUntil(lambda: not win._bench_running, timeout=10000)
    assert win.settings.value(sw.BENCH_RETRY_KEY) is not None
    win.bench_started = False
    win._maybe_bench()
    qtbot.wait(200)
    assert len(calls(win, "bench")) == 1


def test_stale_results_are_measured_again_quietly(
    make_simple: Make, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B9: results older than STALE_AFTER are re-measured in the background."""
    monkeypatch.setattr(sw, "_now", lambda: NOW + timedelta(days=90))
    win = make_simple("all_ready", auto_bench=True)
    qtbot.waitUntil(lambda: bool(calls(win, "bench")), timeout=5000)
    qtbot.waitUntil(lambda: not win._bench_running, timeout=10000)
    assert win.settings.value(sw.BENCH_RETRY_KEY) is None  # answered: no backoff left


def test_speed_test_waits_while_a_video_plays(make_simple: Make, qtbot: Any) -> None:
    """B8: the background speed test never runs next to playback (its numbers
    would be too low and kept); it starts once the last player is gone."""
    base = dataclasses.replace(sc.get("live_active"), bench_history=())
    win = make_simple(base, auto_bench=True)
    sid = SessionId("s1")
    qtbot.waitUntil(lambda: sid in win.rows)
    qtbot.waitUntil(lambda: bool(calls(win, "bench_history")), timeout=5000)
    qtbot.wait(200)
    assert calls(win, "bench") == [] and win._bench_when_idle
    gone = dataclasses.replace(win.live_sessions[0], ended=True, exit_code=0)
    in_core(qtbot, win.bridge, lambda c: c.fake_set_session(gone))
    qtbot.waitUntil(lambda: bool(calls(win, "bench")), timeout=5000)
    assert calls(win, "bench")[0].args[0] == sw.FIRST_BENCH


def test_a_row_says_when_the_gpu_frames_layer_makes_the_last_frames() -> None:
    snap = dataclasses.replace(sc.session(0), backend=BackendId.RIFE_TRT, gpu_frames=True)
    assert "the last frames made on the GPU as mpv shows them" in sw.engine_words(snap)
    plain = dataclasses.replace(snap, gpu_frames=False)
    assert "on the GPU as mpv shows them" not in sw.engine_words(plain)
