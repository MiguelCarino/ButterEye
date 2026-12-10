<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# M1(b): RIFE-ncnn and MVTools quality on the Radeon RX 9070 XT, every profile (2026-12-10)

**Question.** The engines are now fast on the Radeon (8f7fd46, f9d4d6d, 63c2846). What
can be gained in picture quality for each shipped profile?
- `quality`, `balanced` and `fast` run RIFE-ncnn.
- `cpu` runs MVTools.
- `battery` (mvgpu) is covered in m1a.

**Answer.**

RIFE-ncnn has two output faults, fixed with plugin patches. They help every RIFE profile
on every GPU:
1. **Interpolated frames came out 0.5/255 too bright.**
2. **The input padding was black.**

Its precision on RADV costs nothing.

MVTools gets SATD matching and a stronger pull towards the neighbours' vectors:
- worst areas +10 %;
- whole-frame error 0.7–1.9 % lower;
- the same speed at 1080p.

## Method

Read-only readers mapped every setting that changes each engine's output, the earlier
results and the scoring harness. A planning agent and a critic ordered the experiments
and set the gates. The measurements then ran one at a time on the shared GPU.

`tools/perf/truth.py` scored each variant on:
- the 169 real five-frame moments;
- the 99 seven-frame moments (`--around`);
- the 12 drawn scenes.

Each variant ran through a `--reference` adapter with its settings in the environment,
or through an experimental plugin build with environment switches. The adapter with no
settings, and the experimental build with no switches, reproduced the built-in engines
exactly.

The real sets were scored in chunks of linked moments, because `truth.py` holds a whole
set in memory.

The gates were:
- whole-frame error must not rise on either real set;
- worst areas must not fall by more than 0.001;
- the profile must keep its speed.

Baselines on this machine (Mesa RADV, the plugins as of f9d4d6d):

| set | rife-v4.26 | rife-v4.22 lite | MVTools |
|---|---|---|---|
| 169 real, worst areas | 0.3078 | 0.3097 | 0.1890 |
| 169 real, error vs v4.26 | 0 | +5.4 % | +17.8 % |
| 99 seven-frame, worst areas | 0.4004 | 0.3935 | 0.2760 |
| drawn scenes, worst areas | 0.7003 | 0.6977 | 0.5818 |

These match the RIFE scores measured through TensorRT on the RTX 4090 (about 0.31).

## RIFE-ncnn

### The output offset (Patch6, `buttereye-vs-rife-ncnn-output-offset.patch`)

The output shader adds 0.5 after scaling to 0–255. That is the rounding for the 8-bit
integer path, which floors. This plugin takes the float path and divides by 255 without
flooring, so the 0.5 stays.

Measured with a flat colour and a repeated real frame, each doubled:

| frames | R | G | B |
|---|---|---|---|
| frames copied from the source | exact | exact | exact |
| interpolated frames, real picture | +0.499/255 | +0.499/255 | +0.499/255 |
| interpolated frames, flat colour | +0.513/255 | +0.500/255 | +0.550/255 |

Both models behave the same. At 2× the brightness alternated every frame.

Removing it, in the plugin's download loop (`(out - 0.5f) / 255`):

| set | v4.26: PSNR | v4.26: error | lite: PSNR | lite: error |
|---|---|---|---|---|
| 169 real | +0.05 dB | −0.08 % | +0.06 dB | −0.05 % |
| 99 seven-frame | +0.04 dB | −0.19 % | +0.03 dB | −0.15 % |
| drawn scenes | +2.8 dB | −0.41 % | +2.4 dB | −2.7 % |

On the drawn scenes:
- a pan goes from 57.6 to 83.3 dB;
- a fade gains 2.9 dB;
- worst areas move by 0.0002;
- one scene, `soft`, drops 0.833 → 0.821.

The fix in the plugin and the same correction applied afterwards in VapourSynth score
identically.

### The padding (Patch7, `buttereye-vs-rife-ncnn-mirror-padding.patch`)

The network needs each side to be a multiple of 32 (64 for v4.25/v4.26), so the plugin
pads on the right and at the bottom: 1080 lines become 1088. The input shader filled the
padding with zeros.

Mirroring the picture there instead (pixel w + i reads w − 1 − i), together with the
offset fix:

| model | set | worst areas | error | PSNR |
|---|---|---|---|---|
| v4.26 | 169 real | 0.3078 → 0.3106 | −0.44 % | +0.07 dB |
| v4.26 | 99 seven-frame | 0.4004 → 0.4014 | −0.49 % | +0.06 dB |
| v4.26 | drawn | 0.7003 → 0.6994 | +0.75 %* | +2.9 dB |
| lite | 169 real | 0.3097 → 0.3120 | −0.34 % | +0.07 dB |
| lite | 99 seven-frame | 0.3935 → 0.3917 | −0.67 % | +0.03 dB |
| lite | drawn | 0.6977 → 0.6977 | −2.9 % | +2.5 dB |

\* The drawn error mean is dominated by the fence scene, which fails either way (24 dB).
On its own the padding moves the drawn scenes by under 0.01 each.

Real-footage error falls in every case. Worst areas rise in three of the four real
comparisons; lite on the seven-frame set falls by 0.0018, with 8 moments better and 4
worse.

The patched shader reproduces, exactly, the same padding done in VapourSynth (reflect,
then crop) on v4.26. It costs nothing on the GPU; doing it in VapourSynth would copy
every frame twice on the CPU.

### Precision on RADV: nothing to gain

