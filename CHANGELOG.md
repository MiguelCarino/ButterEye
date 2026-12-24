<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# Changelog

All notable changes to ButterEye are listed here, newest first. Versions follow
[semantic versioning](https://semver.org); while the version starts with `0.`, any
release may change behaviour or settings.

## Unreleased

### Added

- **Create bug report works**, in System and as `buttereye doctor --report [FILE]`. It
  saves one `.tar.gz` with the check results, settings, speed tests and the ends of the
  logs, and sends nothing. File names, folders, your user name and your computer's name
  are taken out unless you choose to include them. TensorRT engines and `mpv.conf` are
  never in it.

### Changed

- **Copy log and Copy all as text leave out file names and folders.** They used to
  include the full path of the video. One video keeps one placeholder (`<file-1>.mkv`),
  so a log can still be followed.

## 0.0.8 — 2026-11-14

RIFE on TensorRT draws fine detail sharper, 2D animation is recognised by itself
(with a Video type choice to override it), a video larger than your screen is
smoothed at the screen's size, and film plays at a fast screen's full rate with
RIFE's picture. Smoothing works again on Fedora 45, text and thin lines no
longer vanish with GPU motion vectors, and a burst of dropped frames at the
start of a video no longer makes ButterEye shrink the picture or change engine.
New and experimental: the last frames made on the graphics card as each picture
goes to the screen, and a public picture-quality benchmark.

### Changed

- **The Mac app needs macOS 27.2 or newer** (it said 27 before). It is built on
  macOS 27.2, and macOS will not open an app, or load a plugin, built for a newer
  version than the one it runs.

### Fixed

- **"The screen showed frames late" and "Dropping frames" no longer take
  turns.** Which of the two a burst of dropped frames is put down to depends on
  how many of them no missed refresh explains, against 1 % of the frames: at
  48 fps that is under 5 frames in 10 s, and the two counts differ by a few
  frames from one reading to the next, so the verdict could flip every second
  (four reports in 3 s). Once given, it now changes only on a clear difference
  (under half the limit to the screen, over twice the limit to smoothing).
- **A stall says how long ago playback seeked.** After a seek, audio jumps to
  the new place at once; if the picture does not follow, the gap between them
  is the seek's distance, so a report of audio 84 s ahead looked like a minute
  gone unnoticed. The report now adds how long audio has been ahead and when
  the last seek or filter start was.
- **RIFE on TensorRT draws fine detail where it belongs.** The engines worked
  out where to take each pixel from in half precision, so fine detail landed
  up to a quarter of a pixel off (half a pixel at 4K) and textures went soft.
  That last step now runs in full precision: +1.2 dB on 164 real 1080p moments,
  6 % less error, about 0.1 ms more per frame, and no more frames late in play
  (docs/spikes/m0x.md). On the public benchmark TensorRT RIFE now scores like
  the Vulkan RIFE of the same model. Each RIFE engine is built again once, the
  first time a video of its size plays (25–50 s, smoothing runs on the Vulkan
  engine meanwhile).
- **RIFE with motion at half resolution could not build at 1080 or 1440
  lines.** The padding rule did not match the smaller motion picture. Fixed for
  the spike tools that still use it (playback no longer does, see below).
- **Frames the screen shows late are no longer blamed on smoothing.** On a
  144 Hz screen about one frame a second can be shown late: the screen misses
  a refresh while the graphics card is busy, and mpv then drops the next frame
  although smoothing delivered it on time. It happens to the plain player too
  when another program loads the GPU, more often the longer each burst of work
  is (late refreshes in 30 s: 6 with no load, 9 with 3.6 ms bursts, 20 with
  9 ms, 46 with 18 ms; docs/spikes/m0v.md). ButterEye read those drops as
  "smoothing can't quite keep up", offered a lighter setting that would not
  help, and could count them against the engine. It now tells the two apart
  with mpv's own count of missed refreshes: the row says "Smooth, some frames
  late" and why, no step down is offered, and only frames smoothing itself is
  behind on count against the engine. The late frames themselves are still
  there: no player setting tried absorbs them.
- **Fedora 45: nothing was smoothed.** VapourSynth R79 could not find its
  Python ("Python executable and library path couldn't be determined"), in
  mpv and in `vspipe`: the distribution names VapourSynth's script library
  `libvsscript.so.0`, and VapourSynth's own configuration has no line for that
  name. ButterEye now adds the lines when it starts (the same file and format
  `vapoursynth config` writes), and the doctor says so when it can't.
- **TensorRT after a distribution upgrade.** The packages engines are
  converted with (onnx, numpy) were found but could not be loaded by the new
  Python, so every engine build failed while the doctor said "onnx found". The
  doctor now loads them for real and gives the command that installs them again.
- **Dropped frames at the start no longer count against the engine.** mpv
  drops a burst of frames while a filter that adds frames comes up (measured
  with 8× headroom: 16 frames in the first 8 seconds, then none in 70). Drops
  are judged only after 8 seconds of smoothing, so that burst no longer leads
  to a smaller picture, another engine and the next burst.

### Improved

- **No more "motion at half resolution" step.** When RIFE on TensorRT could not
  keep up at full size, ButterEye first let it estimate motion at half
  resolution. Measured on open 1440p and 4K footage, that scored clearly worse
  than smoothing the next smaller picture and letting mpv scale it up, at about
  twice the cost (docs/spikes/m0x.md). ButterEye now goes straight to the
  smaller picture. Speed limits remembered for the old step are dropped.
- **A video larger than your screen is smoothed at the screen's size.** A 4K
  film on a 3440×1440 screen is shown at 2560×1440 whatever ButterEye does, so
  smoothing it at 4K was work nobody could see. ButterEye now starts from what
  the screen shows (here 44 % of the pixels): nothing visible is lost, and the
  engines reach further. A 4K film doubled gets RIFE's picture at the screen's
  1440 lines, where it used to get GPU motion vectors at 4K. The row says
  "smoothed at your screen's size", moving the window to another screen takes
  that screen's size, and "Always full size" keeps the video's own. Not where
  mpv does not report the screen, and not for a saving under a tenth.
- **Film at your screen's full rate, with RIFE's picture.** On a 144 Hz screen a
  24 fps video needs five new frames for each real one. RIFE could not make them
  in time, so ButterEye used GPU motion vectors, which tear fast motion apart
  (dancers, flashes). Now RIFE (TensorRT) makes every second frame and motion
  vectors make the rest from RIFE's frames, where there is little motion left
  to find. Against real frames it scores like RIFE making all of them. A 4K
  music video plays at 144 fps in real time on an RTX 4090, smoothed at 1080p.
  It needs TensorRT set up and the motion-vector plugin installed, and is used
  with "Match your display" only.
- **The right screen's rate from the start.** With screens of different rates,
  mpv reports a rate before its window is on one of them (75 Hz where the
  window opens on a 144 Hz screen). ButterEye decided on that and again two
  seconds later. It now waits until the window is on a screen.
- **"Match your display" on a fast screen:** when the engine cannot make the
  display rate at the video's size (a 4K film on a 144 Hz screen), ButterEye
  used to fall back to 60 fps, which a 144 Hz screen cannot show evenly. It
  now takes the highest even division of the display rate that it can make:
  72 fps on 144 Hz, each frame shown for exactly two refreshes. A 23.976 fps
  video takes 71.928: three frames for each film frame, with the 0.1 % played
  away by mpv, where 72 exactly would have made every frame a new one.
- **GPU motion vectors (mvgpu):** rolling credits and subtitles on a plain
  background, thin lines and small flat shapes no longer vanish or smear in
  in-between frames. A match between two patches is now worth what matched
  (two flat patches agree under any vector), and every level of the search also
  tries "no motion", which a coarser level that cannot see the detail used to
  rule out for good. On the new ground-truth test (worst areas, 1.0 = the real
  frame): credits −0.30 → 1.00, thin lines 0.24 → 0.94,
  all scenes 0.41 → 0.66. On 169 moments of real 50 and 60 fps footage (two
  filmed concerts, game footage, trailers) the build before these changes was
  not measured; with them 0.150, and 0.179 once two older safeguards were set
  to act only on large disagreements: the fade to a plain blend and the
  one-frame choice at mismatches drew small, hard, wrong patches on filmed
  pictures. MVTools scores 0.194 there and RIFE v4.26 0.312: where RIFE keeps
  up, it is still the better picture. A small object crossing a detailed background was
  missing from in-between frames, with a faint copy at each end of its path:
  what the in-between vectors leave unexplained is now searched for from each
  source frame and carried to where it is in between (drawn, not yet whole:
  −0.09 → 0.46). About 30 % slower on the GPU alone in all (1080p 1128 → 831
  fps, 4K 292 → 204).
- **GPU motion vectors can look at three frames (off by default).** Beside a
  moving object there is a strip the object has just uncovered and one it is
  about to cover; each is in one of the two frames only. With `MVGPU_TRI=1`
  the engine also reads the frame before the pair and the frame after it and
  takes each strip from the frame that has it. It helps on drawn test scenes
  (0.641 → 0.657) but not yet on real fast motion, where it draws hard-edged
  flecks and the error against the real frame rises by a tenth, so it is not
  on. Without it nothing changes in speed or picture.
- **2D animation on TensorRT is re-timed too.** Drawings held for two or three
  frames were filled in on every engine except TensorRT, so with TensorRT set
  up, animation either played "still, still, jump" or was sent to RIFE-ncnn at
  about a third of the speed. TensorRT now fills them with a second instance
  of the same engine (1080p on an RTX 4090: 179 → 170 fps, about 0.9 GB more
  video memory), and Automatic no longer puts RIFE-ncnn ahead of it for
  animation, live or in smooth copies.
- **"2×" on a screen that can't show it evenly** (23.976 → 47.952 on 60 Hz is
  1.25 refreshes a frame) now takes the nearest rate the screen paces evenly
  (60) when the speed test says the engine has room; otherwise 2× as before.
