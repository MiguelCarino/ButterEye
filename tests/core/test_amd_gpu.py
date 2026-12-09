# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""An AMD-only machine (an RX 9070 XT where an RTX 4090 was): amdgpu faults are
read from the kernel log, a leftover TensorRT install is not offered, and a
"16 GB" card whose Vulkan heap is 15.62 GiB counts as high-end."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from fractions import Fraction

import pytest

from buttereye.core.backends import select, trt
from buttereye.core.doctor import gpufault
from buttereye.core.doctor.gpufault import (
    AMD_PAGE_FAULT,
    AMD_RING_TIMEOUT,
    XidScan,
    fault_name,
    parse_journal_json,
    parse_xid,
    xid_finding,
)
from buttereye.core.mpvctl import launcher
from buttereye.core.types import (
    BenchMeasurement,
    BenchRequest,
    BenchResult,
    GpuInfo,
    HardwareInfo,
    Severity,
    VulkanDevice,
)

PCI = "0000:0a:00.0"
BOOT = "9ad7ff4c02ee4d868393958985948ca7"
# the shapes amdgpu prints (amdgpu_gmc.c, amdgpu_job.c, amdgpu_vm.c)
PAGE_FAULT = (
    f"amdgpu {PCI}: amdgpu: [gfxhub] page fault (src_id:0 ring:24 vmid:3 pasid:32771)",
    f"amdgpu {PCI}: amdgpu:  Process mpv pid 4321 thread vo pid 4330",
    f"amdgpu {PCI}: amdgpu:   in page starting at address 0x0000800102a00000 from client 10",
)
RING_TIMEOUT = (
    f"amdgpu {PCI}: amdgpu: ring gfx_0.0.0 timeout, signaled seq=1234, emitted seq=1236",
    f"amdgpu {PCI}: amdgpu: Process information: process vspipe pid 777 thread vspipe pid 780",
    f"amdgpu {PCI}: amdgpu: GPU reset begin!",
)


@pytest.fixture(autouse=True)
def _linux(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gpufault.osapi, "IS_MACOS", False)
    monkeypatch.setattr(gpufault.osapi, "IS_WINDOWS", False)


def rec(msg: str, mono_us: int) -> str:
    return json.dumps(
        {
            "MESSAGE": msg,
            "__MONOTONIC_TIMESTAMP": str(mono_us),
            "__REALTIME_TIMESTAMP": str(1_791_365_900_000_000 + mono_us),
            "_BOOT_ID": BOOT,
        }
    )


def test_amdgpu_fault_lines_parse() -> None:
    pf = parse_xid(PAGE_FAULT[0])
    assert pf is not None and (pf.xid, pf.pci, pf.pid) == (AMD_PAGE_FAULT, PCI, None)
    rt = parse_xid(RING_TIMEOUT[0])
    assert rt is not None and rt.xid == AMD_RING_TIMEOUT
    # process lines, follow-up detail and the reset are not faults of their own
    for line in (PAGE_FAULT[1], PAGE_FAULT[2], RING_TIMEOUT[1], RING_TIMEOUT[2]):
        assert parse_xid(line) is None
    assert parse_xid(f"amdgpu {PCI}: amdgpu: SMU is initialized successfully!") is None
    # retry faults on older hubs ("[gfxhub0] retry page fault") count too
    assert parse_xid(f"amdgpu {PCI}: amdgpu: [gfxhub0] retry page fault (src_id:0)") is not None


def test_process_line_names_the_fault_before_it() -> None:
    t = 5_000_000_000
    text = "\n".join(
        [
            *(rec(m, t + i) for i, m in enumerate(PAGE_FAULT)),
            *(rec(m, t + 30_000_000 + i) for i, m in enumerate(RING_TIMEOUT)),
            # a process line long after any fault names nothing
            rec(f"amdgpu {PCI}: amdgpu: Process firefox pid 99 thread x pid 99", t + 90_000_000),
        ]
    )
    events = parse_journal_json(text)
    assert [(e.xid, e.pid, e.process) for e in events] == [
        (AMD_PAGE_FAULT, 4321, "mpv"),
        (AMD_RING_TIMEOUT, 777, "vspipe"),
    ]
    scan = XidScan(True, events)
    assert scan.count == 2
    f = xid_finding(scan, since_text="since this boot")
    assert f.severity is Severity.DEGRADED
    assert f.title.key == "GPU fault in RIFE-ncnn"  # mpv and vspipe are ButterEye's
    assert f.cause.params["xids"] == "amdgpu page fault, amdgpu ring timeout"


