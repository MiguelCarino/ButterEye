<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# mvgpu — GPU block motion-vector interpolation for VapourSynth (Vulkan)

ButterEye's own frame-interpolation engine for what RIFE can't do in real time (4K at
60/120 fps). Spike M0(r) prototyped it in CUDA (`docs/spikes/m0r.md`); this is the
cross-vendor Vulkan plugin.

```python
core.std.LoadPlugin("libmvgpu.so")
smooth = core.mvgpu.Interpolate(clip, fps_num=120, fps_den=1[, device=0])
```

- In: constant YUV 4:2:0, 8–16-bit integer, constant frame rate. Out: the same format at
  `fps_num/fps_den`, the same duration.
- Per source pair: the frames are uploaded once and get a luma pyramid; a symmetric block
  search centred on the in-between frame (8×8 blocks, ±8 at 1/8 size, ±2 refinement of the
  block's and its neighbours' doubled vectors at the levels between and ±2 of motion at full
  size, 3×3 vector median), then a ±1 4×4-block refinement at full size.
- At full size the search works in whole pixels of *motion* (A → C) rather than of the
  half-vector, so 1, 3 or 5 px a frame (slow pans, credit rolls) is matched instead of being
  rounded to an even step; a last pass refines it to ½ px (`subpel.comp`), and the render
  samples Catmull-Rom so in-between frames stay as sharp as the source frames.
- The full-size medians are checked against the picture: the median vector (one of the 9)
  replaces a block's own only where it matches about as well, so the one column of blocks
  that sees a flat object's edge or a thin line keeps its vector instead of being outvoted
  by the flat background around it.
- A match is worth what matched: two flat patches agree under any vector, so a match is
  credited with the detail in the two patches (the smaller standard deviation). Without it a
  thin object passing over a plain background lost to "nothing here" and vanished. Every
  finer level also refines around no motion, beside the parent block's vector and its four
  neighbours': a coarse level that cannot see rows of text used to hand down a vector the
  finer levels could not bring back, and credits were erased in patches
  (`docs/spikes/m0t.md`).
- What those vectors leave unexplained in a source frame (a small object over a detailed
  background, which the symmetric search cannot see: the background matches itself where
  the object passes) is searched for from that frame over ±64 px (`uni.comp`) and carried
  to its in-between position (`proj.comp`), when the other frame's search agrees. The place
  it left, or has not reached, takes the frame that shows the background there.
  `MVGPU_UNI=0` turns this off.
- Per in-between frame: **per-pixel vector selection** — among the 3×3 neighbouring
  blocks' vectors, the one under which the two warped frames agree best (bilinear blending
  of block vectors mixed a moving object's vector with the background's and ghosted both);
  then the render. Where even the best vector leaves the frames disagreeing (occlusion), it
  takes the frame that has the content instead of averaging two different things: A where
  the vectors converge (something is being covered), C where they spread (uncovered), else
  the nearer frame.
- **Three frames** (off; `MVGPU_TRI=1` turns it on): the frame before the pair and the
  frame after it are kept too, with the vectors of their pairs. Where those vectors differ at a place (an object's edge
  passed, or is about to) and neither explains both frames, the content is in one frame
  only: what C and the frame after agree on was just uncovered and is taken from C, what
  A and the frame before agree on is about to be covered and is taken from A. A vector of
  a neighbouring pair that explains a pixel better than the pair's own is taken as well.
  Not across a scene cut. Off because on real fast motion it draws hard-edged flecks
  where there was a soft smear, and the error against the real frame rises by a tenth
  (`docs/spikes/m0t.md`).
