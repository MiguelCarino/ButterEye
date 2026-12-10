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

## Follow-up: the drawn scenes (2026-12-10)

**Question.** Can mvgpu's settings lift the drawn scenes without costing real footage?
The weakest scenes are:
- `repeat`: −0.767. The fence comes out doubled.
- `large`: 0.292. The strips the box covers and uncovers get a ghost of the box.
- `small_fast`: 0.433. The same covered and uncovered strips at the object's edges.
- `occlusion_both`: 0.754.

**Answer.** No. Every setting that lifts a drawn scene raises the whole-frame error on
the 169 real moments, so the defaults stay as they are.

### Settings tried

Every setting the engine reads from the environment was tried on the drawn scenes
first. The ones that helped were then scored on the real set:

| setting | real worst | real error | drawn mean | scene it helps |
|---|---|---|---|---|
| current | 0.1854 | 0 | 0.6606 | |
| `MVGPU_UNI_T=0.04,0.03,0.4` | 0.1866 | +0.64 % | 0.6677 | small_fast 0.433 → 0.519 |
| `MVGPU_UNI_T=0.04,0.025,0.4` | 0.1859 | +0.36 % | 0.6657 | small_fast → 0.494 |
| `MVGPU_FAIL=0.08,0.25` | 0.1860 | +1.35 % | 0.6659 | small_fast → 0.497 |
| `MVGPU_FAIL=0.06,0.18` | 0.1860 | +0.57 % | 0.6636 | small_fast → 0.469 |
| `MVGPU_UNI_R=96` | 0.1847 | +0.28 % | 0.6650 | large 0.292 → 0.345 |
| the three together | 0.1833 | +2.34 % | 0.6759 | |
| `MVGPU_TRI=1 MVGPU_EDGE=1` | 0.1810 | +1.29 % | 0.6831 | small_fast → 0.664 |

The drawn gain and the real cost grow together.

These had no gain on the drawn scenes (drawn mean 0.6606 or lower), so they were not
scored on the real set:
- other occlusion ramps (`MVGPU_OCC`);
- `MVGPU_SELM`, `MVGPU_ACT`, `MVGPU_UNI_LAND`;
- turning off the pair-before candidate (`MVGPU_TEMPORAL=-1`);
- a quarter-pixel step;
- coarse windows.

### Why `repeat` fails

The fence moves 6 px between source frames with a period of 16 px:
- A match at −10 px fits the fence as well as the true +6.
- Both miss the background, which moves −2, by the same 8 px.

So the block search cannot tell them apart. Patches of blocks take the −10 match, and
the in-between frame shows the fence twice. A stronger preference for short vectors
was tried: the search's length cost at 2, 4, 8, 15 and 30 times its 0.002. It hardly
moved `repeat` (−0.767 → −0.761) and cost `thin` (0.990 → 0.783 at 30×) and PSNR, so it
was not kept.

### What would help

Both failures need engine work, not settings:
- For `large` and `small_fast`: take the covered and uncovered strips from the one
  frame that shows them. The current three-frame rule does that but draws hard flecks
  on real footage.
- For `repeat`: break the tie with the neighbouring pairs' motion.

### Memory

`truth.py --set` holds every moment of a set in memory (about 11.5 GB for the 169). With
the machine busy it was stopped by the memory guard. Scoring the set in three folders of
linked moments, then merging, gave identical numbers.

## The strip rule (`MVGPU_STRIP=1`, off), 2026-12-10

**Question.** With two frames only, can a pixel beside a fast object tell a strip just
uncovered (shown only by C) from one about to be covered (shown only by A)?

**Answer.** On the drawn scenes, yes. On real footage, not reliably enough: the rule is
kept, off, as a switch for comparisons.

### How it works (`strip_decide` in `select.comp`)

1. **The object's vector f was chosen at the pixel.** The background's vector b is
   taken from blocks two or three motions behind or ahead, where b explains its own
   place.
2. **Uncovered test.** Behind the object, A's sample under b must be the object that
   moved on: it matches C a whole motion further. If so, the pixel takes C with b.