def test_fault_names_put_nvidia_xids_first() -> None:
    assert fault_name(13) == "Xid 13"
    assert fault_name(AMD_PAGE_FAULT) == "amdgpu page fault"
    events = parse_journal_json(
        "\n".join([rec(PAGE_FAULT[0], 1), rec("NVRM: Xid 13, pid=1, name=vo, x", 5_000_000)])
    )
    assert xid_finding(XidScan(True, events), since_text="").cause.params["xids"] == (
        "Xid 13, amdgpu page fault"
    )


def test_the_journal_grep_matches_both_drivers() -> None:
    import re

    pat = re.compile(gpufault.JOURNAL_GREP)
    for line in (*PAGE_FAULT[:2], *RING_TIMEOUT[:2], "NVRM: Xid 13, x"):
        assert pat.search(line), line
    assert not pat.search(f"amdgpu {PCI}: amdgpu: SMU is initialized successfully!")


def _hw(*vendors: str) -> HardwareInfo:
    gpus = tuple(GpuInfo(f"0000:0{i}:00.0", v, v, None, None, None) for i, v in enumerate(vendors))
    vk = tuple(
        VulkanDevice(i, f"uuid-{i}", v, v, "discrete", 16 << 30) for i, v in enumerate(vendors)
    )
    return HardwareInfo(gpus, vk, "uuid-0" if vendors else None, None, 24)


def test_tensorrt_needs_an_nvidia_gpu() -> None:
    assert trt.has_nvidia_gpu(None)  # no report yet: unknown, nothing taken away
    assert trt.has_nvidia_gpu(_hw("NVIDIA"))
    assert trt.has_nvidia_gpu(_hw("AMD", "NVIDIA"))
    assert not trt.has_nvidia_gpu(_hw("AMD"))
    assert not trt.has_nvidia_gpu(_hw("Intel"))
    assert not trt.has_nvidia_gpu(_hw())


def test_a_16_gb_radeon_is_high_end() -> None:
    radeon = VulkanDevice(0, "u", "AMD Radeon RX 9070 XT", "AMD", "discrete", 16_767_217_664)
    assert select._high_end_gpu(radeon)
    twelve = VulkanDevice(0, "u", "12 GB card", "AMD", "discrete", 12 << 30)
    assert not select._high_end_gpu(twelve)


def test_vaapi_comes_after_nvdec() -> None:
    assert launcher.HWDEC.split(",") == ["nvdec-copy", "vaapi-copy", "auto-copy"]
    assert f"hwdec={launcher.HWDEC}\n" in launcher.CONF_TEMPLATE.read_text()


def _run(gpu: str | None, fps: float) -> BenchResult:
    m = BenchMeasurement(
        "rife-v4.26", select.BackendId.RIFE_NCNN, select.MODEL_HIGH, fps, fps, 0.01, True,
        0.5, 0.3, None, True, 0,
    )  # fmt: skip
    return BenchResult(
        BenchRequest(1920, 1080, Fraction(24000, 1001)),
        (m,),
        "rife-v4.26",
        datetime(2026, 12, 1, tzinfo=UTC),
        gpu,
    )


def test_setup_ignores_runs_from_another_or_unknown_gpu() -> None:
    ranked = (select.BackendId.RIFE_NCNN,)
    radeon = "00000000-0a00-0000-0000-000000000000"
    old_card = _run("bd54b9b9-d1a6-77a1-3aca-8d9ccd682c4c", 70.0)
    unknown = _run(None, 70.0)
    assert select._from_bench((old_card, unknown), ranked, radeon) is None
    here = _run(radeon.upper(), 60.0)  # any case
    picked = select._from_bench((old_card, unknown, here), ranked, radeon)
    assert picked is not None and picked[0].mpv_fps == 60.0
