# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""Private names never reach a bug report (SCOPE §2), and what helps a maintainer
stays readable."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest

from buttereye.core.redact import Redactor, app_title
from buttereye.core.testing import scenarios as sc

HOME = "/home/annika"
STAMP = "2026-11-04 22:54:49,704 INFO"
SESSION = f"{STAMP} buttereye-core buttereye.core.mpvctl.session: "


def red(*names: str, home: str = HOME) -> Redactor:
    return Redactor(None, names, home=home, user="annika", host="annikas-pc.lan")


#: every line holds "secret" only in parts that must go
UNKNOWN = [
    "Failed to open /mnt/nas/Secret Show/S01E02.mkv.",
    "Cannot open file '/mnt/It's secret/a.webm': No such file or directory",
    "Error opening input file /media/disk/My: secret film [x].mkv.",
    "/run/media/annika/secret disk/clip: Permission denied",
    "source=/Volumes/Secret/x.mp4 size=1280x720",
    "open('/data/secret folder/file') failed",
    '"/data/secret folder/file" failed',
    "file:///srv/secret/a.mkv",
    "Could not open Secret film.mkv",
    "[mkv] secret.name.2024.MKV: broken index",
    "/home/annika/Videos/Secret",
    "~/Videos/Secret/a.mkv",
    "/home/annika/secret notes",
    "/tmp/secret.txt",
    r"C:\Users\annika\Videos\Secret show\a.mkv: bad",
    r"D:\secret\x",
    r"\\nas\secret\x.mkv",
    "smb://nas/secret/x.mkv",
    "https://secret.carino.systems/x",
    "http://nas.local:8096/secret?token=secret",
    "a → /mnt/x/secret (60 fps).mkv",
    "/opt/films/Secret.mkv",
    "loaded /usr/lib/x.so then /mnt/secret",
    "ffmpeg 2>/mnt/secret/x.log",
    "<b>/mnt/secret</b>",
    "subtitle secret.eng.srt loaded, also secret.ass",
]


@pytest.mark.parametrize("text", UNKNOWN)
def test_unknown_names_and_folders_go(text: str) -> None:
    out = red().line(text)
    assert "secret" not in out.lower() and "annika" not in out, out
    assert "<" in out


NAMES = [
    "Secret： A Film — Theme ｜ Let You Down by Podsiadło [BnnbP7pCIvQ].webm",
    "It's a \"secret\" (2024): part 1.mkv",
    "secret",
    "[Group] Secret - 01 [1080p].mkv",
    "秘密 secret é.mkv",
    "secret $1 \\1 .* film.mp4",
]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    "line",
    ["{n}: dropping frames", "Playing: /x/{n}", "a {s} b", "'{n}'", "{n} → /mnt/q/{s} (60 fps).mkv",
     "x: {j}"],
)  # fmt: skip
@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_known_names_go_in_every_spelling(name: str, line: str, form: str) -> None:
    stem = name.rpartition(".")[0] or name
    text = line.format(n=name, s=stem, j=json.dumps(name))
    out = red("/v/" + name).line(unicodedata.normalize(form, text))
    assert "secret" not in out.lower(), out


def test_one_name_one_placeholder() -> None:
    r = red("/v/One film.mkv", "/v/Two film.mkv")
    assert r.line("One film.mkv: ok") == "<file-1>.mkv: ok"
    assert r.line("saved /v/Two film.mkv") == "saved <path>/<file-2>.mkv"
    assert r.line("ONE FILM") == "<file-1>"


KEPT = [
    "[ffmpeg/video] vp9: vt decoder cb: output image buffer is null: -12909, reconfig 1",
    "[ao/coreaudio] unable to set the layout on the audio unit ([206][255][255]/-50)",
    "smoothing 23.98 → 47.959 fps at 1920 × 1080, 24000/1001, and/or 1/96",
    "/usr/lib64/buttereye/vapoursynth/libmvgpu.so: undefined symbol: vkCreate",
    "loaded /opt/homebrew/lib/libvapoursynth.dylib",
    '  File "/usr/lib/python3.14/re.py", line 3, in sub',
    "    return re.sub(a, b)",
    "sudo dnf install ./buttereye-*.rpm",
    "<bundle>/vapoursynth/mvtools.dylib",
    "https://github.com/MiguelCarino/ButterEye/issues",
    "NVRM: Xid (PCI:0000:01:00): 109, pid=1234, name=mpv",
    "GPU 3f2a7c1e-0000-0000-0100-000000000000",
    "",
]


@pytest.mark.parametrize("text", KEPT)
def test_useful_lines_stay_as_they_are(text: str) -> None:
    assert red().line(text) == text


def test_reasons_and_own_folders_stay(tmp_path: Path) -> None:
    assert red().line("/mnt/a b/c: Permission denied") == "<path>: Permission denied"
    paths = sc.fake_paths(tmp_path)
    r = Redactor(paths, home=str(tmp_path), user="annika", host="h")
    out = r.line(f"bad key in {paths.config_file} (revision 4)")
    assert out.endswith("config.toml (revision 4)") and "~" in out and str(tmp_path) not in out
    # the home folder of somebody whose name starts the same is no home of ours
    assert red().line("/home/annika2/x") == "<path>"


def test_user_and_computer_names() -> None:
    assert red().line("annika@annikas-pc.lan (ANNIKA)") == "<user>@<computer> (<user>)"
    r = Redactor(None, home="/root", user="root", host="fedora")
    assert r.line("root on fedora") == "root on fedora"


def test_titles_are_learnt_from_the_log() -> None:
    title = "Secret: a film.webm"
    assert app_title(SESSION + title + ": dropping: 3 %") == title
    assert app_title(SESSION + "Secret film.xyz: ok: fine") == "Secret film.xyz"
    assert app_title(SESSION + "session ab12: mpv is not answering") is None
    assert app_title(f"{STAMP} T buttereye.core.bench.runner: mvgpu: 3 fps") is None
    r = red()
    lines = r.app_log([SESSION + title + ": smoothing", f"{STAMP} T asyncio: secret: a film"])
    assert lines[0] == SESSION + "<file-1>.webm: smoothing"
    assert "secret" not in "\n".join(lines).lower()
    assert r.tool_log(["cannot read Secret: a film"]) == ["cannot read <file-1>"]
    # the lines Copy log keeps name no logger
    assert red().app_log([f"{STAMP} {title}: ok"], item=True) == [f"{STAMP} <file-1>.webm: ok"]


def test_mpv_tags_tracks_and_scripts() -> None:
    log = [
        "Playing: Secret stream",
        "● Subs   --sid=1  --slang=eng  'It's secret' (subrip)",
        "File tags:",
        " Title: Secret",
        " Comment: more secret",
        "● Video  --vid=1               (vp9 1920x1080 23.9795 fps) [default]",
        "[discord] now playing Secret",
        "[user_script] secret",
        "[vapoursynth] Frame requested during init! This is unsupported.",
        "Exiting... (Quit)",
    ]
    out = red().tool_log(log, mpv=True)
    assert "secret" not in "\n".join(out).lower(), out
    assert out[1] == "● Subs   --sid=1  --slang=eng  '<title>' (subrip)"
    assert out[5] == log[5] and out[-2:] == log[-2:]
