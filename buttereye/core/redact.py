# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 The ButterEye contributors
"""Takes private names out of text meant for a bug report (SCOPE §2): media file
names, folders, the home path, the user's and the computer's name.

Used by Copy log, Copy all as text and ``doctor --report``. When a name's end
can't be told (names hold spaces, colons and quotes), more is taken out rather
than less: a report that lost some words is still useful, a leaked name can't be
taken back.

What stays readable: ButterEye's own folders, mpv's config folder and the
system's folders, because they say which copy of a program or plugin is in use.
One name gets one placeholder (``<file-1>.mkv``) for a ``Redactor``'s whole life,
so a report still shows which lines are about the same video.
"""

from __future__ import annotations

import getpass
import json
import os
import platform
import re
import sys
import unicodedata
from collections.abc import Iterable
from pathlib import Path

from buttereye.core.types import Paths

#: file types whose name says what somebody watches (video, audio, subtitles,
#: playlists and what comes with a download)
_EXT = (
    "mkv mk3d mka mks mp4 m4v m4a m4b mov avi webm ts m2ts m2t mts wmv wma asf flv f4v mpg mpeg "
    "m2v vob evo ogv ogm ogg oga 3gp 3g2 rm rmvb divx xvid y4m yuv h264 h265 264 265 hevc av1 "
    "ivf mxf dv nut gif mp3 flac opus wav ac3 eac3 dts aac thd srt ass ssa vtt sup sub idx iso "
    "ifo bdmv mpls m3u m3u8 pls cue nfo torrent part"
).split()
#: not before "(": ``re.sub(`` in a traceback is no file
_MEDIA = re.compile(r"\.(?:" + "|".join(sorted(_EXT, key=len, reverse=True)) + r")(?![\w(])", re.I)

#: folders that belong to the system or to installed programs
_SYSTEM = (
    "/usr", "/opt", "/etc", "/lib", "/lib64", "/bin", "/sbin", "/dev", "/proc", "/sys", "/nix",
    "/System", "/Library", "/Applications", "C:\\Windows", "C:\\Program Files",
    "C:\\Program Files (x86)", "C:\\ProgramData",
)  # fmt: skip

#: account and computer names that name nobody
_COMMON = frozenset(
    "root user users admin administrator guest home host localhost video videos media movie movies "
    "film films clip test tests sample input output source builder runner build mpv ffmpeg fedora "
    "ubuntu debian linux macos darwin windows unknown default buttereye none".split()
)

#: the reason at the end of "path: reason", worth keeping
_REASON = re.compile(
    r":\s+(?:No such file or directory|Permission denied|Is a directory|Not a directory|"
    r"File exists|Read-only file system|No space left on device|Input/output error|"
    r"Invalid data found when processing input|Invalid argument|Operation not permitted|"
    r"cannot open shared object file[^/\\]*)\.?\s*$",
    re.I,
)
_URL = re.compile(r"\b(?:https?|ftps?|smb|nfs|sftp|rtsp|rtmp)://[^\s'\"<>]+", re.I)
#: pages ButterEye's own messages link to; any other address may be somebody's server
_PUBLIC = re.compile(
    r"https://(?:(?:[\w-]+\.)*(?:github\.com|fedorainfracloud\.org|mpv\.io)"
    r"|(?:butter|git)\.carino\.systems)(?:/|$)",
    re.I,
)
#: where an absolute path can begin; "~/" too. Not after a word ("24/1", "and/or")
_START = re.compile(
    r"(?:\bfile:/+(?=[^\s/])"
    r"|(?<![\w.~/)\]<\\\U000F0000-\U0010FFFF])/(?=[^\s/])"
    r"|(?<![\w/])~[\\/]"
    r"|(?<!\w)[A-Za-z]:[\\/]"
    r"|(?<![\w\\])\\\\(?=[^\s\\]))"
)
_QUOTES = {"'": "'", '"': '"', "`": "`", "‘": "’", "“": "”", "«": "»"}

