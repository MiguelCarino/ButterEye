<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<p align="center">
  <img src="buttereye/gui/icons/buttereye.svg" alt="ButterEye logo" width="128" height="128">
</p>

# ButterEye

**[Download and docs →](https://butter.carino.systems/)**

ButterEye is a free, open-source (AGPL-3.0-or-later) smooth-motion control center for
[mpv](https://mpv.io) on Linux: it interpolates video to a rate that suits your display with
RIFE (Vulkan, via VapourSynth), its own GPU motion-vector engine (mvgpu) or MVTools, live
in mpv or as an offline render. It works
with your distribution's own mpv and never edits your `mpv.conf`. Current release:
**0.0.8** (alpha, Fedora 44 and 45, with experimental Windows, macOS and AppImage
downloads; see [`CHANGELOG.md`](CHANGELOG.md) and the
[releases page](https://github.com/MiguelCarino/ButterEye/releases)). The design lives in
`docs/SCOPE.md` and `docs/design/GUI.md`; third-party components and their licences are
listed in [`THIRD-PARTY.md`](THIRD-PARTY.md).

Copyright (C) 2026 The ButterEye contributors. This program comes with ABSOLUTELY NO
WARRANTY; see the GNU Affero General Public License v3.0 or later, full text in
[`COPYING`](COPYING). Files ButterEye generates from its templates (`.vpy` scripts,
`buttereye.conf`, `input.conf` snippets, render job manifests) carry an additional
permission under AGPL section 7, in
[`LICENSES/AdditionRef-ButterEye-generated-output.txt`](LICENSES/AdditionRef-ButterEye-generated-output.txt)
(SCOPE §8.4; the wording is due a final check before the first public release). Both
files are shown in About, ship in the sdist and wheel (`license-files`), and must ship
as `%license` in the RPM.

## Install (Fedora 44 and 45)

Each [GitHub release](https://github.com/MiguelCarino/ButterEye/releases) carries the
RPMs for Fedora 44 (`.fc44`) and Fedora 45 (`.fc45`), x86_64, plus their source RPMs.
Download the files for your Fedora version from the release's **Assets** into one
folder, then install them with dnf, which pulls everything else (mpv, VapourSynth,
ffmpeg, PySide6, the fonts) from Fedora:

```sh
cd ~/Downloads/buttereye-0.0.8        # the folder holding the downloaded RPMs
# Fedora 45 (use fc44 on Fedora 44)
sudo dnf install ./buttereye-0.0.8-1.fc45.noarch.rpm \
    ./buttereye-vs-mvtools-*.fc45.x86_64.rpm \
    ./buttereye-vs-rife-ncnn-*.fc45.x86_64.rpm \
    ./buttereye-rife-ncnn-models-*.fc45.noarch.rpm \
    ./buttereye-vs-mvgpu-*.fc45.x86_64.rpm
```

`buttereye` and `buttereye-vs-mvtools` are the minimum (MVTools is the only engine
without a GPU); the RIFE plugin and its models add GPU smoothing on any Vulkan GPU, and
`buttereye-vs-mvgpu` adds the fast GPU motion-vector engine. `mkvtoolnix` (recommended)
keeps every audio and subtitle track in smooth copies. Then start **ButterEye** from your
desktop's application menu, or run `buttereye-gui` (`buttereye doctor` checks the setup
from a terminal). To update, download the newer RPMs and run the same command; to
remove, `sudo dnf remove 'buttereye*'`. The RPMs are not signed yet: install only files
downloaded from the releases page above.

The experimental NVIDIA TensorRT path is not in the RPMs (NVIDIA's licence does not allow
it); see "NVIDIA TensorRT" under [Status](#status) to set it up yourself.

**Coming later:** a COPR repository, so that `sudo dnf copr enable <owner>/buttereye`
and `sudo dnf install buttereye` install and update everything. It isn't published yet.

**macOS and Windows are experimental, not supported.** Fedora 44 and 45 are the
supported systems; other Linux distributions may work from source (see Dependencies
per platform) but are untested. Windows has had an experimental installer since 0.0.2 and
macOS an experimental disk image since 0.0.3. Ports to both other systems are
post-v1 work, held to the same bar as this one, and every step of each is written up
with its measurements in [docs/PLATFORMS.md](docs/PLATFORMS.md). Windows has an
installer that has been tested under Wine and on GitHub's Windows Server runners but
never on a real Windows PC with a GPU.

On macOS the short description is **released as an experimental download, measured on
one Mac; not supported** — Apple Silicon, one Apple M2, the machine it was written on.
**Measured there:** live smoothing runs in mpv with MVTools, `buttereye doctor` reports
nothing blocking, an offline render goes through `vspipe`, `ffmpeg` and `mkvmerge` end
to end, and every window opens and draws through Qt's real Mac platform
([`docs/design/screenshots/macos/`](docs/design/screenshots/macos/)) — drawn and
photographed, though, never yet driven by a person on a Mac.
**From 0.0.3 there is an experimental download: `ButterEye-<version>-macos-arm64.dmg`**,
a self-contained `ButterEye.app` (its own Python, Qt, VapourSynth, mpv, FFmpeg, MVTools,
RIFE, mvgpu and MoltenVK — no Homebrew needed) for Apple Silicon and macOS 27.2 or newer,
measured on that one Mac (see [Installing the macOS app](#installing-the-macos-app)).
The other route — Homebrew's `mpv`, `vapoursynth`, `vapoursynth-mvtools`, `ffms2`,
`ffmpeg`, `molten-vk`, `vulkan-loader` plus a build from `packaging/macos/` — still
works; the Homebrew tap written there is unpublished and **no formula has ever been
installed from it**. **Most of what a release would need is still unmeasured:** one
machine, one macOS version, no Intel Mac, no second user account. And some of it will
never exist on a Mac: the experimental NVIDIA TensorRT path cannot (no CUDA, no NVIDIA
GPU), and RIFE on an M2 is for offline copies only — about five times too slow for live
playback, where MVTools is what runs. Neither port is
supported, nothing here is an offer of support or a promise that one is coming;
[docs/PLATFORMS.md](docs/PLATFORMS.md) has every measurement and every gap, and
[docs/macos-release-bar.md](docs/macos-release-bar.md) puts the same evidence as a
release checklist with a verdict on each item.

### Any other Linux: the AppImage (experimental)

From 0.0.5 each release also carries `ButterEye-<version>-x86_64.AppImage`: one file
with ButterEye, its own Python, Qt, VapourSynth, mpv, FFmpeg and MVTools inside, for
x86-64 Linux with glibc 2.35 or newer (Ubuntu 22.04, Debian 12, Fedora 36 and later).
Nothing is installed:

```sh
chmod +x ButterEye-<version>-x86_64.AppImage
./ButterEye-<version>-x86_64.AppImage
```

It has been tested in clean containers of Ubuntu, Debian, Fedora and Arch in CI
([docs/appimage-trial.md](docs/appimage-trial.md) has the runs), not yet on many
desktops. Its mpv runs natively on Wayland and X11, with Vulkan or OpenGL, and
needs the system's Vulkan loader (`libvulkan.so.1`, which any desktop with a GPU
driver has). It smooths with MVTools only, no GPU engine; on Fedora the RPMs above
are the supported way and bring the GPU plugins.

### Installing the macOS app

Experimental, Apple Silicon only, macOS 27.2 or newer. The app is **not signed by an
Apple Developer ID and not notarised** (it carries only an ad-hoc signature), so macOS
blocks it the first time; this is the one step to get past that:

1. Open `ButterEye-<version>-macos-arm64.dmg` and drag **ButterEye** onto
   **Applications**.
2. Open **Terminal** and run, once:

   ```sh
   xattr -dr com.apple.quarantine /Applications/ButterEye.app
   ```

   This removes the "downloaded from the internet" mark from the app and everything
   inside it — including the mpv, ffmpeg and vspipe ButterEye starts in the
   background, which macOS would otherwise hold back one by one.
3. Open ButterEye from Applications as usual.

Without step 2, macOS refuses to start ButterEye and shows a warning instead. The
route Apple documents for that — try to open it once, then **System Settings ▸ Privacy &
Security ▸ Open Anyway** — has not been tried with this app, and the programs inside it
are checked separately when they first run, so step 2 is the route to use.
If ButterEye does start without it, its first-time setup runs the same command on the
app itself, so mpv, ffmpeg and vspipe are not held back; when it can't (a copy macOS
runs from a read-only place), `buttereye doctor` names any program still held back,
with the same command.

The command line is inside the app:

```sh
/Applications/ButterEye.app/Contents/MacOS/buttereye doctor
```

(`ButterEye` and `buttereye` are the same file there: macOS file names ignore case.)
The app writes one file outside its own folders: VapourSynth's
`~/.config/vapoursynth/vapoursynth.toml` gets a line telling VapourSynth which Python
the app carries, exactly as `vapoursynth config` would. To remove ButterEye, delete
the app (and, if you like, `~/Library/Application Support/ButterEye`,
`~/Library/Caches/ButterEye`, `~/Library/Logs/ButterEye` and that one line).

## Status

Alpha (0.0.8), last verified on the dev box (Fedora 45, RTX 4090 with NVIDIA 620.70.06,
mpv 0.41.0, VapourSynth R79) on 2026-11-14; first verified on Fedora 44 with VapourSynth
R72 on 2026-10-07. "Works" means it ran against the real tools, not a fake.

**Works for real**

- **Live play** (`ButterEye.play`, GUI Play page): starts mpv with ButterEye's own include
  and profile, inserts the `@buttereye` VapourSynth filter and monitors it. MVTools and
  RIFE-ncnn (Vulkan) both reach ACTIVE; toggling interpolation, applying a profile, detaching
  (mpv keeps playing) and discovering leftover filters all work.
  Broken, slow and frozen filters are detected and rolled back. A 1280×720 24 fps clip
  played at 48 fps with MVTools (2×) and at 60 fps with RIFE v4.25-lite (2.5×) with no
  new Xid faults.
- **Doctor and setup** (System page, setup wizard): real checks of mpv, the in-mpv probe,
  packages, Vulkan, kernel Xid faults, conflicting `mpv.conf` settings and render tools,
  in under a second. Setup proposes an engine, runs a real smoke test and only then saves.
- **Profiles and rules** (Profiles & Rules page): `config.toml` load/validate/save with
  conflict detection and atomic writes; the rule tester explains which rule matched.
- **Benchmark** (Benchmark page): measures every installed RIFE model, mvgpu and MVTools in
  vspipe and inside mpv, counts GPU faults, and can apply the recommendation.
- **Storage and About**: real folder sizes, packaged models, licence texts.
- **Lua helper in mpv**: Alt+b toggles the filter, Alt+B shows the status line.

- **NVIDIA TensorRT (experimental, opt-in)**: turn it on in **Details ▸ System ▸ Turn
  on…** (or `[general] trt_experimental = true` in `config.toml`). With a local `vstrt`
  build, live play, the speed test and smooth copies use RIFE through TensorRT; the
  GPU choices read "… · TensorRT", and the speed test runs once by itself so
  Automatic can choose it. A
  missing engine is built in the background on first use (about 30 s at 1080p);
  meanwhile the video plays with RIFE (Vulkan) and switches over when it's ready.
  On the RTX 4090: 1080p 2× at 262 fps and 23.976 → 60 at 101 fps in mpv, about
  4× the Vulkan path (`docs/spikes/m0l.md`). Setup, after adding NVIDIA's
  repositories as in `docs/spikes/m0k.md`:
  `contrib/build-vstrt.sh --with-python-deps --with-models`. The System checks list
  anything still missing, with the command that installs it.

**Not in this build yet** (the GUI shows an "isn't in this build yet" panel, BE-9001)

- Attaching to an mpv you started yourself, and acting on leftover-filter notices from
  the Play page (ATTACH / ORPHANS).
- Writing the include line into your `mpv.conf` for you (the line is shown to copy).
- Model downloads and installing a model from a file.

**Known gaps**

- The spike RPMs ship incomplete third-party licence texts (BE-1021 in About).
- **RIFE at 1080p inside mpv, `concurrent-frames`.** RIFE-ncnn now uses mpv
  `concurrent-frames=8` with the plugin's `gpu_thread` kept at 4 (SCOPE §4.4, decided
  2026-10-07). With the bundled build (9.33-0.2.spike), v4.26 at 1080p 2× of 23.976 fps
  measured ~56–58 fps in mpv (`--untimed`, startup included) against ~45–47 fps with 4,
  and no GPU faults in 9 runs. Latency and seek behaviour with 8 are not measured yet
  (M0(b)); a profile can still set `concurrent_frames` explicitly.

## Screenshots

Taken over the real core on the dev box. The top row and the speed test show the default
window and its Details dialog; the setup wizard and the rest come from the classic
multi-page window (`BUTTEREYE_DEV=1 … --classic`, see below). More are in
[`docs/design/screenshots/`](docs/design/screenshots/); the same views captured on an
Apple M2 are in [`docs/design/screenshots/macos/`](docs/design/screenshots/macos/),
which is a record of what the port looks like and not a claim that macOS is supported.

<table>
  <tr>
    <td align="center" valign="top"><img src="docs/design/screenshots/simple-playing.png" width="240" alt="The default window, playing a video smoothly"><br><sub>The default window, playing a video smoothly</sub></td>
    <td align="center" valign="top"><img src="docs/design/screenshots/simple-playing-dark.png" width="240" alt="The same window with a dark palette"><br><sub>The same window with a dark palette</sub></td>
    <td align="center" valign="top"><img src="docs/design/screenshots/simple-first-run.png" width="240" alt="First start: the GPU is measured in the background"><br><sub>First start: the GPU is measured in the background</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top"><img src="docs/design/screenshots/setup-wizard.png" width="280" alt="Setup wizard (classic window): checks first, nothing saved until the end"><br><sub>Setup wizard (classic window): checks first, nothing saved until the end</sub></td>
    <td align="center" valign="top"><img src="docs/design/screenshots/simple-details-speed.png" width="280" alt="Details: the in-mpv speed test"><br><sub>Details: the in-mpv speed test</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top"><img src="docs/design/screenshots/bench.png" width="400" alt="Benchmark results (classic window): RIFE v4.26 vs MVTools, in mpv and in vspipe"><br><sub>Benchmark results (classic window): RIFE v4.26 vs MVTools, in mpv and in vspipe</sub></td>
    <td align="center" valign="top"><img src="docs/design/screenshots/sessions.png" width="400" alt="Live session details (classic window): rates, engine, frame drops"><br><sub>Live session details (classic window): rates, engine, frame drops</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top"><img src="docs/design/screenshots/profiles.png" width="400" alt="Profiles &amp; Rules (classic window): built-in Quality, Balanced, Fast and CPU profiles"><br><sub>Profiles &amp; Rules (classic window): built-in Quality, Balanced, Fast and CPU profiles</sub></td>
    <td align="center" valign="top"><img src="docs/design/screenshots/system.png" width="400" alt="System checks (classic window): causes, fixes and raw evidence for each finding"><br><sub>System checks (classic window): causes, fixes and raw evidence for each finding</sub></td>
  </tr>
</table>

## Dependencies per platform

Fedora 44 and 45 are the supported systems; Windows and macOS are experimental. ButterEye
itself is Python 3.14 with PySide6 6.11+ (Essentials modules only); what does the work is
mpv (0.41+, with the VapourSynth filter), VapourSynth (`vspipe`), ffmpeg and the engine
plugins.

| | Develop and test | Build the release files | Run |
|---|---|---|---|
| **Linux** | Python 3.14, the distro PySide6, pytest, ruff, mypy; `mpv`, `vspipe` and `ffmpeg` for the integration tests, the `buttereye-*` RPMs for the devbox ones | RPMs: mock (and the `mock` group), `rpm-build`, `rpmdevtools`, `python3 -m build` (`packaging/build.sh`; on a non-Fedora host `packaging/build-in-container.sh` with podman). AppImage: an Ubuntu 22.04 container (`packaging/appimage/build-appimage.sh`, built on Forgejo) | RPMs: dnf pulls mpv, VapourSynth, ffmpeg and PySide6 from Fedora; `mkvtoolnix` recommended; a Vulkan GPU driver for RIFE and mvgpu. AppImage: glibc 2.35+ and the system's `libvulkan.so.1` |
| **macOS** | Homebrew's `python@3.14`, PySide6-Essentials from pip; `mpv`, `vapoursynth`, `vapoursynth-mvtools`, `ffms2`, `ffmpeg`, `molten-vk`, `vulkan-loader` for the integration tests (`tools/macos-tests.sh`) | the dmg, by hand on an Apple silicon Mac: `packaging/macos/build-app.sh` copies Homebrew's bottles into the app, so it needs those plus `vulkan-tools`, and for the plugins Apple's command line tools, `meson`, `ninja`, `cmake`, `pkgconf`, `glslang`, `ncnn`, `libomp`, `vulkan-headers` | the dmg: Apple silicon, macOS 27.2+, nothing else |
| **Windows** | no Windows setup: `mypy --platform win32 buttereye` checks the Windows code from any machine, and `tests/windows` runs on GitHub's Windows runner against the installed app | not built on Windows: the installer is cross-built on Linux with Fedora's MinGW-w64 (on Forgejo in a `fedora:44` container; on the dev box in a mock chroot, `packaging/windows/build-plugins.sh` then `build-installer.sh`). GitHub's Windows runner only installs and tests it | mpv (the installer brings its own Python, Qt and VapourSynth), Microsoft's Visual C++ runtime 14.50+, a Vulkan GPU driver for the GPU engines; ffmpeg and MKVToolNix for smooth copies |

Debian and Ubuntu: untested from source, which needs Python 3.14 (Debian 13 has 3.13); use
the AppImage. Building it there means running `build-appimage.sh --install-build-deps` as root
inside `ubuntu:22.04`, which installs its own list with apt.

Fedora 44 and 45 (on an Atomic desktop, inside a toolbox). The GUI uses the distro
PySide6, so the virtualenv sees system site-packages:

```sh
sudo dnf install python3 python3-pyside6 mpv vapoursynth-tools python3-vapoursynth ffmpeg-free mkvtoolnix
python3 -m venv --system-site-packages .venv
.venv/bin/pip install pytest pytest-qt pytest-asyncio ruff mypy
# to build the RPMs
sudo dnf install mock rpm-build rpmdevtools python3-build
sudo usermod -aG mock "$USER"
```

The engine plugins (`buttereye-vs-mvtools`, `buttereye-vs-rife-ncnn`,
`buttereye-rife-ncnn-models`, `buttereye-vs-mvgpu`) are the RPMs from the releases page
(see [Install](#install-fedora-44-and-45)) or from `packaging/build.sh`.

On a Mac, with Homebrew only:

```sh
xcode-select --install                    # Apple's compiler, for the plugins
brew install python@3.14 mpv vapoursynth vapoursynth-mvtools ffms2 ffmpeg mkvtoolnix \
  molten-vk vulkan-loader vulkan-tools
# to build ButterEye.app and its plugins
brew install meson ninja cmake pkgconf glslang ncnn libomp vulkan-headers
```

On Windows, to run the experimental installer:

```powershell
winget install --exact --id shinchiro.mpv
winget install --exact --id Microsoft.VCRedist.2015+.x64
winget install --exact --id Gyan.FFmpeg                 # smooth copies
winget install --exact --id MoritzBunkus.MKVToolNix     # keeps every track in smooth copies
```

## Run the GUI

```sh
.venv/bin/python -m buttereye.gui
```

(The `buttereye-gui` entry point does the same once the package is installed.)

ButterEye opens one small window with two drop zones. Drop a video on the left one
(or press **Open video…**, Ctrl+O) and it plays in mpv with smooth motion; drop one on
the right (or press **Convert a video…**, Ctrl+Shift+O) to save a smooth copy as a new
file. There are four choices:

- **Smooth motion** — on or off. Off: new videos play normally, and videos already
  playing turn smoothing off.
- **Target** — *Double (2×)*, *60 fps*, or *Match your display (N Hz)* (the display
  rate itself where the engine can make it; otherwise the highest whole division of
  it that can: 72 fps on 144 Hz, so every frame is up for two refreshes. With TensorRT
  set up, RIFE makes every second frame and motion vectors the rest, which reaches
  144 fps from film with RIFE's picture).
- **Smoothness** — *Auto (recommended)*, *Best quality — GPU*, *Lighter — GPU*,
  *Fastest — GPU (motion vectors)* or *CPU only*. Auto uses RIFE on the GPU when the
  speed test shows it can keep up; where it can't (4K, high rates, "Match your
  display"), the GPU motion-vector engine at full size; then a smaller picture or the
  CPU. *Best quality* and *Lighter* are hidden when RIFE can't run on this computer;
  *Fastest* shows once the system checks find the `buttereye-vs-mvgpu` package and a GPU
  (with or without RIFE). Installing it later starts one more speed test, so Auto can use
  it.
- **Picture** — *Standard*, *Sharper*, *Less banding* or *Sharper, less banding*.
  *Sharper* adds the bundled FSRCNNX shader (LGPL-3.0), which draws crisper edges when
  the video is smaller than the window (+0.5 to +1.25 dB over Lanczos in spike M0(o),
  ~1.7 ms of GPU per 4K frame); *less banding* turns on mpv's own debanding (no
  measurable GPU cost). Shaders and a `deband=yes` from your own `mpv.conf` stay as they
  are.
- **Video type** — *Auto*, *2D animation* or *3D or live action*. Auto looks at each
  video for about a second: hand-drawn animation holds each drawing for two or three
  frames, and where ButterEye finds that, it smooths the video with its 2D rules (RIFE
  first, motion vectors last, held drawings re-timed) and the row says "2D animation,
  detected". The other two choices decide it yourself.

To keep CPU and GPU load down, live CPU smoothing (MVTools) searches at full-pixel
precision (`pel=1`) from 720p up, switches to its faster block mode when it can't
keep up (4K on most CPUs; spike M0(p)), and converted files use the lighter software encoder
presets `libx265` *fast* and `libsvtav1` *8* (about 1.5-2× less CPU than *medium*/*6*,
for files a few % larger at the same quality setting); conversions keep MVTools at
`pel=2`. See SCOPE §7.5.

**GPU motion vectors** (`mvgpu/`, package `buttereye-vs-mvgpu`): ButterEye's own Vulkan
engine, a block motion search plus per-pixel vector selection on the GPU. On the RTX 4090
it plays 4K 23.976 → 119.88 at about 170 fps in mpv (RIFE manages 4K 2× only through
TensorRT); the picture is as good as RIFE on pans and anime and a little less exact on
fast objects, so Automatic uses it only where RIFE can't keep up, after the speed test
has measured it. Without the package nothing changes (the System checks note it with
`sudo dnf install buttereye-vs-mvgpu`). Smooth copies keep RIFE unless a profile asks
for mvgpu.

**TensorRT** (NVIDIA, experimental): once `contrib/build-vstrt.sh` has set it up, ButterEye
uses it (4–5× the Vulkan engine on the same GPU) unless you turn it off; there's no separate
switch to flip. When it falls short at full size, it smooths a smaller picture and
mpv scales it up (estimating motion at half resolution instead scored worse and cost about
twice as much, spike M0(x)).

**DRBA for 2D animation** (TensorRT, experimental, optional): `contrib/build-drba.sh` sets
up the DistilDRBA models. They treat animation differently from RIFE: what moves on every
frame (pans, zooms) is smoothed, and a character drawn on twos or threes keeps the pace it
was drawn at, with no bending between poses. That is a look, not more smoothness (RIFE with
held drawings re-timed moves the character evenly), so nothing takes it on its own: a
profile asks for it with `backend = "rife-trt"` and `model = "drba-v1"` (or
`"drba-v2_lite"`).

**The last frames on the GPU** (experimental, off by default; Details → Settings → Even
motion, or `buttereye play --gpu-frames`): for film on a fast screen, mpv plays RIFE's
frames at twice the film's rate and ButterEye's own Vulkan layer
(`VK_LAYER_BUTTEREYE_frames`, shipped in `buttereye-vs-mvgpu`) makes the rest with GPU
motion vectors as each picture goes to the screen, so those frames never pass through the
CPU. Same smoothness as the usual path, with about half of mpv's GPU time (spike M0(z)).
Linux on Wayland with mpv on Vulkan only. The layer is explicit: it loads only into an mpv
ButterEye starts with this on.

**Variable refresh (VRR, FreeSync, G-SYNC Compatible)**: on a fast screen it removes most
of the frames shown late. Smoothing film to 144 fps fullscreen, dropped frames fell from
18–88 a minute to 0–4 on one screen and from 18–38 to 2–4 on another, HDR included
(`docs/spikes/m0v.md`). Turn it on for fullscreen windows only (in Hyprland, `vrr = 2`):
always on can flicker on the desktop. Some monitors only offer it with a particular
setting in their own menu (one tested needed "FreeSync Premium", not "Adaptive-Sync").

**Picture-quality benchmark**: [docs/benchmark.md](docs/benchmark.md) scores every engine
against real in-between frames of openly licensed high-frame-rate footage, with the
commands to reproduce it.

**On-screen info**: when smoothing starts or changes, mpv shows one small line for a second
(rates, CPU or GPU and the method). Details → Settings sets how long (or off, or always)
and what it shows, and whether ButterEye keeps logs you can copy (Copy log, More logs).

**Bug reports**: System → Create bug report, or `buttereye doctor --report`, saves one
`.tar.gz` with the check results, your settings, speed tests and the ends of the logs.
Nothing is sent. File names, folders, your user name and your computer's name are taken
out unless you choose to include them (`--include-names`); look through it before you
share it. Copy log and Copy all as text leave them out too. `doctor --json` does not.

**Resolution**: when this computer can't smooth a video at its own size live, ButterEye
smooths a smaller picture and mpv scales it back up (*Lower if needed*, the default).
*Always full size* never does: it smooths at the video's own size even if some frames
drop.

The window wears the Carino Systems look (gold on near-black, IBM Plex and Red Hat
Display, from Fedora's font packages) though ButterEye isn't a Carino product.

**HDR10 videos** play as they are by default. Their row offers **Smooth HDR**
(experimental): ButterEye then smooths HDR10 too, and mpv still shows it as HDR10 (spike
M0(d): mpv's output colour parameters are identical with the filter on and off). The
choice is saved and applies to every HDR10 video; **Play HDR as is** turns it off. HLG
videos are not smoothed.

Converting an **HDR10** video makes an HDR10 copy: the picture stays 10-bit PQ / BT.2020
through RIFE or MVTools, and `libx265` (or `libsvtav1`) carries the source's mastering
display and light levels into the stream, with the same values written into the MKV's
colour fields. HDR10+ and Dolby Vision files with an HDR10 base layer become plain HDR10
(their scene-by-scene metadata can't follow new frames; you're told). HLG and Dolby
Vision profile 5 are refused. NVENC and VAAPI are offered for SDR only. See SCOPE §7.4.

Each playing video gets a row with its rates (for example "24 → 48 fps"), whether the
GPU or the CPU is smoothing it, a **Pause smoothing** button and **Let go** (mpv keeps
playing; ButterEye stops managing it).

The first start sets ButterEye up silently (checks, a short test run, settings) and
then measures your GPU in the background for about a minute; you can play videos while
it runs. ButterEye never edits your `mpv.conf`. **Details ▸** has the system checks
(with error codes and fix commands), the speed test, storage and licences.

Your choices are stored in `~/.config/buttereye/config.toml` as one profile, `simple`,
with a single rule that uses it. The earlier multi-page window (profiles, rules,
render) is still available for development: `BUTTEREYE_DEV=1 .venv/bin/python -m
buttereye.gui --classic`.

## The `buttereye` command

Everything the window does is also a command (SCOPE §4.1), over the same core:
`buttereye doctor [--trt]`, `setup [--trt-experimental]`, `play FILE [--profile ID]` (stays
until mpv closes; Ctrl+C leaves mpv playing), `render FILE [-o OUT] [--size WxH] [--target
2x|60] [--encoder E]`, `bench [--width W --height H --fps F] [--history] [--apply LABEL]`,
`profiles list|explain --fps F --height H`, `plugins`, `models`, `clean --dry-run|--engines…`,
`licence`, `--version`. Every command takes `--json` (one versioned document), `-v`/`-q`, and
honours `NO_COLOR`. Exit codes: 0 ok, 1 failure, 2 usage or config, 3 blocking `doctor`
issue, 4 dependency missing, 130 cancelled. `attach` and `detach` say they aren't in this
build yet.

## Building the RPMs

Build instructions for every release file: [BUILDING.md](BUILDING.md).

`packaging/` holds the specs for the application and its four plugin packages (SCOPE §9;
details in `packaging/README.md`). One command builds the SRPMs and rebuilds each in mock
for Fedora 44 and 45 with networking off, as the COPR will:

```sh
packaging/build.sh                    # or: packaging/build.sh --srpm-only
```

## Tests and checks

```sh
QT_QPA_PLATFORM=offscreen QT_ACCESSIBILITY=1 .venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/mypy buttereye/core buttereye/gui   # strict, see pyproject.toml
```

The suite runs under memory failsafes (`tools/memguard.py`). It refuses to start when less
than 4 GiB is available, and runs inside a systemd user scope capped at 8 GiB, so only the
tests are killed if they go over. A watchdog also stops the run and every mpv/vspipe it
started when the system falls below 3 GiB available. To change these, set
`BUTTEREYE_MEM_MAX_MIB`, `BUTTEREYE_MEM_START_MIB` or `BUTTEREYE_MEM_FLOOR_MIB`;
`BUTTEREYE_NO_MEMCAP=1` drops the cap but keeps the other two. `tools/perf/breakdown.py`
uses the same failsafes.

Markers: `integration` (needs `mpv` and `vspipe`), `gpu` (needs a real GPU), `devbox`
(needs the installed `buttereye-*` RPMs) are skipped automatically when their
requirements are missing; `manual` runs only with `--run-manual`. Tests never touch your
real `~/.config`: the `xdg_env` fixture points `HOME` and every XDG directory at
temporary directories.

## Layout

- `buttereye/core/` — GUI-free asyncio core; `api.py` is the facade the GUI and CLI use.
- `buttereye/core/testing/` — `FakeCore` and named scenarios, for tests only.
- `buttereye/gui/` — PySide6 front-end (thin layer over the core, thread bridge).
- `docs/` — scope, design, error codes (`docs/errors.md`), spike records.