- Source positions are the source frames, untouched. A frame with `_SceneChangeNext` set
  (ButterEye's scripts mark them) is repeated instead of interpolated.
- `MVGPU_PROFILE=1` prints the mean CPU/GPU time per upload and per render.
- Where the GPU has subgroup arithmetic (Vulkan 1.1; every current desktop driver), the
  block searches take their minimum with it (`search_sg`, built from `search.comp` with
  `-DSUBGROUP`); `MVGPU_SUBGROUP=0` keeps the shared-memory tree. The same vectors either
  way: the lowest score wins and, among equal scores, the first candidate.
- For comparisons: `MVGPU_SELECT=0` (bilinear block vectors), `MVGPU_FINE=0` (no 4×4
  level), `MVGPU_SUBPEL=0` (no ½ px refinement; `2` adds a ¼ px step), `MVGPU_RADII=c,f,full,4`
  (the search windows, default `8,2,2,1`), `MVGPU_UNI_R=r` (the source-frame search, default `64`), `MVGPU_MEDIAN=0` (plain component median at
  full size too), `MVGPU_OCC=lo,hi` (the mismatch ramp, default `0.12,0.36`; `9,10` turns it
  off), `MVGPU_ACT=x` (the credit for detail, default `0.5`; `0` turns it off),
  `MVGPU_FAIL=lo,hi` (the area mismatch where a frame fades to the plain blend, default
  `0.05,0.15`), `MVGPU_TEMPORAL=0` (the pair before's vectors as a candidate: off by default, since they made the output depend on the order frames were requested in), `MVGPU_STRIP=1` (the strips beside a fast object taken from the frame that shows them, two frames only: better on the drawn scenes, worse on real footage; with `MVGPU_STRIP_NB=0.02` checked against the frames before and after: level on real footage, 8–19 % slower, `docs/spikes/m1a.md`), `MVGPU_EDGE=1` (a found object's
  vector offered to the pixels around its blocks: off, it completes a wrongly matched bar),
  `MVGPU_SHOW=1|2|3` (draws the side taken, the mismatch or the vector's length instead of
  the picture). `tools/perf/truth.py --mvgpu build/libmvgpu.so` scores a build against
  drawn in-between frames.

## Build

Needs `vulkan-headers`, `vulkan-loader-devel`, `vapoursynth-devel`, `meson` (1.1 or newer:
the options live in `meson.options`), `gcc-c++` and a GLSL → SPIR-V compiler (`glslang` from
Fedora, or any `glslang`/`glslangValidator`):

```sh
meson setup build [-Dglslang=/path/to/glslang] [-Dplugindir=...]
ninja -C build            # build/libmvgpu.so
```

On arm64 macOS the same two lines build `build/libmvgpu.dylib` natively, with no source
changes and no cross toolchain: `brew install meson ninja pkgconf glslang vulkan-loader
molten-vk vapoursynth` is the whole dependency list (`PATH=/opt/homebrew/bin:$PATH` so meson
finds Homebrew's `pkg-config` and `glslang`). Nothing here compiles a `.metal` file, so a full
Xcode install is not needed — MoltenVK translates the SPIR-V at run time.

The version (`meson.build`, now 0.0.1) is also what the plugin reports to VapourSynth:
0.0.1 as (0, 1), x.y.z as (x, 100·y + z). `plugindir` (default
`lib64/buttereye/vapoursynth`) is where `meson install` puts `libmvgpu.so`.

Errors are clean VapourSynth errors, never a hang: the GPU must allow 256-invocation compute
groups and a storage buffer of 16 bytes a pixel ("GPU limit: …" otherwise); a failed render
gives its readback buffer back, and after a lost device every later frame fails at once.

The GPU work lives in `src/engine/` and the plugin (`src/mvgpu.cpp`) is the VapourSynth glue
on top: its own instance and device, the uploads, one command buffer submitted and waited
for, the readback ring. The engine records into command buffers it is handed
(`record_load`, `record_vectors`, `record_select`, `record_render`) and calls Vulkan only
through a function table (`src/engine/vkfns.h`): the plugin fills it from the loader, the
present layer (`layer/`, `-Dlayer=enabled`, Linux only) from the next layer in the chain.
For the layer, which has no CPU copy of a frame, the engine can also reduce each frame's
mean luma on the GPU (`mean.comp`) and the matching shaders then read the brightness
difference from a buffer (specialization constant `GDC_FROM_BUFFER`); the plugin keeps the
CPU mean and push constants, and gives the same bytes as before the split. With
`-Dlayer=enabled` the build also makes `engine-check`, which runs the engine both ways on
drawn frames and checks that they agree.

The present layer can make motion-compensated in-between frames with this engine
(`BUTTEREYE_FRAMES_MODE=mc`, a test mode for now; `layer/mc.h`): inside mpv's present it
takes mpv's image, turns it into luma at about the source's size over the video rectangle
(`layer/ingest.comp`; BT.709 weights on an SDR swapchain, BT.2020 on an HDR10 one, with PQ
brought back to an SDR scale first), runs `record_pyramid`, `record_vectors` and
`record_select` as the plugin does, tests for a cut on the GPU (`layer/cut.comp`) and draws
the in-between frames on mpv's RGB images at display size (`layer/render_rgb.comp`, the
decisions of `render.comp`). `frames-test` (`tools/frames_test.cpp`) runs the same code on
image files without a window, and `tools/frames_truth.py` plugs it into
`tools/perf/truth.py` as `--reference`.

## Package and use in ButterEye

The COPR package is **`buttereye-vs-mvgpu`** (`packaging/plugins/buttereye-vs-mvgpu.spec`,
SCOPE §9 package 8), built by `packaging/build.sh` from this directory with
`-Dplugindir=%{_lib}/buttereye/vapoursynth`, so it lands in ButterEye's private plugin
directory and is never autoloaded:

```sh
sudo dnf install buttereye-vs-mvgpu
```

`buttereye` recommends it. When `libmvgpu.so` is there, ButterEye uses it as the live engine
`BackendId.MVGPU` ("GPU motion vectors"): Automatic takes it after RIFE where RIFE can't keep
up at full size or can't reach the display rate (SCOPE §5.3, GUI.md §11.9), the speed test
measures it, and the simple window offers "Fastest — GPU (motion vectors)".

## macOS: Vulkan through MoltenVK

macOS has no native Vulkan. MoltenVK implements it on Metal and registers itself as a
**portability driver** (its ICD JSON says `"is_portability_driver": true`), and the Vulkan
loader hides such a driver from an application that has not asked to see it: `vkCreateInstance`
returns `VK_ERROR_INCOMPATIBLE_DRIVER` (-9) and nothing else happens. So `Gpu::init` enables
`VK_KHR_portability_enumeration` and sets `VK_INSTANCE_CREATE_ENUMERATE_PORTABILITY_BIT_KHR`.

It asks only after the plain call has been refused. `Gpu::init` creates the instance exactly
as it always did — no extensions, flags 0 — and only when that returns
`VK_ERROR_INCOMPATIBLE_DRIVER`, **and** the loader advertises the extension, does it set the
two fields and try once more. So on every machine with a native driver the first call succeeds
and the `VkInstanceCreateInfo` is byte for byte the one Linux and Windows have always passed;
where no driver at all answers, the retry fails the same way and the error text is unchanged
(measured, with a deliberately broken ICD as the only driver).

The trigger is the refusal rather than the platform or the extension's presence, for two
separate reasons. Not `#ifdef __APPLE__`, because being a portability driver is a property of
the ICDs installed on the machine rather than of the operating system — translation layers
exist on Linux and Windows too — and a platform macro would be a lie about what was detected.
Not the extension list on its own, because the loader turns out to advertise
`VK_KHR_portability_enumeration` **unconditionally** (measured on loader 1.4.363: it is listed
with no portability driver installed, and even when the only ICD is a broken one, because the
loader rather than a driver implements it). Asking on that basis would therefore set the flag
on Linux too, where a portability driver installed beside the real one would start appearing in
the device list and shift the indices `device=` selects. The list is still checked before the
retry, because enabling an extension the loader does not advertise fails with
`VK_ERROR_EXTENSION_NOT_PRESENT` — which matters for loaders older than 1.3.212, where the
extension did not exist.

Device choice is unchanged, and on an Apple Silicon Mac it is the second test that fires:
MoltenVK reports the GPU as `INTEGRATED`, never `DISCRETE`, so "the first discrete GPU, else
the first non-CPU device" picks it on the second clause (measured with an instrumented build:
one device, `Apple M2`, `deviceType` 1, chosen by the non-CPU clause — the null guard after the
loop never runs). A discrete card still wins where there is one.