# tool logs
_TRACK = re.compile(r"--[vas](?:id|lang)=")
_TAGS_HEAD = re.compile(r"^(?:\[[^\]]*\]\s*)?(?:File tags|Metadata)\s*:", re.I)
_TAG = re.compile(r"^(\s+[^:]{1,60}?\s*:\s?).*$")
_PLAYING = re.compile(r"^((?:\[[^\]]*\]\s*)?(?:Playing|Opening|Loading|Title|icy-title)\s*:\s*).+$")
_MODULE = re.compile(r"^\[([^\]]+)\]\s")
#: mpv's own log prefixes. Any other prefix is a user's script, and scripts print
#: titles (what is playing, what was searched for)
_MPV_MODULES = frozenset(
    "ad af ao autoconvert buttereye cache cplayer curl demux display-tags encode ffmpeg file "
    "global hwdec input ipc lavf lavfi libass libplacebo mkv osd recorder stream sub term-msg "
    "user_filter_wrapper vaapi vapoursynth vd vf vo vulkan".split()
)
_APP_LINE = re.compile(
    r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ [A-Z]+ (?:\S+ (buttereye[\w.]*): )?)(.*)$"
)
#: these loggers begin a line with the video's title
_TITLED = ("buttereye.core.mpvctl.session", "buttereye.core.render.jobs")
_NOT_A_TITLE = re.compile(r"^(?:session|TensorRT engine|could not|rule evaluation|power state)\b")


def app_title(line: str, *, item: bool = False) -> str | None:
    """The video title at the start of a line of gui.log, or None. ``item``: a line
    kept by ``filelog`` for one video, which names no logger."""
    m = _APP_LINE.match(line)
    if m is None or _NOT_A_TITLE.match(m[3]):
        return None
    if m[2] not in _TITLED and not (item and m[2] is None):
        return None
    return _leading_title(m[3])


def _leading_title(message: str) -> str | None:
    ends = [e.end() for e in _MEDIA.finditer(message) if message.startswith(":", e.end())]
    if ends:
        return message[: ends[0]]
    other = re.search(r"\.\w{1,5}(?=: )", message)
    if other is not None:
        return message[: other.end()]
    head, sep, _rest = message.rpartition(": ")  # no extension: up to the last colon
    return head if sep else None


def _quote(text: str) -> str:
    """Percent-encoded as in a file:// address (urllib is for the downloader only)."""
    return "".join(
        c if c.isascii() and (c.isalnum() or c in "/-_.~")
        else "".join(f"%{b:02X}" for b in c.encode("utf-8", "surrogateescape"))
        for c in text
    )  # fmt: skip