3. **Covered test.** Ahead of the object, C's sample must be the object that arrived:
   it matches A a whole motion back. If so, the pixel takes A with b.
4. **The background's vector b was chosen.** A faster vector found within its motion's
   reach, in eight directions, is the object's, and the same tests apply.

Guards:
- Both motions must fail at the pixel itself. Beside a thin object, the patch reaches
  into the object while the pixel shows plain backdrop.
- The object must be the faster motion.
- The winning test must beat the other by 4×.
- The side is all or nothing.
- `strip_agree` of the 4 pixels 4 px away must decide the same.

Settings: `MVGPU_STRIP_T="gate,ratio,min,agree"`, default `0.04,0.2,2,3`.

### Drawn scenes (agree 0)

| scene | off | on |
|---|---|---|
| large | 0.292 | 0.323 |
| small_fast | 0.433 | 0.507 |
| mean of 12 | 0.6606 | 0.6693 |
| PSNR | 49.90 | 50.04 |

No drawn scene got worse. With 3 of 4 neighbours required: mean 0.6662.

### Real moments (169, agree 0)

| gate, ratio | worst | error | better | worse |
|---|---|---|---|---|
| off | 0.1854 | 0 | | |
| 0.02, 0.5 | 0.1705 | +3.9 % | 7 | 57 |
| 0.04, 0.2 | 0.1802 | +1.8 % | 3 | 24 |
| 0.06, 0.2 | 0.1825 | +1.7 % | 6 | 17 |

### Why it fails on real footage

The moments it hurts most are fast, motion-blurred hands and bows (a violinist), and
slow edges under a still title. There the vectors are already broken, and the tests
hold by chance at scattered pixels.

The checks that did not cure this:
- **Neighbour agreement** halves the harm on the worst moment, but it still hurts more
  pixels than it helps (5,230 against 1,083). Neighbouring pixels' patches overlap,
  so they agree whether right or wrong.
- **A minimum relative motion** removes nothing that matters: the bad cases are fast.

Two frames do not carry enough to tell a strip from a chance match. The next step is
evidence from the pairs before and after, as the three-frame rule uses. That rule
failed for a different reason: it drew hard-edged flecks.

### With the rule off

The output is the same as without it:
- the drawn scores are identical;
- the real-clip output is byte-identical;
- 4K speed is the same.

The drawn pan clip's checksum differs from run to run with or without this change.
mvgpu is not repeatable on it, which is the known flaky hold-fill test.

## The strip rule checked against the neighbouring pairs (`MVGPU_STRIP_NB`), 2026-12-10

**Question.** Can the frames before and after the pair confirm the strip rule's
decisions, so that it stops drawing flecks on real footage?

**Answer.** Yes. Confirmed this way, the rule costs real footage nothing and keeps its
drawn gains. It also costs 8–19 % of mvgpu's speed, so it stays off.

### How the check works (`strip_confirm` in `select.comp`)

The check moves the strip's own background with the background's motion b, not with
the neighbouring pair's vectors. Any well-tracked pixel matches its own pair's vectors,
so that would prove nothing:
- **A strip just uncovered** must go on into the frame after C under b.
- **A strip about to be covered** must have come from the frame before A under b.

Over the 5×5 patch, the match must be within `MVGPU_STRIP_NB` a pixel, and under half
the object's own error. Where that frame is missing (a cut, the clip's ends), the
rule takes no side.

### Measuring it fairly

With the check on, the plugin requests the frames around the pair, as the three-frame
rule does. It then searches the pair before the scored one first. That pair's vectors
become a search candidate for the scored pair, which happens anyway in sequential
playback.

`truth.py` scores each moment on its own, so a plain "off" run lacks that candidate.
The baseline below is therefore the same frames with a check that never passes
(`MVGPU_STRIP_NB=1e-9`). Compared with plain "off", the rule seemed to raise the
seven-frame error by 1.6 %, but that difference came from the extra candidate.

### Results

`MVGPU_STRIP=1 MVGPU_STRIP_T=0.04,0.2,2,0`:

| set | check | worst | error | better | worse |
|---|---|---|---|---|---|
| 99 seven-frame | never passes | 0.2531 | 0 | | |
| 99 seven-frame | none (two frames) | 0.2488 | +2.7 %* | 3 | 19 |
| 99 seven-frame | `MVGPU_STRIP_NB=0.02` | 0.2532 | +0.01 % | 2 | 2 |
| 169 real | never passes | 0.1854 | 0 | | |
| 169 real | `MVGPU_STRIP_NB=0.02` | 0.1853 | +0.03 % | 0 | 0 |

\* The two-frame row is against plain off; the rule needs no extra frames without the
check.

Drawn scenes with `MVGPU_STRIP_NB=0.02`:
- `large`: 0.292 → 0.319.
- `small_fast`: 0.433 → 0.507.
- The 12 scenes' mean: 0.6606 → 0.6690, none worse.

The looser `0.02,0.5` with the check reaches 0.6752 on the drawn scenes, but +0.5 % on
the seven-frame set.

### Speed

vspipe, 2×, real clip, best of three:

| size | off | frames only | with the check |
|---|---|---|---|
| 1920×1080 | 437 fps | 417 fps | 401 fps |
| 3840×2160 | 144 fps | 138 fps | 116 fps |

The rule also makes the plugin read one source frame further ahead.

### Why it stays off

The gain is on drawn scenes, in fast motion over plain backgrounds. On real footage,
playback is no better and no worse, and it costs a fifth of the 4K speed. Turn it on
with `MVGPU_STRIP=1 MVGPU_STRIP_NB=0.02` to compare.

## Run-to-run variation: the pair before's vectors (2026-12-10)

**Question.** Why does mvgpu give different output for the same input from one run to
the next? `test_hold_fill_changes_nothing_without_held_drawings[mvgpu]` compares two
runs bit for bit and was flaky. Measured: 2 failures in 15 runs.

**Answer.** It was not a GPU race; it was the order of work.

### The cause

The block search tried the vectors of the pair before as a candidate (`MVGPU_TEMPORAL=0`,
the default since m0t). But those vectors are there only when the pair before happens to
be the last one searched:
- vspipe and mpv request several frames at once;
- which pair is searched first changes from run to run;
- so each pair got the candidate or not by chance.

### How it was found

48 frames at 1080p, 2×, through vspipe:

| | pan | real clip |
|---|---|---|
| parallel requests (default) | 6 runs, 6 different outputs | 4 of 8 runs differ |
| one request at a time (`vspipe -r 1`) | 6 runs, one output | |
| subgroup search off | 6 runs, 6 different outputs | |
| `MVGPU_TEMPORAL=-1` | 6 runs, one output | 6 runs, one output |

### Why not keep it, made deterministic

Each pair's vectors would then depend on the pair before, which depends on the pair
before that. Only a second search of every pair, without the candidate, would break that
chain, at about twice the search cost.

It is not worth that. m0t had already found no gain from it on real footage, though the
engine's default had stayed on. Without it:

| set | worst | error | flicker |
|---|---|---|---|
| 169 real | 0.1854 → 0.1833 | −0.3 % | 46.85 → 46.75 |
| 99 seven-frame | 0.2531 → 0.2524 | −1.6 % | – |
| drawn scenes | 0.6606 → 0.6583 (mostly the fence and grain scenes) | | |

So the candidate is now off by default (`tpen = -1`); `MVGPU_TEMPORAL=0` turns it on for
comparisons.

### Checks

- **Repeat runs.** 20 runs gave one output each on the pan and the real clip. 8 runs
  with the strip rule and its check on also gave one output. Parallel requests now give
  exactly what one request at a time gives.
- **The flaky test.** 40 of 40 runs passed, with the installed plugin and
  `MVGPU_TEMPORAL=-1`, which is what the new default does. Without it, 2 of 15 failed,
  on the bit-for-bit comparison.
- **Speed.** vspipe, real clip, best of three: 1080p 447 → 453 fps, 4K 162 → 161 fps,
  within noise.
- **engine-check** passes at 320×184 and 3840×2160.