## Measured (Radeon RX 9070 XT, RADV / Mesa 26.2.8, 2026-12-09)

`vspipe` to /dev/null, 24 → 48 fps, best of three; "real" is an animated music video scaled
to the size (decode and scaling on the CPU included). Before → after the RDNA4 tuning:

| out fps | 1080p | 1440p | 4K |
|---|---|---|---|
| panning texture | 419 → 702 | 268 → 413 | 118 → 188 |
| real clip | 286 → 420 | 186 → 255 | 87 → 156 |

GPU time per source pair at 4K (timestamps per pass, real clip): 21.0 → 10.0 ms. Where it
went, and what changed:

- The block searches ran one invocation per candidate in groups of 256 or 512; on still or
  panning pictures most predictors are the same vector, so most invocations idled, and the
  12 bytes a candidate of shared memory the minimum needed limited how many groups ran at
  once. Now one wave of 64 a block takes the *distinct* candidates in turn, and the minimum
  is taken with subgroup operations (full-size 8×8 and 4×4 searches 3.4 + 4.3 → 1.1 + 1.6 ms).
- `uni.comp` ran 512 invocations a block although most blocks are explained after one 8×8
  SAD; now one wave, and each invocation scores four neighbouring positions together (they
  share 6 of 8 columns), 14 reads a row instead of 32: 5.0 → 2.1 ms.
- The checked median looped to a push-constant block size, so nothing was unrolled and each
  read waited for the one before; the block size is now a specialization constant: 4.0 →
  0.75 ms. The block searches get the same.