class Redactor:
    """One per report or copied log. ``names``: files known to be private, as
    paths or bare names; more can be added with ``learn``."""

    def __init__(
        self,
        paths: Paths | None = None,
        names: Iterable[str] = (),
        *,
        home: str | None = None,
        user: str | None = None,
        host: str | None = None,
    ) -> None:
        self._home = home if home is not None else os.path.expanduser("~")
        self._labels: dict[str, str] = {}  # what to find -> its placeholder
        self._numbers: dict[str, int] = {}
        self._pattern: re.Pattern[str] | None = None
        self._folded: dict[str, str] = {}
        self._stash: list[str] = []
        self._kept = {f.casefold(): shown for f, shown in self._kept_folders(paths).items()}
        self._kept_re = self._any_of(self._kept)
        self._home_re = self._any_of(self._spellings(self._home)) if self._has_home() else None
        self._people = self._identity(user, host)
        for n in names:
            self.learn(n)

    # ------------------------------------------------------------ what is known
    def learn(self, name: str) -> None:
        """A media file (path or bare name): found wherever it appears, with or
        without its folder and its extension."""
        name = name.strip()
        # a backslash divides folders on Windows only; elsewhere names may hold one
        windows = re.match(r"[A-Za-z]:[\\/]|\\\\", name) is not None
        base = re.split(r"[\\/]" if windows else "/", name)[-1]
        if not base or base in (".", ".."):
            return
        stem, dot, ext = base.rpartition(".")
        if not stem or not re.fullmatch(r"\w{1,5}", ext):
            stem, dot, ext = base, "", ""
        key = unicodedata.normalize("NFC", stem).casefold()
        number = self._numbers.setdefault(key, len(self._numbers) + 1)
        label = f"<file-{number}>"
        self._label(base, label + (dot + ext if dot else ""))
        if len(stem) >= 4 and key not in _COMMON and not stem.isdigit():
            self._label(stem, label)
        self._pattern = None

    def _label(self, text: str, label: str) -> None:
        for form in ("NFC", "NFD"):  # macOS file systems hand out either
            t = unicodedata.normalize(form, text)
            escaped = t.encode("unicode_escape").decode("ascii")
            for spelling in (t, _quote(t), escaped, json.dumps(t)[1:-1], t.replace("\\", "\\\\")):
                self._labels.setdefault(spelling, label)

    def _has_home(self) -> bool:
        return len(self._home.rstrip("\\/")) > 3

    @staticmethod
    def _spellings(folder: str) -> list[str]:
        """A folder as programs print it: resolved, and with the backslashes of
        Windows doubled (reprs, JSON) or turned round."""
        out: list[str] = []
        for f in (folder, os.path.realpath(folder) if os.path.isabs(folder) else folder):
            f = f.rstrip("\\/")
            for s in (f, f.replace("\\", "\\\\"), f.replace("\\", "/"), _quote(f)):
                if s and s not in out:
                    out.append(s)
        return out

    @staticmethod
    def _any_of(texts: Iterable[str]) -> re.Pattern[str]:
        alt = "|".join(re.escape(t) for t in sorted(set(texts), key=len, reverse=True))
        # a whole folder name: /home/ann is not the start of /home/anna
        return re.compile(rf"(?:{alt})(?![\w-])", re.I)

    def _kept_folders(self, paths: Paths | None) -> dict[str, str]:
        """Folder as printed -> as shown (the home folder is "~")."""
        own: list[Path] = [Path(sys.prefix), Path(sys.base_prefix)]
        own.append(Path(__file__).resolve().parents[2])
        if paths is not None:
            own += [
                paths.config_file.parent, paths.mpv_include.parent, paths.user_mpv_conf.parent,
                paths.data_dir, paths.cache_dir, paths.state_dir, paths.logs_dir,
                paths.runtime_dir, paths.rpm_plugin_dir, paths.rpm_data_dir,
            ]  # fmt: skip
        found: dict[str, str] = {}
        homes = self._spellings(self._home) if self._has_home() else []
        for folder in own:
            text = os.fspath(folder)
            if len(folder.parts) < 2 or text.rstrip("\\/") in homes:
                continue  # "/" or the home folder itself: everything would be kept
            shown = text
            for h in homes:
                if text.lower().startswith(h.lower()) and text[len(h) : len(h) + 1] in ("/", "\\"):
                    shown = "~" + text[len(h) :]
                    found.setdefault(shown, shown)
                    break
            for s in self._spellings(text):
                found.setdefault(s, shown)
        return found

    def _identity(self, user: str | None, host: str | None) -> list[tuple[re.Pattern[str], str]]:
        if user is None:
            try:
                user = getpass.getuser()
            except Exception:  # no account entry (containers)
                user = ""
        host = platform.node() if host is None else host
        words = {
            user: "<user>",
            re.split(r"[\\/]", self._home.rstrip("\\/"))[-1]: "<user>",
            host: "<computer>",
            host.split(".")[0]: "<computer>",
        }
        return [
            (re.compile(rf"(?<!\w){re.escape(w)}(?!\w)", re.I), label)
            for w, label in sorted(words.items(), key=lambda kv: -len(kv[0]))
            if len(w) >= 3 and w.casefold() not in _COMMON
        ]

    # ----------------------------------------------------------------- redacting
    def text(self, text: str) -> str:
        return "\n".join(self.line(ln) for ln in text.split("\n"))

    def app_log(self, lines: Iterable[str], *, item: bool = False) -> list[str]:
        """gui.log, or (``item``) the lines ``filelog`` keeps for one video: titles
        come first in a line."""
        lines = list(lines)
        for ln in lines:
            title = app_title(ln, item=item)
            if title is not None:
                self.learn(title)
        return [self.line(ln) for ln in lines]

    def tool_log(self, lines: Iterable[str], *, mpv: bool = False) -> list[str]:
        """The output of mpv, vspipe or ffmpeg: also without tags, track titles
        and what the user's own mpv scripts print."""
        out: list[str] = []
        in_tags = False
        for ln in lines:
            if _TAGS_HEAD.match(ln):
                in_tags = True
                out.append(self.line(ln.split(":", 1)[0] + ":"))
                continue
            body = _MODULE.sub("", ln) if in_tags else ln
            if in_tags and body[:1].isspace():
                tag = _TAG.match(body)
                out.append(tag[1] + "<tag>" if tag else "  <tag>")
                continue
            in_tags = False
            m = _MODULE.match(ln)
            if mpv and m and m[1].split("/")[0].lower() not in _MPV_MODULES:
                out.append(f"[{self.line(m[1])}] <script message left out>")
                continue
            if mpv and _TRACK.search(ln):
                first, last = ln.find("'"), ln.rfind("'")
                if last > first >= 0:
                    ln = ln[:first] + "'<title>'" + ln[last + 1 :]
            playing = _PLAYING.match(ln)
            if playing and mpv:
                known = self.line(ln)
                out.append(known if re.search(r"<file-\d+>\S*$", known) else playing[1] + "<file>")
                continue
            out.append(self.line(ln))
        return out

    def value(self, value: object) -> object:
        """JSON data with every string redacted (keys stay)."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {k: self.value(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.value(v) for v in value]
        return value

    def _hold(self, text: str) -> str:
        """Finished text as one private character, so no later step reads it."""
        self._stash.append(text)
        return chr(0xF0000 + len(self._stash) - 1)

    def line(self, line: str) -> str:
        if not line.strip():
            return line
        self._stash = []
        s = "".join(c for c in line if not 0xF0000 <= ord(c) <= 0x10FFFF)
        s = _URL.sub(lambda m: self._hold(m[0] if _PUBLIC.match(m[0]) else "<address>"), s)
        names: set[str] = set()
        if self._labels:
            if self._pattern is None:
                alt = "|".join(
                    re.escape(t) for t in sorted(self._labels, key=len, reverse=True)
                )
                self._pattern = re.compile(rf"(?<!\w)(?:{alt})(?!\w)", re.I)
                self._folded = {k.casefold(): v for k, v in self._labels.items()}

            def name(m: re.Match[str]) -> str:
                c = self._hold(self._folded.get(m[0].casefold(), "<file>"))
                names.add(c)
                return c

            s = self._pattern.sub(name, s)
        s = s.replace("<bundle>", self._hold("<bundle>"))  # bench.runner's mark for the app
        s = self._kept_re.sub(lambda m: self._hold(self._kept[m[0].casefold()]), s)
        if self._home_re is not None:
            s = self._home_re.sub("~", s)
        s = self._paths(s, names)
        s = self._media_names(s, names)
        for pattern, label in self._people:
            s = pattern.sub(label, s)
        return self._release(s)

    def _release(self, s: str) -> str:
        for _ in range(4):  # held text may hold held text
            t = "".join(
                self._stash[ord(c) - 0xF0000] if 0xF0000 <= ord(c) <= 0x10FFFF else c for c in s
            )
            if t == s:
                break
            s = t
        return s

    def _paths(self, s: str, names: set[str]) -> str:
        """Absolute paths outside the kept folders."""
        starts = [m.start() for m in _START.finditer(s)]
        if not starts:
            return s
        out = [s[: starts[0]]]
        for a, b in zip(starts, [*starts[1:], len(s)], strict=True):
            part = s[a:b]
            if self._is_system(part):
                out.append(part)
                continue
            mark = "~/<path>" if part.startswith("~") else "<path>"
            known = max((i for i, c in enumerate(part) if c in names), default=-1)
            media = [m.end() for m in _MEDIA.finditer(part)]
            close = _QUOTES.get(s[a - 1]) if a else None
            if known >= 0 or media:
                end = max(known + 1, media[-1] if media else 0)
                tail = part[known] if known + 1 == end else ""
                out.append(self._hold(mark + ("/" + self._release(tail) if tail else "")))
            elif close and close in part:
                end = part.rindex(close)
                out.append(self._hold(mark))
            else:
                reason = _REASON.search(part)
                end = reason.start() if reason else len(part.rstrip())
                out.append(self._hold(mark))
            out.append(part[end:])
        return "".join(out)

    @staticmethod
    def _is_system(part: str) -> bool:
        p = re.sub(r"^file:(?://)?", "", part).replace("\\\\", "\\").replace("/", "\\").lower()
        for folder in _SYSTEM:
            f = folder.replace("/", "\\").lower()
            if p.startswith(f) and not re.match(r"[\w-]", p[len(f) : len(f) + 1]):
                return True
        return re.fullmatch(r"/\W*", part.strip()) is not None  # no name in it at all

    def _media_names(self, s: str, names: set[str]) -> str:
        """Names of media files nobody told us about: a name can hold anything, so
        it is taken to begin where the line's text (or a quotation) does."""
        while True:
            ends = [m.end() for m in _MEDIA.finditer(s)]
            if not ends:
                return s
            end = ends[-1]
            begin = 0
            for m in (_APP_LINE.match(s), _MODULE.match(s)):
                if m is not None:
                    begin = m.end(1) if m.re is _APP_LINE else m.end()
            for i in range(end - 1, begin - 1, -1):
                if s[i] in names or (
                    0xF0000 <= ord(s[i]) <= 0x10FFFF
                    and self._stash[ord(s[i]) - 0xF0000].startswith(("<", "~/<"))
                ):
                    begin = i + 1
                    break
            lead = len(s[begin:end]) - len(s[begin:end].lstrip())
            opened = s.find('"', begin, end)
            if opened >= 0 and s.startswith('"', end):
                begin, lead = opened + 1, 0
            s = s[: begin + lead] + self._hold("<file>") + s[end:]


__all__ = ["Redactor", "app_title"]