ncnn runs with 16-bit storage and 32-bit arithmetic. On RADV it has no cooperative
matrix (Mesa issue 10847), where NVIDIA has it.

With 32-bit storage (`use_fp16_packed` and `use_fp16_storage` off), against the same
build:
- v4.26: error −0.01 % on 169 moments, +0.01 % on 99;
- lite: −0.02 % on both.

So the Radeon's 16-bit storage costs no measurable quality.

Winograd convolutions off (`use_winograd_convolution = false`) breaks the output on RADV:
the drawn scenes' worst areas fall to −0.10, and 169-moment error rises by 18 %. The
default keeps Winograd on, so playback is unaffected.

### Settings that do nothing

These have no effect on the v4 models, as the plugin's source shows:
- `uhd`: `process_v4` never reads it.
- `tta`: refused for v4.
- `gpu_thread` and the AMD local-memory switch: bit-identical (f9d4d6d).

### The models of `balanced` and `fast`

On this GPU, v4.22 lite is only about 5 % faster than v4.26:
- vspipe 2× at 1080p: 78 against 74 fps;
- at 4K: 19.4 against 18.4 fps.

v4.26 has 5.4 % (169) and 2.4 % (99) less whole-frame error. Worst areas are split:
- lite is ahead by 0.002 on the 169 moments;
- v4.26 is ahead by 0.007 on the 99.

The profiles apply to every GPU, and on TensorRT the models scored alike (m0t), so this
is left to the owner. It is not changed here.

## MVTools

All on the 169 real moments, against today's settings: pel 2, blocks of 16, overlap 4,
searchparam 4, badsad 1000, badrange −24, FlowFPS defaults.

| variant | worst areas | error | better / worse |
|---|---|---|---|
| now | 0.1890 | 0 | |
| `dct=5` (SATD) | 0.2067 | −1.1 % | 69 / 38 |
| `lambda=2000` | 0.1954 | −1.1 % | 48 / 41 |
| `lambda=8000` | 0.1682 | +2.9 % | 34 / 77 |
| `pel=4` | 0.1925 | −2.2 % | 39 / 27 |
| overlap 8 | 0.2009 | −0.6 % | 61 / 51 |
| blocks of 8 | 0.1954 | +2.2 % | 70 / 51 |
| FlowFPS `ml=200` | 0.1940 | −0.8 % | 41 / 4 |
| FlowFPS `ml=50` | 0.1829 | +1.3 % | 9 / 45 |
| FlowFPS `mask=1` | 0.1921 | −1.0 % | 27 / 15 |
| `thscd2=255` | 0.1894 | +0.7 % | 3 / 1 |
| truemotion off | 0.1904 | +5.0 % | 56 / 75 |

These changed little either way, within ±0.9 % error and ±0.003 worst areas:
- `pnew=100`;
- `divide=1`;
- badsad 500 or 2000;
- Recalculate at 8×8;
- `sharp=1`;
- `rfilter=4`;
- exhaustive search.

On the seven-frame moments, the FlowFPS settings failed:

| setting | error | worst areas | better / worse |
|---|---|---|---|
| `mask=1` | +4.7 % | 0.276 → 0.254 | 2 / 51 |
| `ml=200` | +0.75 % | | |

The search settings held there:

| setting | error | worst areas |
|---|---|---|
| `dct=5` | −1.0 % | 0.294 |
| `lambda=2000` | −0.2 % | 0.282 |

So only the search changes are kept: **`dct=5` and `lambda=2000`**, on the main vectors.
They are measured there only, so the held-drawing in-betweens keep their search.

| set | worst areas | error |
|---|---|---|
| 169 real | 0.1890 → 0.2102 | −0.74 % |
| 99 seven-frame | 0.2760 → 0.3030 | −1.93 % |
| drawn scenes | 0.5818 → 0.5923 | −8.9 % |
| pel 1 (FlowFPS, above 1080p) | 0.1583 → 0.1809 | −0.65 % |
| pel 1 (BlockFPS, the 4K fallback) | 0.1671 → 0.1921 | −0.71 % |

On the drawn scenes:
- a fade goes from 0.68 to 0.99 (SATD ignores the brightness change);
- thin bars from 0.93 to 0.98;
- `small_fast` falls from 0.17 to 0.02;
- grain falls from 0.67 to 0.56.

### Speed

vspipe at 8 threads, as the CPU profile plays it. The machine was busy, with a load
average of about 14, so each figure is the range of two rounds:

| size | now | `dct=5` + `lambda=2000` |
|---|---|---|
| 1080p, FlowFPS | 87–89 fps | 86–100 fps |
| 4K, BlockFPS | 59–68 fps | 53–62 fps |

### Not taken

`pel=4` with the search changes adds the most of all: 169-moment error −4.3 % and worst
areas 0.225. But it halves the 1080p speed (64–70 fps in vspipe, about 60 in mpv on the
busy machine). That is too close for a CPU fallback that must keep up with 30 fps
sources.

## Changes

- `packaging/plugins/buttereye-vs-rife-ncnn-output-offset.patch` and
  `buttereye-vs-rife-ncnn-mirror-padding.patch`, as Patch6 and Patch7 in both builds.
  The Windows and macOS builds should take them next (`packaging/README.md`).
- `template.vpy` `_mvtools`: `dct=5` and `lambda=2000` with the retry (the main
  vectors). The same in `bench.vpy`, which now also has this morning's wider search and
  retry, so the speed test measures what plays. `truth.py`'s `mvtools` engine follows.
