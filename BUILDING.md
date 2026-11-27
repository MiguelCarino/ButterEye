# Building ButterEye

A release carries the Linux AppImage and the Windows installer, each with its Corresponding Source tar
and its own SHA256SUMS file. `.forgejo/workflows/release.yml` builds both on the Beelink when a `v*` tag
is pushed to Forgejo, tests the AppImage in six clean distribution containers (`appimage-test`) and on
the runner's own image (`appimage-runner`), and attaches the files to the Forgejo release. GitHub builds
nothing: its `windows.yml` only installs and tests the published installer on a real Windows machine.
The Fedora RPMs and the macOS disk image are built by hand, outside any workflow.

## Release files

| Platform | Architecture | Files | Built on | Job |
|---|---|---|---|---|
| Linux | x86-64 | `ButterEye-<v>-x86_64.AppImage`, `ButterEye-<v>-appimage-sources.tar`, `SHA256SUMS-appimage` | Beelink (`docker`, ubuntu:22.04) | `appimage` |
| Windows | x86-64 | `ButterEye-<v>-setup.exe`, `ButterEye-<v>-windows-sources.tar`, `SHA256SUMS-windows` | Beelink (`docker`, fedora:44, cross-built with Fedora's MinGW-w64) | `windows` |
| Linux | x86-64 | `buttereye-<v>-1.fc<N>.noarch.rpm`, `buttereye-vs-mvtools-*.fc<N>.x86_64.rpm`, `buttereye-vs-rife-ncnn-*.fc<N>.x86_64.rpm`, `buttereye-rife-ncnn-models-*.fc<N>.noarch.rpm`, `buttereye-vs-mvgpu-*.fc<N>.x86_64.rpm`, `*.fc<N>.src.rpm` | By hand (`packaging/build.sh`, mock, Fedora 44/45) | — |
| macOS | Arm64 | `ButterEye-<v>-macos-arm64.dmg`, `ButterEye-<v>-macos-sources.tar` | By hand (`packaging/macos/build-app.sh`, Homebrew bottles, Apple silicon Mac) | — |
| Linux | Arm64 | — | not built | — |

release.yml: "The macOS disk image and the Fedora RPMs are built by hand, as before". `<N>` is 44 or 45;
the plugin RPMs carry their own versions (their specs' `Version:`). unknown: how the hand-built files
reach the release (nothing in the repo attaches them), and whether the macOS `SHA256SUMS` is attached
and under which name.

## Release a version

The files are named from `__version__` in `buttereye/__init__.py` (pyproject.toml reads it from there;
`packaging/buttereye.spec` has its own `Version:`), so set both before tagging. release.yml does not
check that the tag matches the version.

```sh
git tag vX.Y.Z && git push origin vX.Y.Z     # on Forgejo: starts release.yml
git/ci run ButterEye release.yml tag=vX.Y.Z  # rebuild an existing tag's files (git/ci is in carino/beelink)
git/ci runs ButterEye                        # the last runs, with links
```

release.yml takes the tag through `workflow_dispatch` (input `tag`, required; the tag must exist on
Forgejo). It builds the tag's tree and attaches to the tag's release, as a push of the tag would. No job
in release.yml runs on the Mac.

Nothing reaches GitHub until `publish` is run by hand (Forgejo → Actions → publish → Run workflow on the
default branch, `release` = the tag): it pushes the tag, then makes or updates the GitHub release from
the Forgejo one, with its name, notes, pre-release flag and every attached file. When the tag reaches
GitHub, `.github/workflows/windows.yml` starts: it waits up to an hour for `ButterEye-*-setup.exe` and
`SHA256SUMS-windows` to appear on the GitHub release, checks the checksum, then installs the installer on
`windows-latest`, runs `buttereye doctor --json` and `tests/windows`, and uninstalls it. It attaches
nothing. It can also be run by hand on GitHub with a tag whose release already has the installer.

## Build by hand

Builds for others come from Forgejo's runners only. The commands below are for testing a change on your
own computer. Every script writes to `$XDG_CACHE_HOME/buttereye/...` (default `~/.cache/buttereye/`),
never into the repository.

### Linux (x86-64)

The AppImage builds only inside an x86-64 `ubuntu:22.04` container (the script refuses anything else);
`--install-build-deps` installs its apt list as root and exits, so both runs go in the same container
(the sources tar lists the checkout's files with git, hence `safe.directory`).
Pinned inputs are in `packaging/appimage/pins.sh` (Python 3.14.8 from python-build-standalone 20261009,
PySide6-Essentials 6.11.2, VapourSynth R81, FFmpeg 8.1.3, mpv 0.41.0, MVTools v29_2, the AppImage type-2
runtime 20251108, and others).

```sh
podman run --rm --platform linux/amd64 -v "$PWD:/src" \
    -v ~/.cache/buttereye-ci:/cache -e XDG_CACHE_HOME=/cache ubuntu:22.04 bash -c \
    '/src/packaging/appimage/build-appimage.sh --install-build-deps &&
    git config --global --add safe.directory /src && /src/packaging/appimage/build-appimage.sh'
```

Output in `<cache>/buttereye/appimage/`: `ButterEye-<v>-x86_64.AppImage`,
`ButterEye-<v>-appimage-sources.tar`, `SHA256SUMS`, `build-logs/`. `--no-sources` skips the sources tar
for a quick rebuild, never for a release. The build tree is `/var/tmp/buttereye-appimage`
(`BUTTEREYE_APPIMAGE_WORK`). Test the result with
`packaging/appimage/test-appimage.sh <the .AppImage> <results folder>` (add `--fuse` on a real host).

The RPMs, on Fedora (needs `mock` and membership of the `mock` group, `rpm-build`, `rpmdevtools`,
`python3-build`):

```sh
packaging/build.sh                    # all five packages, fedora-44-x86_64 and fedora-45-x86_64, mock, network off
packaging/build.sh --srpm-only        # just the SRPMs
SPECS="buttereye" packaging/build.sh fedora-44-x86_64
packaging/build-in-container.sh       # the same from a non-Fedora host, in a pinned fedora:44 amd64 container (podman)
```

Output in `~/.cache/buttereye/packaging/` (`SRPMS/`, `results/<chroot>/<package>/`).

### Linux (Arm64)

Not built.

### Windows

Cross-built on Linux with Fedora's MinGW-w64; nothing is built on Windows. As the `windows` job does, in
a `fedora:44` container (`--no-mock`: the container is the chroot; it refuses `--no-mock` outside a
container):

```sh
podman run --rm -v "$PWD:/src:ro" -v ~/.cache/buttereye-ci:/cache -e XDG_CACHE_HOME=/cache \
    fedora:44 bash -c 'dnf -y install git-core && git config --global --add safe.directory /src &&
    cd /src && packaging/windows/build-plugins.sh --no-mock && packaging/windows/build-installer.sh --no-mock'
```

On a Fedora dev box the same two scripts without `--no-mock` run in a mock chroot (`fedora-44-x86_64`;
needs `mock` and network). `build-plugins.sh` fetches the plugin sources through
`packaging/build.sh --srpm-only` itself. Pinned inputs are in `packaging/windows/pins.sh` (Python 3.14.8
embeddable, PySide6-Essentials 6.11.2, VapourSynth R81, FFmpeg 8.1.3 for ffms2, Vulkan-Tools 1.4.328.1).
Output in `<cache>/buttereye/windows/`: `ButterEye-<v>-setup.exe`, `ButterEye-<v>-windows-sources.tar`,
`SHA256SUMS`. `tools/wine-tests.sh` loads the plugins and installs, checks and uninstalls the installer
under Wine. `VCREDIST=/path/to/vc_redist.x64.exe` embeds Microsoft's runtime installer, only with a
licence to redistribute it.

### macOS

Apple Silicon only (`build-app.sh` refuses anything else); not built by any workflow. With Homebrew:

```sh
xcode-select --install
brew install python@3.14 mpv vapoursynth vapoursynth-mvtools ffms2 ffmpeg mkvtoolnix \
  molten-vk vulkan-loader vulkan-tools
brew install meson ninja cmake pkgconf glslang ncnn libomp vulkan-headers
packaging/macos/build-app.sh          # runs packaging/macos/build-plugins.sh first if its output is missing
```

Output in `~/.cache/buttereye/macos/`: `ButterEye-<v>-macos-arm64.dmg`, `ButterEye-<v>-macos-sources.tar`,
`SHA256SUMS`; the stage stays in `~/.cache/buttereye/macos-app/stage`. `--no-sources` skips the sources
tar, never for a release. `BUTTEREYE_BUNDLE_MKVMERGE=1` also carries mkvmerge. Pinned inputs are in
`packaging/macos/pins.sh`. Test with `BUTTEREYE_TEST_APP=<stage>/ButterEye.app tools/macos-tests.sh`.
The app needs macOS 27.2 or newer because it is built on macOS 27.2 (CHANGELOG 0.0.8).

## Notes

- Nothing is signed. The Windows installer is not code-signed (SmartScreen warns). The macOS app has
  only an ad-hoc signature (`codesign -s -`), no Developer ID and no notarisation. The RPMs are not
  signed.
- The two SHA256SUMS files are renamed (`-appimage`, `-windows`) because release-upload replaces a file
  of the same name.
- The Beelink's jobs have no FUSE, so the AppImage tests run extracted (`APPIMAGE_EXTRACT_AND_RUN`); the
  FUSE path is not tested anywhere.
- The release jobs have no download cache: the pinned downloads are fetched again on every run.
- The `windows` job checks out the tag with its whole history: `build.sh` dates the mvgpu tarball by
  mvgpu's last commit.
- Base images are pinned by digest in release.yml (ubuntu:22.04, ubuntu:24.04, debian:12, debian:13,
  fedora:44, archlinux:latest); bump the digest to update.
- Stale references: the comments in `packaging/appimage/build-appimage.sh` and `test-appimage.sh` still
  name `.github/workflows/appimage.yml`, and `packaging/README.md`'s "In CI" section still describes the
  Windows build on GitHub. Both moved to `.forgejo/workflows/release.yml` on 2026-11-25.
- Only on GitHub: the Windows install-and-test (`.github/workflows/windows.yml`), because there is no
  Windows machine here. GitHub's Windows runners have no GPU, so RIFE and mvgpu skip there.
