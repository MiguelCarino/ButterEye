<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# M1(a): mvgpu's search windows, retuned on the Radeon RX 9070 XT (2026-12-10)

**Question.** After the RDNA4 speed work (8f7fd46), mvgpu has time to spare on the
Radeon. Does a wider block search, a finer sub-pixel step or a larger source-frame
search buy quality on real footage?

**Answer.** One change does, and it costs nothing in speed: the levels between the
coarsest and full size refine ±2 instead of ±1, and the 4×4 blocks refine ±1 instead of
±2 (`MVGPU_RADII=8,2,2,1`, now the default). Nothing else helped. The output depends on
the settings, not on the GPU, so every GPU gets the same change.

## Method

`tools/perf/truth.py --engines mvgpu --set ~/.cache/buttereye-dev/truthset` (169 real
50/60 fps moments plus the 12 drawn scenes), then the leading settings on the 99
seven-frame moments (`--set ~/.cache/buttereye-dev/truthset7 --around`). The settings
were read from the environment by a dev build (`MVGPU_RADII`, `MVGPU_SUBPEL=n`,
`MVGPU_UNI_R`, all kept as tuning switches).

The columns are:
- worst: mean worst-areas SSIM.
- psnr: mean PSNR in dB.
- mse: mean whole-frame squared error against the current settings.
- flicker: mean flicker.
- drawn: mean worst areas on the drawn scenes.
- better / worse: moments whose worst areas moved by more than 0.01.

Two runs of the current settings gave identical numbers.

### 169 real moments

`RADII` is coarse, fine, full, four. The current settings are 8,1,2,2.

| settings | worst | psnr | mse | flicker | drawn | better | worse |
|---|---|---|---|---|---|---|---|
| current | 0.1741 | 36.79 | 0 | 47.58 | 0.6634 | | |
| SUBPEL=2 (¼ px) | 0.1755 | 36.78 | +0.12 % | 47.58 | 0.6640 | 13 | 10 |
| SUBPEL=3 | 0.1761 | 36.78 | +0.17 % | 47.56 | 0.6639 | 18 | 9 |
| RADII 12,1,2,2 | 0.1752 | 36.79 | +0.47 % | 47.32 | 0.6633 | 22 | 20 |
| RADII 16,1,2,2 | 0.1730 | 36.78 | +1.64 % | 48.01 | 0.6632 | 24 | 21 |
| RADII 8,2,2,2 | 0.1854 | 36.85 | +0.18 % | 47.05 | 0.6607 | 59 | 40 |
| RADII 8,3,2,2 | 0.1864 | 36.84 | +0.43 % | 47.15 | 0.6502 | 59 | 40 |
| RADII 8,1,3,2 | 0.1752 | 36.78 | +0.37 % | 47.71 | 0.6623 | 35 | 26 |
| RADII 8,1,2,3 | 0.1704 | 36.72 | +0.79 % | 47.85 | 0.6527 | 21 | 44 |
| UNI_R 48 | 0.1743 | 36.79 | −0.05 % | 47.64 | 0.6609 | 25 | 20 |
| UNI_R 96 | 0.1712 | 36.78 | +0.43 % | 47.37 | 0.6634 | 17 | 32 |
| UNI_R 128 | 0.1728 | 36.78 | +0.60 % | 47.21 | 0.6634 | 24 | 29 |
| RADII 8,2,3,2 | 0.1865 | 36.84 | +0.48 % | 47.15 | 0.6621 | 59 | 37 |
| RADII 12,2,2,2 | 0.1828 | 36.87 | +0.32 % | 46.71 | 0.6608 | 51 | 42 |
| RADII 6,2,2,2 | 0.1864 | 36.83 | −0.61 % | 46.73 | 0.6603 | 55 | 39 |
| RADII 8,2,2,2, SUBPEL=2 | 0.1859 | 36.84 | +0.30 % | 47.05 | 0.6606 | 60 | 39 |
| **RADII 8,2,2,1** | **0.1854** | **36.90** | **−0.49 %** | **46.85** | **0.6606** | 59 | 40 |
| RADII 8,2,2,2, UNI_R 48 | 0.1851 | 36.85 | +0.20 % | 47.12 | 0.6609 | 60 | 38 |
| RADII 6,2,2,1 | 0.1865 | 36.89 | −1.45 % | 46.49 | 0.6602 | 60 | 39 |

### 99 seven-frame moments

| settings | worst | psnr | mse | better | worse |
|---|---|---|---|---|---|
| current | 0.2460 | 37.15 | 0 | | |
| RADII 8,2,2,2 | 0.2472 | 37.16 | −0.13 % | 31 | 27 |
| **RADII 8,2,2,1** | **0.2524** | **37.21** | **−0.98 %** | 40 | 27 |
| RADII 6,2,2,1 | 0.2520 | 37.20 | +0.51 % | 38 | 29 |
| RADII 6,2,2,2 | 0.2464 | 37.15 | +1.38 % | 30 | 28 |

A coarse window of ±6 looked good on the first set but raised the error on the second,
so it stays at ±8.

### What changed on the drawn scenes

Pan, pan_odd and thin improved (thin: 65.0 → 69.8 dB). `large` (0.333 → 0.292) and
`small_fast` (0.457 → 0.433) got worse. Their mean went from 0.6634 to 0.6606.

### Speed

vspipe, 2×, real clip, best of three:

| size | before | after |
|---|---|---|
| 1920×1080 | 430 fps | 450 fps |
| 2560×1440 | 258 fps | 268 fps |
| 3840×2160 | 144 fps | 145 fps |

The 4×4 search now tries 9 positions instead of 25. That pays for the 25 positions
(was 9) at the small middle levels.

### Visual check

Old and new 2× renders of the Edgerunners clip, stacked, were shown on a separate
monitor; the in-between frames that differ most were also compared as stills:

- In normal motion they look the same.
- In the frames that differ most, both versions are broken in the same fast shots. The
  new one is sometimes cleaner around the eyes and sometimes has a small hole elsewhere.
- No new kind of artefact appeared.