- `select.comp` scores each distinct vector of the 9 blocks once.

Staging windows in shared memory was tried for the searches and `uni` and was slower on this
card than its cache; it is not used. Every step was checked to give byte-identical frames
against a reference build with the two rules that changed: equal scores now go to the first
candidate (the reduction tree's shape decided before), and the search's score is computed
`precise` (no fused multiply-add the driver may or may not form, which unrolling changed).
`tools/perf/truth.py` on the drawn scenes and the 169 real moments: the same means (worst
areas 0.207, flicker 45.31); single moments move within noise.

## Measured (Apple M2, MoltenVK 1.4.2, 2026-10-12)

VapourSynth R81 from Homebrew, Apple clang 21, Vulkan loader 1.4.363. `libmvgpu.dylib` is an
arm64 Mach-O bundle that exports `_VapourSynthPluginInit2` and links only
`libvulkan.1.dylib`, `libc++.1.dylib` and `libSystem.B.dylib`.

The correctness check is the Linux one (a textured 96×96 square moving 16 px a frame, 640×368,
24 → 48): the in-between frame is **bit-exact** with the square drawn at the half-way position
— mean absolute error 0.0 and maximum 0.0 over the square's rows, against 8.43 for a blend of
the two source frames and 9.72 against either source frame alone. Source positions come
through untouched and a `_SceneChangeNext` frame is repeated, as on Linux.

| synthetic, `vspipe` to /dev/null | out fps |
|---|---|
| 720p 8-bit, 24 → 120 | 287 |
| 1080p 8-bit, 24 → 60 | 112 |
| 1080p 8-bit, 24 → 120 | 137 |
| 4K 8-bit, 24 → 60 | 30 |
| 4K 8-bit, 24 → 120 | 36 |
| 4K 10-bit, 24 → 120 | 34 |

Warm figures (the first run after a cold GPU is about half as fast). A higher output rate is
faster per frame because one block search is amortised over more in-between frames. The shape
matches the RTX 4090 table below, about 14× slower: at 4K this M2 is far short of live
playback, and 1080p → 120 (137 fps) is the largest live case with headroom.
`MVGPU_PROFILE=1` at 4K: 0.87 ms CPU + 3.35 ms GPU per load, 35.14 ms GPU + 0.75 ms CPU per
render — GPU-bound, not readback-bound.

The limits are not tight: `maxComputeWorkGroupInvocations` 1024 against the 512 the coarse
search needs, `maxStorageBufferRange` 4294967295 against the 16 bytes a pixel the vector field
wants (127 MiB at 4K). All seven shaders translate from SPIR-V to MSL and compile with no
MoltenVK warning: with `MVK_CONFIG_DEBUG=1 MVK_CONFIG_LOG_LEVEL=4` a full render logs 8
SPIR-V → MSL conversions and 10 Metal shader compilations and not one `[mvk-warn]` or
`[mvk-error]` line.

## Measured (RTX 4090, 2026-10-10)

| 4K, vspipe | out fps |
|---|---|
| synthetic 10-bit, 24 → 120 | 253 |
| synthetic 8-bit, 24 → 120 | 502 |
| real VP9 video (decode included), 24 → 60 | 268 |
| real VP9 video (decode included), 24 → 120 | 378 |

Quality (`tools/perf/mvgpu_quality.py`, M0(q) triples): as good as RIFE on pans and anime.
On a fast swinging sleeve, the first version drew a translucent double (ghost); selection,
the occlusion fallback and 4×4 vectors make it one solid shape with slightly broken edges
(PSNR about 0.2 dB lower there: averaging scores better than a sharp shape in a slightly
wrong place, but ghosts are what the eye notices). 4K 10-bit 24 → 120: 370 fps synthetic.

The odd-motion search, ½ px refinement and checked median (2026-10-15) came after these
tables. `MVGPU_PROFILE=1`, 1080p 2x, GPU ms per render before → after: a still frame
0.79 → 0.82, a uniform pan 0.78 → 0.87, two real clips scaled to 1080p 0.84 → 1.07 and
0.83 → 0.99, random noise 0.85 → 1.15. Real content costs about 20–35 % more, not the
10 % a uniform pan shows: neighbouring blocks with different vectors each get their own
search window. At 1080p on this card the CPU is the limit, so the frame rate barely moves;
on smaller GPUs, at 4K or at high multipliers it will.

Test: `tests/integration/test_mvgpu_real.py` (a textured square moving 16 px per frame, the
reported version, clean construction errors), `tests/integration/test_mvgpu_live_real.py`
(live play in mpv and the speed-test candidate) and `tests/test_mvgpu_live.py` (the live
decisions, without a GPU).