- **Start videos smooth is on by default** (Settings → Even motion;
  `preload = false` under `[general]` turns it off).
- The log says which side dropped frames point at: frames that reached the
  output late (the filter or the decoder) or refreshes the display side missed.

### Added

- **The last frames made on the graphics card (experimental, off by default;
  Settings → Even motion, `buttereye play --gpu-frames`).** For film on a fast
  screen ButterEye already lets RIFE make every second frame and GPU motion
  vectors the rest. With this on, mpv plays RIFE's frames at 48 fps and
  ButterEye's own Vulkan layer makes the remaining frames as mpv puts each one
  on the screen, from the pictures already on the card: nothing goes back
  through the CPU. In 3 × 60 s runs on a 144 Hz screen, a 1080p and a 4K film
  dropped no frames either way, while mpv needed about half the GPU time and
  18–20 % less CPU; the picture scores like GPU motion vectors in the usual
  path. Linux on Wayland with mpv on Vulkan only; sound is moved 14 ms later to
  match the picture (added to your own audio delay; a file you quit meanwhile
  resumes 14 ms late without this setting).
  If the layer does not take over, ButterEye plays as before and says so
  (docs/spikes/m0z.md).
- **A public picture-quality benchmark** (docs/benchmark.md,
  `tools/perf/public_bench.py`): every engine scored against real in-between
  frames from openly licensed high-frame-rate footage, downloaded and checked by
  hash, run through ButterEye's own playback script. Anyone with the same
  footage gets the same numbers.
