# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""Shared fixtures and marker gating for the ButterEye test suite.

Markers (pyproject.toml): ``integration`` needs mpv + vspipe on PATH; ``gpu``
needs /dev/nvidia0 or a non-CPU Vulkan ICD with a render node, and on macOS a
non-CPU device in ``vulkaninfo``; ``devbox`` needs the installed buttereye-*
RPMs; ``manual`` never runs unless ``--run-manual``.

Memory failsafes (``tools/memguard.py``): the run refuses to start when the
machine is short of memory, re-runs itself inside a systemd user scope capped
at ``TEST_MEM_MAX_MIB`` (the kernel kills only the tests when they exceed it),
and a watchdog stops the run and every mpv/vspipe it started when the system's
available memory falls below the floor. See that module for the overrides.
"""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from tools import memguard

REPO_ROOT = Path(__file__).resolve().parent.parent

DEVBOX_RPMS = ("buttereye-vs-rife-ncnn", "buttereye-vs-mvtools", "buttereye-rife-ncnn-models")


TEST_MEM_MAX_MIB = 8192
_WATCHDOG = pytest.StashKey[memguard.Watchdog]()


def _resolve_lazy_executors() -> None:
    """Python 3.15 binds ``concurrent.futures.ThreadPoolExecutor`` (and
    ``ProcessPoolExecutor``) with ``lazy from .thread import ...``, and once
    shiboken6 is imported that binding is never resolved: the attribute stays the
    ``lazy_import`` proxy, and asyncio's default executor -- every
    ``asyncio.to_thread`` -- fails with ``TypeError: 'lazy_import' object is not
    callable`` (measured on Fedora 45: python3 3.15.0, python3-shiboken6 6.11.2).
    pytest-qt imports shiboken6 before this file is read, so every core test that
    awaits a thread on pytest-asyncio's loop hits it.

    The product resolves it when ``buttereye.gui`` is imported
    (``buttereye.gui._resolve_lazy_executors``; ``tests/gui/test_bridge.py`` checks
    that in a fresh interpreter, where this function has not run). Core tests never
    import the GUI, so the suite does the same here: the binding is set to exactly
    the class the lazy import names. A no-op on 3.14 and wherever the binding is
    already resolved.
    """
    import concurrent.futures as cf
    from concurrent.futures.process import ProcessPoolExecutor
    from concurrent.futures.thread import ThreadPoolExecutor

    resolved: tuple[tuple[str, type], ...] = (
        ("ThreadPoolExecutor", ThreadPoolExecutor),
        ("ProcessPoolExecutor", ProcessPoolExecutor),
    )
    for name, cls in resolved:
        if type(vars(cf).get(name)).__name__ == "lazy_import":
            setattr(cf, name, cls)


def pytest_configure(config: pytest.Config) -> None:
    _resolve_lazy_executors()
    reason = memguard.preflight()
    if reason is not None:
        pytest.exit(f"memory failsafe: {reason}", returncode=3)
    cap = memguard.max_mib(TEST_MEM_MAX_MIB)
    argv = [sys.executable, "-m", "pytest", *config.invocation_params.args]
    why = memguard.reexec_capped(argv, cap, "tests")  # returns only when not re-run
    if not memguard.capped():
        print(f"memory failsafe: no hard cap ({why}); watchdog only", file=sys.stderr)
    config.stash[_WATCHDOG] = memguard.Watchdog(label="pytest").start()


def pytest_report_header(config: pytest.Config) -> str:
    cap = os.environ.get("BUTTEREYE_MEMCAP")
    head = f"memory failsafe: cap {cap} MiB" if cap else "memory failsafe: no hard cap"
    return f"{head}, watchdog floor {memguard.floor_mib()} MiB available"


def pytest_unconfigure(config: pytest.Config) -> None:
    dog = config.stash.get(_WATCHDOG, None)
    if dog is not None:
        dog.stop()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-manual", action="store_true", default=False, help="run tests marked 'manual'"
    )


@functools.cache
def have_integration() -> tuple[bool, str]:
    missing = [b for b in ("mpv", "vspipe") if shutil.which(b) is None]
    return (not missing, f"needs {' and '.join(missing)} on PATH" if missing else "")


#: What ``vulkaninfo --summary`` calls a software rasteriser. Every other
#: ``deviceType`` it lists is real hardware: INTEGRATED_GPU for Apple Silicon's
#: GPU, DISCRETE_GPU for an AMD card in an Intel Mac.
VULKAN_CPU_DEVICE = "PHYSICAL_DEVICE_TYPE_CPU"


def _have_gpu_darwin() -> tuple[bool, str]:
    """The macOS half of ``have_gpu``: ask the Vulkan loader instead of guessing
    a path.

    None of the evidence the Linux body reads exists here. There is no
    ``/dev/nvidia0`` and no ``/dev/dri``, because Metal is not a DRM driver, and
    the only ICD on this machine is Homebrew's MoltenVK at
    ``/opt/homebrew/etc/vulkan/icd.d/MoltenVK_icd.json`` - under a prefix that
    moves with whoever installed it (``/usr/local`` on an Intel Mac,
    ``~/VulkanSDK`` for LunarG's own installer), so hardcoding one would answer
    "no GPU" on the next Mac. The loader already knows its own search list, and
    ``vulkaninfo`` is the cheapest way to make it say what it found: measured
    here, one INTEGRATED_GPU, an Apple M2 through MoltenVK at apiVersion 1.4.357,
    in 50 ms. ``have_gpu``'s cache means it runs once per session.
    """
    if shutil.which("vulkaninfo") is None:
        return False, "needs vulkaninfo (brew install vulkan-tools) to find the Metal GPU"
    try:
        res = subprocess.run(
            ["vulkaninfo", "--summary"], capture_output=True, text=True, timeout=60, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"vulkaninfo failed: {exc}"
    kinds = [
        line.split("=", 1)[1].strip()
        for line in res.stdout.splitlines()
        if line.strip().startswith("deviceType")
    ]
    if any(kind != VULKAN_CPU_DEVICE for kind in kinds):
        return True, ""
    return False, f"vulkaninfo found no non-CPU Vulkan device (deviceType {kinds or 'absent'})"


@functools.cache
def have_gpu() -> tuple[bool, str]:
    if sys.platform == "darwin":  # nothing below exists on macOS; see the note there
        return _have_gpu_darwin()
    if Path("/dev/nvidia0").exists():
        return True, ""
    render_nodes = list(Path("/dev/dri").glob("renderD*")) if Path("/dev/dri").is_dir() else []
    icds: list[Path] = []
    for d in ("/usr/share/vulkan/icd.d", "/etc/vulkan/icd.d"):
        p = Path(d)
        if p.is_dir():
            icds += [f for f in p.glob("*.json") if "lvp" not in f.name]  # lavapipe = CPU
    if render_nodes and icds:
        return True, ""
    return False, "needs /dev/nvidia0 or a non-CPU Vulkan device"


@functools.cache
def have_nvidia() -> tuple[bool, str]:
    """TensorRT (CUDA) needs an NVIDIA GPU on NVIDIA's own driver, which is what
    creates ``/dev/nvidia0``. ``gpu`` alone is not enough: a machine whose NVIDIA
    card was swapped for an AMD or Intel one keeps libnvinfer, trtexec and vstrt
    (so ``trt.problems`` finds nothing missing), and every TensorRT script then
    failed with "CUDA driver version is insufficient for CUDA runtime version"
    (measured on the dev box after its RX 9070 XT went in, 2026-12-09)."""
    if sys.platform != "linux":
        return False, "TensorRT is tested on Linux only"
    if Path("/dev/nvidia0").exists():
        return True, ""
    return False, "needs an NVIDIA GPU on NVIDIA's driver (/dev/nvidia0) for TensorRT"


@functools.cache
def have_devbox() -> tuple[bool, str]:
    if shutil.which("rpm") is None:
        return False, "needs rpm and the buttereye-* RPMs"
    try:
        res = subprocess.run(
            ["rpm", "-q", *DEVBOX_RPMS], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"rpm -q failed: {exc}"
    if res.returncode != 0:
        missing = [ln for ln in res.stdout.splitlines() if "not installed" in ln]
        return False, "; ".join(missing) or "buttereye-* RPMs not installed"
    return True, ""


_GATES = {
    "integration": have_integration,
    "gpu": have_gpu,
    "nvidia": have_nvidia,
    "devbox": have_devbox,
}


def pytest_runtest_setup(item: pytest.Item) -> None:
    if item.get_closest_marker("manual") and not item.config.getoption("--run-manual"):
        pytest.skip("manual test (use --run-manual)")
    for name, gate in _GATES.items():
        if item.get_closest_marker(name):
            ok, why = gate()
            if not ok:
                pytest.skip(f"{name}: {why}")


@dataclass(frozen=True)
class XdgEnv:
    home: Path
    config: Path
    data: Path
    state: Path
    cache: Path
    runtime: Path


@pytest.fixture
def xdg_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[XdgEnv]:
    """Point HOME and every XDG dir at fresh temporary directories.

    The runtime dir is 0700. It is created under the real ``$XDG_RUNTIME_DIR`` as
    ``buttereye-test-*`` when available (Unix socket paths must stay short), on
    macOS - which sets no ``XDG_RUNTIME_DIR`` - under ``/tmp``, else under
    ``tmp_path``; it is removed afterwards.

    On macOS ``paths.resolve`` no longer needs the variable: without it the
    runtime folder is the system's per-user temporary directory, which is where
    a real run puts its sockets. The fixture still sets it, because a test's
    files belong in the test's own directory and not in the one a real run uses,
    and because that directory is only 49 bytes from the 103 a Unix socket path
    can be. The fallback itself is covered by tests/macos/test_paths_macos.py.
    """
    root = tmp_path / "xdg"
    dirs = {name: root / name for name in ("home", "config", "data", "state", "cache")}
    for d in dirs.values():
        d.mkdir(parents=True)
    real_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if real_runtime and Path(real_runtime).is_dir() and os.access(real_runtime, os.W_OK):
        runtime = Path(tempfile.mkdtemp(prefix="buttereye-test-", dir=real_runtime))
        cleanup = True
    elif sys.platform == "darwin":
        # ``tmp_path`` here is 119 bytes of
        # /private/var/folders/<hash>/T/pytest-of-<user>/... - past the 103 bytes
        # bind() accepts in a 104-byte sun_path, so a socket under it fails with
        # "AF_UNIX path too long". /tmp keeps the whole path near 20, the same
        # trick as the ``short_dir`` fixture of tests/macos; the per-user
        # directory resolve() falls back to would fit as well, at 49, but /tmp
        # leaves the most room for whatever a test names its socket.
        runtime = Path(tempfile.mkdtemp(prefix="be-t-", dir="/tmp"))
        cleanup = True
    else:
        runtime = root / "runtime"
        runtime.mkdir()
        cleanup = False
    runtime.chmod(0o700)
    monkeypatch.setenv("HOME", str(dirs["home"]))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(dirs["config"]))
    monkeypatch.setenv("XDG_DATA_HOME", str(dirs["data"]))
    monkeypatch.setenv("XDG_STATE_HOME", str(dirs["state"]))
    monkeypatch.setenv("XDG_CACHE_HOME", str(dirs["cache"]))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    try:
        yield XdgEnv(
            home=dirs["home"],
            config=dirs["config"],
            data=dirs["data"],
            state=dirs["state"],
            cache=dirs["cache"],
            runtime=runtime,
        )
    finally:
        if cleanup:
            shutil.rmtree(runtime, ignore_errors=True)


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


class DesignDoc:
    """Access to the python blocks of docs/design/GUI.md (the frozen contract)."""

    path = REPO_ROOT / "docs" / "design" / "GUI.md"

    def __init__(self) -> None:
        self.text = self.path.read_text(encoding="utf-8")

    def section(self, heading: str) -> str:
        """Text from the heading line starting with ``heading`` to the next heading."""
        lines = self.text.splitlines()
        start = next(i for i, ln in enumerate(lines) if ln.startswith(heading))
        out: list[str] = []
        fenced = False
        for ln in lines[start + 1 :]:
            if ln.lstrip().startswith("```"):
                fenced = not fenced
            elif not fenced and ln.startswith("#"):
                break
            out.append(ln)
        return "\n".join(out)

    def python(self, heading: str) -> str:
        """The first ```python block under ``heading`` (non-Python prose lines dropped)."""
        body = self.section(heading)
        start = body.index("```python") + len("```python")
        end = body.index("```", start)
        code = body[start:end]
        keep = [ln for ln in code.splitlines() if not ln.startswith("__all__ re-exports")]
        return "\n".join(keep)


@pytest.fixture(scope="session")
def design_doc() -> DesignDoc:
    return DesignDoc()