- **2D animation is recognised by itself, and a Video type choice.** Hand-drawn
  animation holds each drawing for two or three frames; camera footage and 3D
  change on every frame. With Video type on *Auto* (the default), ButterEye
  looks at each video for about a second and, where it finds held drawings in
  12 % or more of the moving frame pairs, smooths it with the 2D rules: RIFE
  first, motion vectors last, no cascade, held drawings re-timed. The row then
  says "2D animation, detected". *2D animation* and *3D or live action* decide
  it yourself, and that choice always wins. On 19 videos it treated 18 as
  intended (eight of nine 2D titles found, no live-action or 3D title taken
  for 2D; docs/spikes/m0w.md); a 2D film animated on almost every frame is not
  found. The answer is remembered without the file's name.

- **DRBA models for 2D animation on TensorRT** (experimental, optional).
  `contrib/build-drba.sh` downloads DistilDRBA (MIT), exports it to ONNX and
  installs it; playback runs it through the TensorRT engine already there, with
  no PyTorch. It smooths what moves on every frame (pans, zooms) and leaves a
  character drawn on twos or threes at the pace it was drawn at. A profile asks
  for it with `backend = "rife-trt"` and `model = "drba-v1"` or
  `"drba-v2_lite"`; Automatic never takes it. 1080p on an RTX 4090: 196 fps
  against RIFE v4.26's 213.
- `tools/perf/truth.py`: a ground-truth test for in-between frames (worst areas and flicker). Scenes
  drawn at twice the source rate, each isolating one thing that breaks
  interpolation, and real footage by its own middle frames; every engine is
  scored on its worst areas. Results of the first run: `docs/spikes/m0t.md`.

### Packaging

- **The Windows build works on a newer Fedora.** Its plugins are built in a
  Fedora 44 chroot, but fftw's source package (shipped as the source of
  `mvtools.dll`) was looked up in the building machine's own repositories, so
  on Fedora 45 the build stopped at the end. It is now fetched for the
  chroot's Fedora release, from Fedora's own repositories only.
- **The AppImage accepts the frames layer's link to glibc's loader.** On
  Ubuntu 22.04's glibc a `thread_local` in a shared library needs
  `ld-linux-x86-64.so.2`, which the layer check refused although it is part of
  the C runtime every Linux has.

## 0.0.7 — 2026-10-29

Videos can start smooth instead of dropping frames for the first seconds, smooth
copies keep the source's colour depth, fast pans are no longer held as scene
cuts, and the GPU motion vectors no longer break into a mosaic under strobes and
flashes. Smooth copies of files with non-ASCII names no longer fail.

### Added

- **Start videos smooth** (Settings → Even motion, off by default; `preload`
  and `preload_max_s` under `[general]`). ButterEye starts mpv paused and holds
  the first picture until smoothing is ready, so playback starts without the
  burst of dropped frames a filter added mid-play causes (about 4 in 10 starts
  logged "Dropping frames" in their first seconds). Measured on 7 videos from
  1080p to 4K (GPU motion vectors 4–6×, MVTools 2×): 18–271 dropped frames in
  the first 5 seconds without it, 0 with it. The hold was 1.8–2.3 seconds at
  1080p and 2.9–4.8 at 4K, and is never longer than the limit (2–30 s, default
  10). Pressing play during the hold starts at once; seeking is not affected.
  Only for videos ButterEye opens itself. A playlist entry is not held when
  smoothing is off or the video was paused, nor after ButterEye disconnects
  from the player. A longer read-ahead (`demuxer-readahead-secs`) in your own
  mpv.conf is kept.

### Improved

- **Fast pans are no longer mistaken for scene cuts.** A change between two
  frames above the scene-cut threshold now counts as a cut only when MVTools'
  own scene detection cannot follow the motion either, or when the change is
  very large. Before, a fast camera move held a frame instead of smoothing it:
  13 held frames in 8 seconds of a car chase, now 1. Real cuts are still found
  (62 of 64 caught by the threshold alone, on 33,000 frames of film). All
  engines; on a test clip with RIFE 24.6 → 25.8 dB. Costs under 0.5 ms a frame.
  Without MVTools the threshold decides alone, as before. This also applies
  to a Scene-cut sensitivity you set yourself: below 0.30, lowering it now finds
  fewer extra cuts than before, as motion MVTools can follow is not a cut;
  0.30 or more behaves as before.
- **GPU motion vectors (mvgpu):** where the vectors fail over an area (strobes,
  flashes, very fast motion) the in-between frame fades to a soft blend instead
  of holes and mosaic; film grain no longer makes in-between frames speckled
  and pulsing; and a global change in brightness no longer throws the motion
  search off. Flicker on a 4K HDR clip 0.53 → 0.07, worst area on a concert
  clip 0.27 → 0.53 (block SSIM). About 5% slower on the GPU alone.
- **MVTools** searches a little wider and retries blocks that match badly:
  +0.05 to +0.17 dB on every clip measured, at the same speed.
- **Smooth copies keep the source's colour depth by default.** The "10-bit
  colour" checkbox is now a **Colour depth** choice: "Same as source" (the
  default, also `depth` under `[render]` in config.toml), 8, 10 or 12-bit, and
  `buttereye render --depth`. Choices the encoder can't write are greyed out
  with the reason, and a note says when a copy will keep fewer bits than the
  source. What each encoder writes is read from ffmpeg itself.
  - 12-bit videos stay 12-bit with x265 (RIFE cut them to 10, even the
    original frames). x265 is offered first for them.
  - 10-bit on an 8-bit video now has 10 bits of RIFE's in-between frames
    (about 165 levels in a dark gradient instead of 44).
  - A 10-bit copy of an 8-bit or 10-bit video with H.264 is possible; "Same as
    source" stays 8-bit with H.264, which plays on more devices, and says so.
  - The source's depth and chroma ("10-bit 4:2:0") are shown in the convert
    windows and on the Sessions page; the Render page shows
    "libx265 · 10-bit".
  - 9-, 12-, 14- and 16-bit and NV12 videos were read with the wrong depth.
  - ProRes copies are always 10-bit, as before (8-bit is not offered for
    them), and a ProRes track kept by an earlier job is still reused.

### Fixed

- **Smooth copies of files with "⧸", "｜", accents or Japanese in their name
  failed at the end** with BE-4007: mkvmerge was given the name cut off at the
  first such character. YouTube titles often have them.

## 0.0.6 — 2026-10-28

Hand-drawn 2D animation now plays smoothly instead of still-still-still-jump.
Scene cuts in dark or similar-looking shots are caught, colours no longer shift
between frames, and seeking with RIFE is about a second faster.

On a Mac, and on a fanless MacBook Air in particular, smooth copies keep the
video's full size and finish sooner, the speed test measures what playback can
hold once the machine is warm, and heat or Low Power Mode no longer teaches
ButterEye that an engine is slow.

### New: 2D animation is treated differently from live action and 3D

- **Held drawings are re-timed.** Animation is usually drawn "on twos" or "on
  threes": each drawing is shown for 2 or 3 frames. Every engine smoothed that as
  if each frame were new motion, so at 2× the picture stood still for three frames
  and then jumped (half of all output steps did not move at all). ButterEye now
  finds drawings held 2–3 frames and replaces the repeats with in-between frames
  before smoothing, so the motion is even. On test clips the motion steps went from
  very uneven to even (step variation 1.00 → 0.05 on twos with RIFE, 1.00 → 0.01
  with MVTools). Live action, motion on ones, long deliberate holds and scene cuts
  are left as they were: output for those is byte-identical.
- **A "Content" setting per profile:** Automatic, Live action and 3D, or 2D
  animation. Automatic re-times held drawings only when the speed test shows room
  for the extra work (up to about 1.7× at 2×). 2D animation always does, and the
  automatic engine choice prefers RIFE, then MVTools, then GPU motion vectors.
  Offline renders re-time unless the profile says live action. If frames drop
  badly while re-timing, it is switched off for the rest of that video. Not on the
  TensorRT engine yet.

### New: picture controls

- **Colour controls** in Details → Settings: brightness, contrast, saturation,
  gamma and hue, applied by mpv after smoothing and saved in `[general.picture]`.
- **Colour LUTs.** Import a `.cube` 3D LUT once (it is copied into ButterEye's own
  folder) and it applies to playback and to smooth copies. It is left out of HDR10
  copies, where it would misread the colours.
- **Debanding strength and grain:** Light (mpv's own) or Strong, and how much
  grain hides what is left.
- **Sharp edges (RAVU),** a third upscaler next to Standard and Sharper: crisp
  edges for much less GPU time than FSRCNNX.
- **A/B view:** the original on the left half, smoothed on the right. Turn it on
  in Details → Settings, or press Alt+C in mpv for the video playing.
- **Anti-aliasing before smoothing** (a profile setting, off by default): stair-
  stepped edges are smoothed with znedi3 before the engine sees them. It runs on
  the CPU and needs the znedi3 plugin; without it the setting does nothing.
- **Even motion** in Details → Settings, both off by default. 2× of a 24 fps film is
  48 fps, which a 60 Hz screen shows as frames held 1-1-1-2, a slight regular
  judder. ButterEye now says so (in mpv's on-screen line, the window and the
  session details). "Blend frames the display can't show evenly" lets mpv blend
  the two frames around each in-between refresh, and "Match my display: even
  motion before size" smooths at a smaller size when that paces every frame
  evenly, instead of doubling at the full size.
- **Battery and heat rules.** A rule can match on battery power and on how hot the
  Mac is (`on_battery`, `thermal_min`, `thermal_max`), and a new built-in Battery
  profile smooths with GPU motion vectors at 2×. Details → Settings → Power offers
  "Use the Battery profile on battery" and "…or when the Mac runs hot". The rule
  tester uses the power state of the moment. The id `battery` is now a built-in
  one: a hand-written `[[profiles]]` entry with `id = "battery"` becomes an
  override of the shipped profile (keys it leaves out take the shipped values,
  and it can be reset but not deleted). ButterEye itself never wrote that id;
  rename such a profile to keep it as your own.
- **Rule frame rates written as decimals** (`fps_max = 23.976`, 29.97, 59.94) now
  mean the NTSC rate, in `config.toml` and in the rule editor; they used to miss
  NTSC films by a hair. `24000/1001` still means exactly that.

### New: smooth copies

- **The engine is chosen by time, at the video's own size.** A copy used to take
  RIFE and, when that was too slow, quietly make the file smaller (a 1080p film
  on an M2 became a 720p file after about 6.5 hours). Each size now shows the
  engine it would use and how long it takes; the best picture that finishes within
  twice the video's length is taken, else the fastest, and GPU motion vectors at
  full size come before RIFE at a smaller one.
- **A finished encode survives a failed copy of the other streams.** The video is
  kept and "Finish the copy" completes it without converting again. MP4 text
  subtitles (`mov_text`) are converted to SRT, which Matroska can hold, so that
  failure is also rarer.
- **10-bit colour** for 8-bit videos (less banding in gradients) with HEVC.
- **Copies pause while a video plays or the speed test runs,** and continue after,
  instead of sharing the GPU and spoiling both.
- **The colour LUT** applies to copies too.

### Improved

- **Scene cuts found by contrast with their surroundings,** not only by a fixed
  threshold. Cuts in dark scenes and between shots on the same backdrop (which
  showed a frame with the character missing) are now found. Fades, flashes and
  drawings on twos/threes are not marked. MVTools now honours cuts too.
- **GPU motion vectors (mvgpu) on flat colours and line art:** motion of 1, 3 or 5
  pixels a frame can now be followed (only even counts before), with a sub-pixel
  step, sharper Catmull-Rom sampling, a median that no longer erases the vectors of
  thin edges, and better handling of uncovered areas. Flat shapes went from about
  25–45 dB to 60–99 dB, and the three real test clips got slightly better too. The
  cost is about 10–35 % more GPU time per frame, depending on the content.
- **MVTools uses half-pixel vectors up to 1080p,** so slow pans and credit rolls no
  longer judder (a 1 px-per-frame pan came out as exact repeats). The speed test
  measures it the same way, and MVTools results from earlier speed tests are
  forgotten once.
- **Identical frames are copied instead of computed:** about 15 % faster on
  animation (more on screen recordings), with no visible difference.
- **The speed test measures what playback holds.** The engines playback chooses
  between (GPU motion vectors, MVTools) are measured first, while the machine is
  cool, and at every size up to 4K; the best of them is then held for 150 s, so a
  fanless Mac's warm speed is what is kept. RIFE is cut short once it is plainly
  far too slow (it took minutes per model). It takes a few minutes in all.
- **One bar for "keeps up".** Setup, the speed test and playback now agree: an
  engine Setup proposes is one playback will use. "Repeatable" is shown but no
  longer changes the recommendation, and the speed test's plot draws the real-time
  bar, with the target as a fainter line.
- **Speed-test results are kept honest.** A result records the versions it was
  measured with and the power and heat state; one made while a video played or a
  copy ran is kept but not used, one from other versions is not used, and one older
  than 60 days is measured again in the background (still used meanwhile). A
  failed in-mpv pass is retried once instead of ruling GPU motion vectors out for
  good.
- **Speed limits learned during playback recover.** A slow scene lowered an
  engine's limit for 30 days and nothing raised it. A clean run now raises it
  again, an unconfirmed limit recovers with age, and nothing is learned while
  macOS reports serious heat or Low Power Mode. Limits learned by earlier versions
  are forgotten once.
- **Sharper (FSRCNNX) only where it shows:** it runs on every smoothed frame, so it
  is left off when the picture is enlarged less than 1.8×, while smoothing at a
  smaller size, and on battery or when hot.
- **Automatic tries GPU motion vectors at a smaller size** before settling for
  MVTools at the full size.
- **Faster seeking with RIFE (Fedora).** The RIFE plugin keeps its GPU instance and
  its model across mpv's seeks: seek to playback 1.5–1.9 s → about 0.3–0.4 s.
  When nothing is playing it holds about 116 MiB of video memory.

### Fixed

- **Chroma shifted half a pixel on interpolated frames** of video whose colour
  samples are centred or top-left (most UHD and HDR10 files), so colour edges
  wobbled between source and in-between frames. Every conversion now uses the
  source's chroma location, with a sharper Spline36 kernel.
- **8-bit offline renders were tagged with the wrong chroma location** (centre),
  so players shifted colour by half a pixel. The source's location is now kept.
- **MVTools showed black frames at the start** of live playback.
- **A film that kept dropping a few frames was left that way.** Automatic
  replaced its engine only after 15 % of frames dropped for 10 s; a 4K film on
  MVTools dropped up to 10 % for half a minute while other programs loaded the CPU,
  and nothing changed. Now 4 % for 30 s moves that video to what keeps up (a
  smaller size, block mode or another engine), without marking the engine as slow
  for other videos.
- **Engines were marked as slow for 30 days by drops that were not theirs.** Drops
  while ButterEye built a TensorRT engine on the same GPU, and near-total drops
  (95–101 %, from an engine that kept up seconds before: a hidden window or another
  program on the GPU), were stored as the engine's speed. On the dev box that
  ruled out GPU motion vectors at every size and TensorRT at 1080p, which left a
  4K film on the CPU. Drops during a TensorRT build now move only that video to
  another engine, near-total drops change nothing (any engine would drop them),
  and what was stored before is forgotten once.
- **An encoder failure was reported as a smoothing-script failure** ("try another
  smoothness setting") when ffmpeg stopped first, for example on a full disk.
- **Variable frame rate was detected where there was none** in MP4s with edit
  lists, which converted them to an odd rate such as 47.89 fps.
- **HDR10 copies made without mkvmerge lacked the container's mastering
  metadata.**
- **A live mpv was reported as "Lost the connection"** after an unexpected error
  in ButterEye (a full disk while writing the smoothing script); the filter is now
  rolled back and the video keeps playing.
- **Quitting mpv during the first seconds of smoothing said "filter failed".**
- **The smoothing on/off key in mpv could switch twice** while ButterEye was busy.
- **ButterEye's own starting mpv was listed as one to attach to.**
- **A slow detach at quit was reported as failed** although it had completed.
- **"mpv not found" suggested `sudo dnf install mpv` on a Mac.**
- **`buttereye render` and `play` with a relative path** failed every copy with
  "The smoothing script failed" (vspipe runs in another folder).
- **"Future exception was never retrieved"** was printed when mpv closed while
  ButterEye was sending it a request.
- **Setup's wording for GPU motion vectors** now says what playback does with them.
- **Saving settings over a hand-edited `config.toml`** keeps a `config.toml.bak`
  of it first (the writer keeps no comments or layout).
- **The status badge used the theme's coloured icon** on desktops with no icon
  theme chosen (qt6ct, bare Hyprland) instead of the glyph in the text colour.

### macOS

- **Copies keep the Mac awake** while they run (the display can still sleep), and
  App Nap no longer slows them down.
- **HEVC and ProRes 422 HQ on the Mac's media engine** (VideoToolbox) for smooth
  copies; HEVC is the default for SDR. A copy made with GPU motion vectors or
  MVTools encodes much faster this way.
- **mpv decodes with VideoToolbox** instead of trying NVIDIA's decoder first.
- **The GUI's log and settings moved to `~/Library`** (Logs/ButterEye, where
  Console.app and Storage see them, and Application Support), from
  `~/.local/state/buttereye`; the old files are moved once.
- **"Open with ButterEye" and dropping a video on the Dock icon** play it.
- **Copies started from Finder use Homebrew's mkvmerge** when mkvtoolnix is
  installed (Finder's PATH has no `/opt/homebrew/bin`), keeping chapters,
  attachments and HDR10 mastering data. Without it, MP4 subtitles become SubRip
  and the copy still succeeds. A build can carry mkvmerge with
  `BUTTEREYE_BUNDLE_MKVMERGE=1`; it is not carried by default because it brings
  61 MiB of Homebrew's Qt and ICU.
- **The speed test measured nothing inside mpv on a Mac.** Its generated source
  has no end, so every engine was handed an endless clip and mvgpu refused it;
  mpv aborted on every pass, the vspipe speed was shown instead and nothing was
  marked real time. The clip is now bounded, and `buttereye bench` prints the
  notices that say when a pass could not be measured.
- **A rebuilt or re-copied ButterEye.app kept its speed test.** Results are tied
  to the bundled programs' contents, not their file dates.
- **The macOS build failed on Homebrew formulae with "@" in their name**
  (openssl@4): their licence entry is spelled `openssl.40.4` in the SBOM.
- **A copy run from Downloads** (macOS runs it from a hidden read-only copy) is
  told to move ButterEye.app to Applications, instead of trying to clear the
  download mark where it can't.
- **No "GPU faults can't be checked" notice** and no 0.3 s wait at the end of
  every GPU session on a Mac.
- **Smaller app:** debug symbols are stripped from the bundled programs.

### Linux and Windows

- **Copies keep the machine awake** while they run: a `systemd-inhibit` lock on
  Linux (shown by `systemd-inhibit --list`), a power request on Windows that also
  covers Modern Standby laptops. The display can still sleep.
- **Copies pause on Windows too** while a video plays or the speed test runs, and
  continue after (they used to keep going at lower priority and share the GPU).
- **Battery and Power Saver are read on Linux and Windows laptops.** On a
  discharging laptop Sharper is left off; with the power saver on (the ACPI
  platform profile on Linux, Energy Saver on Windows) playback keeps more
  headroom and no longer teaches ButterEye that an engine is slow; and Details →
  Settings → Power offers "Use the Battery profile on battery". Desktops don't
  show the Power box.
- **NVIDIA's encoders (NVENC) are test-encoded before they are offered** for a
  copy, as the Mac's media engine is, so a driver that lists `hevc_nvenc` but can't
  run it no longer fails the copy. A failure that looks temporary (the GPU busy or
  out of memory) is tried again next time.
- **ProRes 422 HQ on the CPU** (`prores_ks`) for smooth copies, listed last, when
  ffmpeg has it. The files are very large and the audio is AAC.
- **RIFE needs a speed test first on integrated GPUs,** as on a Mac: until one
  shows it keeps up, live playback uses another engine instead of stalling and
  falling back at the start of the video.
- **A video named on the command line with a relative path** now plays from the
  GUI too (`buttereye-gui clip.mkv`).
- **"Install ffmpeg-free or RPM Fusion's ffmpeg"** was suggested on every system
  when the encoders were missing; it now names the command for this one.

### Linux AppImage

- **The AppImage carries mvgpu,** ButterEye's GPU motion vectors, so it smooths
  4K and high frame rates on the GPU. RIFE still needs the Fedora packages.
- **Its FFmpeg encodes with NVENC** on an NVIDIA machine (SDR copies; HDR10 still
  uses x265 or SVT-AV1). Nothing NVIDIA is bundled: the driver's own libraries
  are used when present.

### Windows

- **"Open with" lists ButterEye** for MP4, MKV, WebM, MOV, AVI and TS files, and
  the video opens in it. Uninstalling removes the entry (only for the copy that
  registered it).
- **The GUI's settings and log moved** next to the core's, to
  `%APPDATA%\ButterEye\gui.ini` and `%LOCALAPPDATA%\ButterEye\state\logs\gui.log`,
  from `~/.local/state/buttereye`; the old files are moved once.
- **The installer refuses a stale plugin build** (mvgpu or RIFE built from older
  sources than the release) and says to run `build-plugins.sh` again.

### Packages

- `buttereye-vs-mvgpu` 0.0.2 (the odd-pixel motion, sub-pixel and edge-safe median
  work above) and `buttereye-vs-rife-ncnn` 9.33-3 (the instance kept across seeks);
  `buttereye` recommends at least these versions.

## 0.0.5 — 2026-10-14

On a Mac, ButterEye now gets the programs inside it past Gatekeeper on its own the
first time it is set up.

### Changed

- **macOS: first-time setup clears the download mark itself.** On its first run from
  ButterEye.app (the simple window's silent setup, the Setup wizard's first check, or
  `buttereye setup`), ButterEye runs
  `xattr -dr com.apple.quarantine <path to>/ButterEye.app` when any program inside the
  app is still marked, so mpv, ffmpeg and vspipe are no longer held behind a prompt
  after the app was opened with System Settings ▸ Open Anyway. It runs only when
  something is marked; a failure is logged and the doctor still names the command.

### Added

- **A Linux AppImage (experimental)** on the release, for distributions other than
  Fedora: one file, mpv included, glibc 2.35 or newer, MVTools on the CPU only.

## 0.0.4 — 2026-10-13

Live smoothing no longer makes frames your screen can't show, which on a 60 Hz
screen also made ButterEye believe a fast enough engine was too slow.

### Fixed

- **"Double (2×)" no longer asks for more frames than your display shows.** A 50 fps
  video on a 60 Hz screen was smoothed to 100 fps; mpv threw 40 of every 100 frames
  away, ButterEye reported "Dropping frames" although the engine kept up, and then
  remembered the engine as too slow. Double and a fixed rate now stop at the display
  rate (50 fps on 60 Hz → 60, which is just as smooth on that screen), and a video
  the screen already shows at full rate plays as it is. Speed limits learned by
  earlier versions are forgotten once, since some came from those dropped frames.
- **A display rate such as 60.0024 Hz is read as 60**, so a 50 fps video goes to
  60 rather than to a rate that shares no frame with it (about 13 % less work with
  MVTools, measured).
- **Automatic prefers GPU motion vectors at a smaller size** when the display can't
  show twice the video's rate, instead of requiring a doubling no screen could show.

## 0.0.3 — 2026-10-13

ButterEye now runs on **macOS** (Apple silicon, experimental), and Automatic no longer
throws away a speed test that recommended GPU motion vectors.

### New: ButterEye for macOS (experimental)

- **One disk image.** `ButterEye-0.0.3-macos-arm64.dmg` holds a self-contained
  `ButterEye.app`: its own Python, Qt and VapourSynth, mpv with the VapourSynth filter,
  FFmpeg, the smoothing plugins (MVTools, GPU motion vectors and RIFE through MoltenVK)
  and the RIFE models. No Homebrew needed. Drag it to Applications. The command line is
  `/Applications/ButterEye.app/Contents/MacOS/buttereye`.
- **Not notarised.** The app is signed ad hoc, not by an Apple Developer ID, so macOS
  refuses to open a downloaded copy until you clear the download mark once:
  `xattr -dr com.apple.quarantine /Applications/ButterEye.app`. ButterEye's system
  checks say so, with that command, if any part of the app is still marked.
- **Needs macOS 27 and an Apple silicon Mac** (M1 or newer). Intel Macs are not
  supported.
- **What smooths live.** MVTools and GPU motion vectors smooth 1080p live on an M2.
  **RIFE is for smooth copies only on a Mac**: it runs at 6–10 fps at 1080p, far below
  live speed, so ButterEye never picks it for live playback unless a speed test on that
  Mac shows it keeps up, or you choose it yourself. At 1440p the CPU and GPU engines are
  right at the edge of real time, and at 4K nothing keeps up yet.
- **What is tested.** Everything was measured on one Mac (M2, macOS 27): the system
  checks, live smoothing, smooth copies, a speed test of every engine and the window.
  Other Macs, other macOS versions and System Settings ▸ Privacy & Security ▸ *Open
  Anyway* have not been tried. TensorRT does not exist on macOS.
- The app writes one line to `~/.config/vapoursynth/vapoursynth.toml` so VapourSynth
  finds the app's Python; it keeps every other line.
- The source code of everything built into the app is published with it
  (`ButterEye-0.0.3-macos-sources.tar`).

### Fixed

- **A speed test that recommended GPU motion vectors is no longer thrown away.**
  Setup and the speed test's top candidates ignored such a run and fell back to the
  first engine in quality order, without a measurement. They now take the best engine
  from the same run that kept up in real time.
- **Storage and Clean work again on Fedora 45.** With Python 3.15 and PySide6 6.11,
  the window's Storage page showed an error instead of the sizes, and Clean and the
  model list failed with BE-9999. ButterEye now works around the Python/PySide6 fault.
- **RIFE no longer crashes on a long model path** (Fedora). A model folder path of 242
  characters or more aborted `vspipe` or mpv with "buffer overflow detected"; fixed in
  `buttereye-vs-rife-ncnn` 9.33-2.
- **GPU motion vectors find MoltenVK-style portability drivers** (`buttereye-vs-mvgpu`
  0.0.1-2). Nothing changes on Fedora or Windows.

## 0.0.2 — 2026-10-11

ButterEye now runs on **Windows** as well as Fedora 44 and 45, and live playback no
longer stutters on 4K films whose engine was chosen too optimistically.

### Fixed

- **4K films no longer get an engine that can't keep up.** ButterEye estimated an
  engine's speed on a bigger picture from a 1080p speed test by pixel count alone;
  real cost grows faster, so a 3840×1616 HDR10 film got RIFE · TensorRT and dropped
  most of its frames. The estimate now accounts for that.
- **ButterEye corrects itself while you watch.** If an engine Automatic chose keeps
  dropping many frames, ButterEye switches to one that keeps up and remembers it for
  that size, so reopening the film doesn't repeat the problem. An engine you chose
  yourself is left alone, as before.

### New: ButterEye for Windows (experimental)

- **One installer.** `ButterEye-0.0.2-setup.exe` installs everything ButterEye needs
  except mpv (`winget install shinchiro.mpv`): its own Python, Qt and VapourSynth, the
  smoothing plugins (RIFE, GPU motion vectors, MVTools), the RIFE models, the GPU list
  tool and the video reader for smooth copies. It installs for your account only,
  without administrator rights, adds "ButterEye" to the Start menu (and the desktop if
  you want), `buttereye.cmd` for the command line and an uninstaller in Settings ▸ Apps.
  Running it again repairs an installation. It needs 64-bit Windows 10 version 1903 or
  newer and Microsoft's Visual C++ runtime, which it offers to download from Microsoft;
  ButterEye's system checks say when it is missing, and the window says so too.
- **Microsoft's terms.** Python's Windows build includes two files of Microsoft's
  runtime; the installer asks you to accept Microsoft's terms for them (everything
  else is free software, with every licence text installed alongside).
- **What is tested.** The installer installs, runs its system checks and smooths
  with MVTools on GitHub's Windows machines, and runs every engine on a real GPU under
  Wine. RIFE and GPU motion vectors on a real Windows PC with a graphics card have not
  been tried yet, the installer is not code-signed (Windows SmartScreen will warn),
  and the experimental TensorRT path and the GPU-fault history are Linux-only for now.
- **Under the hood:** everything that differs between the systems goes through one
  module (`buttereye.core.osapi`: named pipes, job objects, Windows folders and
  locks); the system checks read the installer's record and suggest Windows fixes;
  the plugins are cross-built on Fedora (`packaging/windows/`, with a fix for RIFE's
  model loading on Windows); `tests/windows/` runs under Wine and on GitHub's Windows
  machines. The source code of everything built for Windows is published with it.

## 0.0.1 — 2026-10-10

The first release. ButterEye is in **alpha**: it works on the machines it was tested
on, but expect rough edges. It runs on **Fedora 44 and 45 only** (Linux, x86_64).

### What ButterEye does

- **Smoother playback in mpv.** Drop a video on the window (or run `buttereye play
  FILE`) and it plays in your distribution's own mpv with new in-between frames, so
  motion looks smoother. ButterEye never edits your `mpv.conf`; it starts mpv with its
  own settings and adds a VapourSynth filter while the video plays.
- **Four smoothing engines, picked for your computer:**
  - **RIFE** (a neural network) on the GPU through **Vulkan**, on AMD, Intel or NVIDIA
    cards.
  - **RIFE through NVIDIA TensorRT** (experimental): about four times faster than the
    Vulkan path on the cards it was measured on. You build the TensorRT plugin yourself
    (`contrib/build-vstrt.sh`); once it is set up, ButterEye uses it by default.
    ButterEye never ships or downloads NVIDIA software.
  - **mvgpu**, ButterEye's own GPU motion-vector engine (Vulkan compute): very fast,
    even at 4K and high refresh rates, for videos RIFE can't keep up with live.
  - **MVTools** on the CPU, for computers without a usable GPU.
- **A speed test** measures each engine inside mpv once per GPU, and **Automatic**
  chooses the best engine that keeps up. If a video is too demanding, ButterEye smooths
  it at a smaller size or switches engine instead of stuttering, and it notices a stalled
  or crashed filter and recovers.
- **Frame-rate choices:** double (2×), 60 fps, or match your display's refresh rate.
- **HDR10.** Smooth copies of HDR10 videos (also HDR10+ and Dolby Vision with an HDR10
  base layer) are saved as HDR10 with x265 or SVT-AV1, keeping the mastering data.
  Live smoothing of HDR10 is available as an **experimental** option on the video's row.
- **Smooth copies.** The second drop zone ("Save a smooth copy") renders a smoothed file
  in the background, with progress, time left, cancel, and an optional smaller output
  size. Copies are saved as MKV and keep the audio, subtitles and chapters.
- **Picture options:** Standard, Sharper (the bundled FSRCNNX upscaling shader), Less
  banding (mpv's own debanding), or both. Your own mpv shaders are kept.
- **On-screen info in mpv:** a short line with the frame rates, whether the CPU or the
  GPU smooths, and the engine in use (choose how long it stays and what it shows in Details ▸ Settings).
- **Per-file logs:** every playing video and every smooth copy has **Copy log**, which
  copies what ButterEye and mpv or the encoder logged about that file. Closed or crashed
  players keep their row for a while, with the reason.
- **System checks** (Details ▸ System): mpv, VapourSynth, the plugins, the GPU,
  recent GPU faults and conflicting `mpv.conf` settings, each with a plain explanation
  and the command that fixes it.
- **A `buttereye` command** for everything the window does (`doctor`, `setup`, `play`,
  `render`, `bench`, `profiles`, `licence` and more), with `--json` output.
- **The Carino look:** a dark interface in the Carino Systems visual language (gold
  accents, IBM Plex and Red Hat Display type), keyboard and screen-reader friendly.
- **Fedora 44 and 45 RPMs** for the application and its plugins: `buttereye`,
  `buttereye-vs-rife-ncnn`, `buttereye-rife-ncnn-models`, `buttereye-vs-mvtools` and
  `buttereye-vs-mvgpu`, built from source with networking off.
- **About ▸ Releases and updates** opens this project's releases page; ButterEye itself
  never goes online to check for updates.

### Known limits

- **Linux only, Fedora 44 and 45 only.** macOS and Windows are not supported (see the
  README). Other Linux distributions may work from source but are untested.
- **4K live smoothing** with RIFE needs a very fast GPU (RTX 4080/4090 class with
  TensorRT); on other GPUs ButterEye smooths 4K at a smaller size or uses mvgpu.
- **TensorRT is experimental** and needs NVIDIA's own packages, which NVIDIA does not
  publish for Fedora. The first play at a new size builds an engine (about 30 s at
  1080p); the video plays with the Vulkan path meanwhile.
- **Live HDR** covers HDR10 (PQ) only and is experimental. HLG videos play without
  smoothing; HDR10+ and Dolby Vision dynamic metadata is not carried live. Smooth
  copies refuse HLG, Dolby Vision profile 5 and Dolby Vision without an HDR10 base.
- **Not in this release:** attaching to an mpv you started yourself, acting on
  leftover filters, writing the include line into your `mpv.conf` for you, bug-report
  bundles, model downloads and installing a model from a file, and denoising.
- **No COPR repository yet.** Install the RPMs from the GitHub release (see the
  README); a `dnf copr enable` repository is planned.
- The interface is in English only.
