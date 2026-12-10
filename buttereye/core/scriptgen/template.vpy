# SPDX-License-Identifier: AGPL-3.0-or-later WITH AdditionRef-ButterEye-generated-output
# Copyright (C) 2026 The ButterEye contributors
#
# ButterEye frame-interpolation script (SCOPE §4.4). Written from scratch.
#
# Generated from one static template: copies differ only in the data block below,
# whose values are Python literals written with repr(). Every other parameter
# (rates, colour, backend settings, paths of data files) arrives as JSON in
# ``user_data`` and is parsed with json.loads; nothing from a file name or a title
# ever becomes code.
#
# Two entry points:
#   mpv     the vapoursynth filter provides ``video_in`` and ``user_data``
#   vspipe  ``vspipe -a user_data=<json> script.vpy -`` with a ``source`` entry
import json
import os
import sys
from fractions import Fraction

import vapoursynth as vs

# --- ButterEye data block (generated) ---
PLUGIN_DIR = '/usr/lib64/buttereye/vapoursynth'
FFMS2_LIB = '/usr/lib64/libffms2.so.5'
# --- end of data block ---

core = vs.core

USER_DATA_VERSION = 1
MATRICES = ('709', '170m', '470bg', '240m', '2020ncl', '2020cl', 'fcc', 'ycgco')
MATRIX_PROP = {1: '709', 4: 'fcc', 5: '470bg', 6: '170m', 7: '240m', 8: 'ycgco',
               9: '2020ncl', 10: '2020cl'}
#: zimg names, in _ChromaLocation order (0..5)
CHROMA_LOCS = ('left', 'center', 'top_left', 'top', 'bottom_left', 'bottom')
#: the profile default scene threshold (profiles/defaults.py), for what needs
#: cuts even when the core sends none: MVTools, and hold fill on every engine
DEFAULT_SC_THRESHOLD = 0.12
# MVTools: at most this many VapourSynth threads. Its work is memory-bound, and
# one thread per CPU thread (VapourSynth's default) made it slower: Ryzen 9 5900X
# (12 cores, 24 threads), FlowFPS 2x, vspipe 1080p 100 -> 134 fps at 8 threads,
# 6 / 10 / 12 / 16 / 24 all slower; inside mpv (16 frames in flight) 1080p
# 104 -> 114, 1440p 68 -> 72, 2160p 30 -> 36 fps. Same output frames. Measured on
# that CPU only (2026-12-09); a cap, so smaller CPUs keep one thread per CPU thread
MV_THREADS_MAX = 8


def _settings():
    raw = globals().get('user_data')
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8')
    if not raw:
        raise vs.Error('ButterEye: user_data is missing')
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('v') != USER_DATA_VERSION:
        raise vs.Error('ButterEye: unsupported user_data version')
    return data


def _load(namespace, filename):
    # Absolute path from the private, non-autoload directory; skip if a copy of
    # the plugin is already loaded (distro or autoload), which would fail.
    # Plugins are named for Linux ('librife.so'); the Windows builds are .dll and
    # the macOS ones .dylib, because that is the extension VapourSynth's own autoload
    # scan accepts on each (R81, src/core/vscore.cpp:65-69). LoadPlugin itself takes
    # any name, so without this the .so simply is not on disk and dlopen says so.
    if os.name == 'nt' and filename.endswith('.so'):
        filename = filename[:-3] + '.dll'
    elif sys.platform == 'darwin' and filename.endswith('.so'):
        filename = filename[:-3] + '.dylib'
    if not hasattr(core, namespace):
        core.std.LoadPlugin(os.path.join(PLUGIN_DIR, filename))


def _rate(value, fallback=None):
    if isinstance(value, list) and len(value) == 2:
        return Fraction(int(value[0]), int(value[1]))
    if fallback:
        return Fraction(fallback).limit_denominator(1001)
    raise vs.Error('ButterEye: no frame rate')


def _matrix(cfg, clip, props):
    # 1. explicit matrix from user_data (the core passes mpv's video-params);
    # 2. the _Matrix frame property, when the source sets one;
    # 3. by frame height. Never a hard-coded 709.
    name = cfg.get('matrix')
    if name in MATRICES:
        return name
    if props is not None:
        name = MATRIX_PROP.get(props.get('_Matrix'))
        if name is not None:
            return name
    return '709' if clip.height >= 720 else '170m'


def _range(cfg, props):
    name = cfg.get('range')
    if name in ('limited', 'full'):
        return name
    if props is not None and props.get('_ColorRange') == 0:
        return 'full'
    return 'limited'


def _chromaloc(cfg, props):
    # Where the chroma samples sit: 1. from user_data (the core passes mpv's
    # video-params); 2. the _ChromaLocation frame property (ffms2 sets it);
    # 3. left, the MPEG-2/H.264/HEVC default. Every conversion of the frame
    # names it both ways, or zimg writes left and interpolated frames shift
    # half a pixel against the source frames between them.
    name = cfg.get('chromaloc')
    if name in CHROMA_LOCS:
        return name
    if props is not None:
        loc = props.get('_ChromaLocation')
        if isinstance(loc, int) and 0 <= loc < len(CHROMA_LOCS):
            return CHROMA_LOCS[loc]
    return 'left'


def _to_rgb(clip, fmt, matrix, rng, loc):
    # Spline36 both ways: ~2.5 dB better chroma than Bicubic through the round
    # trip, at the same cost; interpolated frames alternate with source frames,
    # so softer chroma would pulse
    return core.resize.Spline36(clip, format=fmt, matrix_in_s=matrix, range_in_s=rng,
                                chromaloc_in_s=loc)


def _to_yuv(rgb, fmt, matrix, rng, loc, cfg):
    return core.resize.Spline36(rgb, format=fmt.id, matrix_s=matrix, range_s=rng,
                                chromaloc_s=loc, dither_type=_dither(fmt, cfg))


def _source(cfg):
    if 'video_in' in globals():
        clip = globals()['video_in']
        rate = _rate(cfg.get('src_fps'), globals().get('container_fps'))
        clip = core.std.AssumeFPS(clip, fpsnum=rate.numerator, fpsden=rate.denominator)
        return clip, None
    src = cfg.get('source') or {}
    kind = src.get('kind')
    if kind == 'blank':
        rate = _rate(src.get('fps'))
        bits = int(src.get('bits', 8))
        fmt = vs.YUV420P12 if bits > 10 else (vs.YUV420P10 if bits > 8 else vs.YUV420P8)
        clip = core.std.BlankClip(format=fmt, width=int(src['width']), height=int(src['height']),
                                  fpsnum=rate.numerator, fpsden=rate.denominator,
                                  length=int(src.get('length', 48)))
    elif kind == 'file':
        if not hasattr(core, 'ffms2'):
            if not os.path.exists(FFMS2_LIB):
                raise vs.Error('ButterEye: the ffms2 source plugin is not installed')
            core.std.LoadPlugin(FFMS2_LIB)
        opts = {}
        if src.get('cache'):
            opts['cachefile'] = src['cache']  # never beside the user's video
        rate = _rate(cfg.get('src_fps')) if cfg.get('src_fps') else None
        if rate is not None and src.get('cfr'):
            # variable frame rate: ffms2 converts to constant (SCOPE 7.3)
            opts['fpsnum'], opts['fpsden'] = rate.numerator, rate.denominator
        clip = core.ffms2.Source(src['path'], **opts)
        if rate is not None and not src.get('cfr'):
            clip = core.std.AssumeFPS(clip, fpsnum=rate.numerator, fpsden=rate.denominator)
    else:
        raise vs.Error('ButterEye: no source')
    return clip, clip.get_frame(0).props


# ---- what changes between frames: scene cuts, held drawings, still pairs ----
# Measured on quarter-size 8-bit luma: d[n] is the mean absolute difference of
# frames n and n+1 (0..1), dmax[n] the largest one in code values. Thresholds
# from 2D and live-action test clips (synthetic ones/twos/threes/mixed, cuts,
# a flash, a fade; three real clips).
#: a relative cut: above CUT_MIN and CUT_RATIO x the largest change among the
#: neighbours CUT_BACK before to CUT_AHEAD after (held ones count as CUT_FLOOR).
#: Dark and same-backdrop cuts in animation stay far below the absolute
#: threshold; fades, flashes and drawings on twos/threes/fours stay unmarked.
#: It also marks a large pose change after a long hold inside a shot (12 on one
#: real clip: a mouth, an eye, an arm): that slot then shows the source frame,
#: as without interpolation, instead of a morph between the two poses.
CUT_MIN, CUT_RATIO, CUT_FLOOR = 0.02, 5.0, 0.003
CUT_BACK, CUT_AHEAD = 4, 3
#: above the absolute threshold a pair is a cut only when MVTools' own scene
#: detection on the quarter-size clip (CUT_MC_SAD, CUT_MC_BLOCKS) cannot
#: motion-compensate it either, or above CUT_HARD: a fast pan reaches 0.12-0.20
#: too, and was held (a repeated frame). Without MVTools, the threshold alone
#: decides.
CUT_HARD, CUT_MC_SAD, CUT_MC_BLOCKS = 0.30, 400, 100
#: a held drawing: below DUP_ABS, or (noisy sources) below DUP_NOISY and under a
#: DUP_RATIO-th of the change around it (two frames each side)
DUP_ABS, DUP_NOISY, DUP_RATIO = 0.0015, 0.012, 4.0
#: a still pair, copied instead of interpolated: no visible difference at all.
#: The largest-difference test keeps a small moving object out (its mean is tiny);
#: a pair that passes is confirmed at full size on every plane (STILL_FULL, 8-bit
#: code values), where a 2 px object moving 2 px can vanish at quarter size.
#: Real still pairs differ by 2-9 there (compression noise)
STILL_MEAN, STILL_MAX, STILL_FULL = 0.0003, 4, 12
#: hold fill re-times drawings held 2..hold_max frames; longer is a deliberate hold
HOLD_RANGE = (2, 4)


def _shift(clip, k):
    # frame n of the result is clip[n + k], clamped at both ends
    k = max(-clip.num_frames + 1, min(k, clip.num_frames - 1))
    if k > 0:
        return clip[k:] + clip[-1] * k
    if k < 0:
        return clip[0] * (-k) + clip[:k]
    return clip


def _ahead(clip):
    # The clip as the frame analysis looks ahead in it. Offline it is the clip:
    # its length is real and _shift repeats the last frame past it. In mpv the
    # length is a placeholder (134217727), and a request past the real end fails
    # ("EOF or filter EOF/reinit"); the output frame that needs it fails with it
    # and playback ends there, up to 6 source frames early. Here such a frame is
    # the last one repeated, as offline. Not a frame count from the core: mpv
    # numbers frames from 0 again at every seek and start, so only a request
    # can tell where the end is. Each frame is asked for here first (on a
    # VapourSynth thread, which the core sets free while it waits), and the
    # filters reading it are given either the clip or the repeat. The repeat
    # reads as one drawing held to the end, longer than any hold fill re-times:
    # the fill, which reads the clip itself, never asks for a frame past it.
    # Only the analysis' quarter-size clip goes through here (and full-size
    # frames only for a still pair): each request waits for its frame, and a
    # FrameEval on every full-size frame cost a quarter of MVTools' rate (4K
    # 10-bit film smoothed at 1080p: 55 fps out of 74; here 70).
    if 'video_in' not in globals():
        return clip
    #: 'end': (the first frame past the end, the last one repeated), once found
    state = {}

    def real(n):
        try:
            clip.get_frame(n)
        except vs.Error as e:
            if 'EOF' not in str(e):
                raise
            return False
        return True

    def probe(n):
        end = state.get('end')
        if end is not None and n >= end[0]:
            return end[1]
        if real(n):
            return clip
        # threads ask out of order: the end may be a few frames further back.
        # Each candidate is asked for again, never assumed: while it starts, mpv
        # serves a few frames that a short file doesn't have once it plays
        last = n - 1
        while last >= 0 and not real(last):
            last -= 1
        if last < 0:
            raise vs.Error('ButterEye: no source frames')
        if 'end' not in state:
            state['end'] = (last + 1, core.std.Loop(clip[last], clip.num_frames))
        return state['end'][1]

    return core.std.FrameEval(clip, probe)


def _analyse(clip, threshold):
    # Two small clips whose frames carry the flags of the source frame: ``dups``
    # _BEDup (n+1 repeats the drawing of n) and _BEStill (n and n+1 are the same
    # picture), ``cuts`` _BECut (a cut between n and n+1: above ``threshold`` and
    # not motion-compensated, or by the relative rule; _is_cut). A dups frame
    # reads source frames n-2..n+3, a cuts frame n-CUT_BACK..n+CUT_AHEAD+1; kept
    # apart so nothing reaches further back than it has to.
    w = max(16, clip.width // 4 // 2 * 2)
    h = max(16, clip.height // 4 // 2 * 2)
    small = _ahead(core.resize.Bilinear(clip, w, h, format=vs.GRAY8))
    stats = core.std.PlaneStats(core.std.Expr([small, _shift(small, 1)], 'x y - abs'))

    def dup(n, f):
        lo2, lo, here, hi, hi2 = (x.props['PlaneStatsAverage'] for x in f)
        motion = max(min(lo, hi), min(lo2, hi2), min(lo, hi2), min(lo2, hi))
        out = f[2].copy()
        out.props['_BEDup'] = int(here < DUP_ABS
                                  or (here < DUP_NOISY and here * DUP_RATIO < motion))
        out.props['_BEStill'] = int(here < STILL_MEAN and f[2].props['PlaneStatsMax'] <= STILL_MAX)
        return out

    mc = _mc_cuts(small)
    window = [_shift(stats, k) for k in range(-CUT_BACK, CUT_AHEAD + 1)]

    def cut(n, f):
        d = [x.props['PlaneStatsAverage'] for x in f[:len(window)]]
        unexplained = bool(f[-1].props.get('_SceneChangePrev', 0)) if mc is not None else None
        out = f[CUT_BACK].copy()
        out.props['_BECut'] = int(_is_cut(d, threshold, unexplained))
        return out

    dups = core.std.ModifyFrame(stats, [_shift(stats, k) for k in range(-2, 3)], dup)
    cuts = core.std.ModifyFrame(stats, window + ([mc] if mc is not None else []), cut)
    return dups, cuts


def _is_cut(d, threshold, unexplained=None):
    # d: the changes CUT_BACK pairs before to CUT_AHEAD after, the pair itself at
    # CUT_BACK. ``unexplained``: MVTools could not motion-compensate the pair
    # (None: no MVTools, the absolute threshold decides alone)
    here = d[CUT_BACK]
    around = max([CUT_FLOOR] + d[:CUT_BACK] + d[CUT_BACK + 1:])
    absolute = here > threshold and (unexplained is None or unexplained or here > CUT_HARD)
    return absolute or (here > CUT_MIN and here > CUT_RATIO * around)


def _mc_cuts(small):
    # Frame n carries _SceneChangePrev when MVTools finds no motion that explains
    # source frames n -> n+1 (it reads n+1, inside CUT_AHEAD). Under 0.5 ms a
    # frame at 4K. None without the plugin
    try:
        _load('mv', 'mvtools.so')
    except vs.Error:
        return None
    sup = core.mv.Super(small, pel=1, hpad=8, vpad=8)
    vec = core.mv.Analyse(sup, isb=False, blksize=8, overlap=0, delta=1)
    return _shift(core.mv.SCDetection(small, vec, thscd1=CUT_MC_SAD, thscd2=CUT_MC_BLOCKS), 1)


def _stills(clip, dups):
    # dups with _BEStill confirmed at full size, on all three planes. Lazy: the
    # full-size difference of frames n and n+1 is computed only for a pair that
    # passed the quarter-size test
    if clip.format.sample_type == vs.FLOAT:
        limit = STILL_FULL / 255
    else:
        limit = STILL_FULL << max(0, clip.format.bits_per_sample - 8)
    diff = core.std.Expr([clip, _shift(clip, 1)], 'x y - abs')
    planes = [core.std.PlaneStats(diff, plane=p, prop='_BEP%d' % p)
              for p in range(clip.format.num_planes)]

    def check(n, f):
        out = f[0].copy()
        out.props['_BEStill'] = int(all(x.props['_BEP%dMax' % p] <= limit
                                        for p, x in enumerate(f[1:])))
        return out

    full = core.std.ModifyFrame(dups, [dups] + planes, check)

    def pick(n, f):
        return full if f.props['_BEStill'] else dups

    return core.std.FrameEval(dups, pick, prop_src=dups)


def _window(dups, cuts, hold):
    # The flags _run reads for frame n, as a prop_src list: dups of
    # n-hold .. n+hold-2, then cuts of n .. n+hold-2
    return ([_shift(dups, k) for k in range(-hold, hold - 1)]
            + [_shift(cuts, k) for k in range(hold - 1)])


def _split(f, hold):
    # the props of a _window list's frames, as (dups, cuts)
    props = [x.props for x in f]
    return props[:2 * hold - 1], props[2 * hold - 1:]


def _run(n, dups, cuts, hold, last):
    # The held drawing frame n is part of, as (p, q): frames p..q-1 show one
    # drawing, q the next. None when frame n starts a drawing, or the drawing is
    # held longer than ``hold`` frames (a deliberate hold), ends in a cut
    # (filling would morph one shot into the next) or at the end of the clip.
    # dups[k]: the flags of frame n-hold+k; cuts[k]: of frame n+k.
    def dup(k):
        return dups[hold + k]['_BEDup']

    back = 0
    while back < hold and n - back > 0 and dup(-back - 1):
        back += 1
    if back == 0 or back == hold:
        return None
    ahead = 0
    while back + ahead < hold and dup(ahead):
        ahead += 1
    p, q = n - back, n + ahead + 1
    if q - p > hold or q > last or cuts[ahead]['_BECut']:
        return None
    return p, q


def _hold_fill(clip, dups, cuts, hold, pairs):
    # Animation drawn on twos or threes repeats each drawing 2-3 frames; every
    # engine interpolates frame to frame, so at 2x it plays still, still, still,
    # jump. Replace frame p+k of a drawing held p..q-1 by the in-between of
    # drawings p and q at k/(q-p): the engine then interpolates smooth motion.
    # Frames that are not in such a hold (live action, motion on ones, long
    # holds, cuts) are passed on untouched. ``pairs(P, K)`` interpolates each
    # pair (P[2i], P[2i+1]) at j/K for j = 1..K-1 and returns {j: clip}.
    # A filled frame n reads source frames n-hold-2 .. n+hold+2.
    steps = {2: 2, 3: 6, 4: 12}[hold]  # lcm(2..hold): every k/(q-p) is j/steps
    last = clip.num_frames - 1
    window = _window(dups, cuts, hold)
    near = {k: _shift(clip, k) for k in range(-hold + 1, hold)}

    def end(i):
        def pick(n, f):
            r = _run(n, *_split(f, hold), hold, last)
            return near[r[i] - n] if r else clip
        return core.std.FrameEval(clip, pick, prop_src=window)

    between = pairs(core.std.Interleave([end(0), end(1)]), steps)

    def fill(n, f):
        r = _run(n, *_split(f, hold), hold, last)
        if r is None:
            return clip
        p, q = r
        return between[(n - p) * steps // (q - p)]

    return core.std.FrameEval(clip, fill, prop_src=window)


def _prepare(clip, cfg, threshold, pairs=None, still=False):
    # The clip an engine interpolates: held drawings filled in (hold_fill, when
    # the engine gives ``pairs``), and _SceneChangeNext on each frame that ends a
    # shot (threshold > 0) or, with still_skip, an identical pair, so the engine
    # repeats the frame instead of blending across the cut or computing a copy.
    # Returns (clip, marked). Hold fill needs cuts even with scene detection off.
    # One output frame between source frames n and n+1 then reads source frames
    # n-CUT_BACK .. n+CUT_AHEAD+2 (-4..+5), with hold fill n-hold-2 .. n+hold+3
    # where that is further (-5..+6 at hold 3); MVTools one more on each side
    # (measured). Before this, n..n+1 (MVTools n-1..n+2).
    sc = isinstance(threshold, (int, float)) and threshold > 0
    fill = bool(cfg.get('hold_fill')) and pairs is not None
    still = still and bool(cfg.get('still_skip'))
    if not (sc or fill or still):
        return clip, False
    # the analysis reads ahead of the engine's own frames through _ahead: near
    # the end in mpv, a frame past it would end playback (hold fill reads the
    # clip itself, but only inside a run the analysis found, never past the end)
    dups, cuts = _analyse(clip, float(threshold) if sc else DEFAULT_SC_THRESHOLD)
    # still pairs confirmed on the source frames, not the filled ones
    stills = _stills(_ahead(clip), dups) if still else dups
    hold = int(cfg.get('hold_max') or 3)
    hold = max(HOLD_RANGE[0], min(hold, HOLD_RANGE[1]))
    if fill:
        clip = _hold_fill(clip, dups, cuts, hold, pairs)
    if not (sc or still):
        return clip, False
    # A still pair with hold fill on: only inside a hold already longer than
    # ``hold`` (never filled), which needs no flags beyond frame n; asking
    # whether frame n+1 is filled would reach further ahead than the fill does
    head = [cuts] if sc else []
    held = [_shift(stills, k) for k in range(-hold + 1, 1)] if fill else [stills]

    def mark(n, f):
        change = sc and f[1].props['_BECut']
        flags = f[1 + len(head):]  # dups up to frame n
        if still and not change and flags[-1].props['_BEStill']:
            change = not fill or (n >= hold - 1 and all(x.props['_BEDup'] for x in flags))
        out = f[0].copy()
        out.props['_SceneChangeNext'] = int(bool(change))
        return out

    return core.std.ModifyFrame(clip, [clip] + head + held, mark), True


def _output_format(clip, cfg):
    # out_bits: the depth the copy is encoded with, so float output is written
    # at it once. Else the source's (12 stays 12), at least 10 for HDR
    bits = int(cfg.get('out_bits') or 0) or clip.format.bits_per_sample
    if cfg.get('hdr') and not cfg.get('out_bits'):
        bits = max(bits, 10)
    return core.query_video_format(vs.YUV, vs.INTEGER, bits,
                                   clip.format.subsampling_w, clip.format.subsampling_h)


def _dither(fmt, cfg):
    # Float to 10 bits shows no banding (and mpv dithers to the display itself):
    # no dither. 8 bits: ordered, unless the caller asks for another (offline
    # renders ask for error_diffusion, zimg's serial path at ~2x the cost).
    if fmt.bits_per_sample > 8:
        return 'none'
    name = cfg.get('dither')
    return name if name in ('none', 'ordered', 'random', 'error_diffusion') else 'ordered'


def _depth(clip, fmt, cfg):
    # the same picture at another depth: exact going up, dithered going down
    return core.resize.Point(clip, format=fmt.id, dither_type=_dither(fmt, cfg or {}))


def _passthrough(clip, interpolated, target, marked=False, cfg=None):
    # At an integer multiplier m every m-th output frame is a source frame: take
    # it from the source untouched (no YUV->RGB->YUV round trip, no dither) and
    # only the others from the engine. Evaluation is lazy, so the engine's output
    # frames at source positions are never requested. ``marked``: the slots after
    # a frame with _SceneChangeNext (a cut or a still pair) repeat that source
    # frame too, which is what the engine would give, minus the round trip.
    # Same format (a depth apart is converted) and length, or no change.
    ratio = target / Fraction(clip.fps_num, clip.fps_den) if clip.fps_num else None
    if ratio is None or ratio.denominator != 1 or ratio.numerator < 2:
        return interpolated
    a, b = clip.format, interpolated.format
    if a.id != b.id and (a.color_family, a.sample_type, a.subsampling_w, a.subsampling_h) == (
            b.color_family, b.sample_type, b.subsampling_w, b.subsampling_h):
        clip = _depth(clip, b, cfg)
    if clip.format.id != interpolated.format.id:
        return interpolated
    m = ratio.numerator
    slots = [core.std.SelectEvery(interpolated, m, i) for i in range(1, m)]
    if marked:
        def repeat(slot):
            def pick(n, f):
                return clip if f.props.get('_SceneChangeNext') else slot
            return core.std.FrameEval(slot, pick, prop_src=clip)
        slots = [repeat(s) for s in slots]
    out = core.std.Interleave([clip] + slots)
    if out.num_frames != interpolated.num_frames:
        return interpolated
    return out


def _rife(clip, cfg, props, target):
    _load('rife', 'librife.so')
    matrix = _matrix(cfg, clip, props)
    rng = _range(cfg, props)
    loc = _chromaloc(cfg, props)
    # uhd is read by RIFE v1-v3 models only; v4.x ignore it (SCOPE 5.3)
    opts = {'model_path': cfg['model_path'], 'gpu_thread': int(cfg.get('gpu_thread') or 4),
            'uhd': bool(cfg.get('uhd'))}
    if cfg.get('gpu_id') is not None:
        opts['gpu_id'] = int(cfg['gpu_id'])

    def pairs(pair_clip, steps):
        # Hold fill: a second RIFE at fixed steps of 1/steps between the pairs.
        # Not one instance for both: the single pass would ask RIFE for t = 1/12
        # or 5/6 across a whole drawing's motion, where it snaps to an end
        # (threes at 2x: step_cv 0.62 against 0.16 in two passes). Half the
        # threads: same speed, half the extra VRAM (720p: +0.8 GB, not +1.7)
        half = dict(opts, gpu_thread=max(1, opts['gpu_thread'] // 2))
        rgb = core.rife.RIFE(_to_rgb(pair_clip, vs.RGBS, matrix, rng, loc), factor_num=steps,
                             factor_den=1, sc=False, **half)
        out = _to_yuv(rgb, pair_clip.format, matrix, rng, loc, cfg)
        return {j: core.std.SelectEvery(out, 2 * steps, j) for j in range(1, steps)}

    clip, marked = _prepare(clip, cfg, cfg.get('sc_threshold'), pairs, still=True)
    rgb = core.rife.RIFE(_to_rgb(clip, vs.RGBS, matrix, rng, loc), fps_num=target.numerator,
                         fps_den=target.denominator, sc=marked, **opts)
    fmt = _output_format(clip, cfg)
    out = _to_yuv(rgb, fmt, matrix, rng, loc, cfg)
    return _passthrough(clip, out, target, marked, cfg)


def _fp16_model(network_path, target_network_path, fp16=False, bf16=False,
                input_format=0, output_format=0):
    # Replaces vsmlrt.convert_model (SCOPE §5.2, spike M0(l)): vsmlrt 3.23.2
    # retypes the outputs of RIFE's Cast nodes but not their 'to' attribute, and
    # TensorRT 11 rejects the result. Same conversion with the Cast nodes left out.
    import onnx
    from onnxconverter_common.float16 import convert_float_to_float16

    if bf16 or not fp16:
        raise vs.Error('ButterEye: only fp16 TensorRT engines are supported')
    model = onnx.load(network_path)
    keep = [n.name for n in model.graph.node if n.op_type == 'Cast']
    if _FP16.get('grid'):
        keep += _grid_nodes(model)
    if _FP16.get('warp'):
        keep += _warp_nodes(model)
    for p in model.metadata_props:  # a patched model names its own
        if p.key == _FP32_NODES:
            keep += [x for x in p.value.split(',') if x]
    model = convert_float_to_float16(model, keep_io_types=output_format != 1,
                                     node_block_list=keep)
    if _FP16.get('warp'):
        _fp32_links(model, set(keep))
    onnx.save(model, target_network_path)


#: 'grid': keep the arithmetic of sampling positions in full precision (DRBA).
#: 'warp': the same for RIFE's final warp, the one the picture is drawn with,
#: with no stop at half precision on the way (precise warp, docs/spikes/m0x.md)
_FP16 = {}
#: model metadata: nodes a patched model needs kept in full precision
_FP32_NODES = 'buttereye.fp32_nodes'
#: the network's own layers: where a walk back from a warp's positions ends
_GRID_STOP = frozenset(('Conv', 'ConvTranspose', 'DepthToSpace', 'Resize', 'Sigmoid',
                        'LeakyRelu', 'GridSample', 'Pad', 'Shape'))


def _grid_nodes(model):
    # GridSample and the nodes that work out where it reads, back to the
    # network's own layers. A half float holds 11 bits: a position in a frame
    # 1920 wide lands up to a pixel off, and the picture comes out torn
    # (measured against PyTorch at fp32: worst pixel 26 levels off, 12 with
    # these nodes kept; what is left is the flow itself at half precision)
    by_output = {o: n for n in model.graph.node for o in n.output}
    names, todo, seen = [], [], set()
    for n in model.graph.node:
        if n.op_type == 'GridSample':
            names.append(n.name)
            todo.append(n.input[1])
    while todo:
        n = by_output.get(todo.pop())
        if n is None or n.name in seen or n.op_type in _GRID_STOP:
            continue
        seen.add(n.name)
        names.append(n.name)
        todo.extend(n.input)
    return names


def _warp_nodes(model):
    # The final warp (the one the output picture is drawn with) and the nodes
    # that work out where it reads. The walk stops at a tensor the network
    # computed that other nodes read too: the flow sum the earlier warps and
    # the last block read stays in fp16 (keeping it cost 0.6 ms at 1080p and
    # scored the same). What does not depend on the picture is followed: the
    # base grid and the divisor, built from the frame size (spike M0(x)).
    g = model.graph
    by_output = {o: n for n in g.node for o in n.output}
    users = {}
    for n in g.node:
        for x in n.input:
            users[x] = users.get(x, 0) + 1
    data = {i.name for i in g.input}
    for n in g.node:  # in topological order, as ONNX keeps them
        if n.op_type != 'Shape' and any(x in data for x in n.input):
            data.update(n.output)
    names, todo, seen = [], [], set()
    for n in _final_warps(model, by_output):
        names.append(n.name)
        todo.append(n.input[1])
    while todo:
        x = todo.pop()
        n = by_output.get(x)
        if (n is None or n.name in seen or n.op_type in _GRID_STOP
                or (x in data and users.get(x, 0) > 1)):
            continue
        seen.add(n.name)
        names.append(n.name)
        todo.extend(n.input)
    return names


def _final_warps(model, by_output):
    # The GridSample the output picture is read from: back from the graph
    # output through the blend and the crop, never into the network
    found, todo, seen = [], [o.name for o in model.graph.output], set()
    while todo:
        n = by_output.get(todo.pop())
        if n is None or n.name in seen:
            continue
        seen.add(n.name)
        if n.op_type == 'GridSample':
            found.append(n)
        elif n.op_type == 'Pad' or n.op_type not in _GRID_STOP:
            todo.extend(x for x in n.input if x)
    if not found:
        raise vs.Error('ButterEye: unexpected RIFE graph (no final warp)')
    return found


def _fp32_links(model, keep):
    # convert_float_to_float16 casts a kept node's output to half precision
    # once and back to full precision for each kept user, wherever the output
    # has more than one user. In RIFE that is the base grid every warp adds
    # the flow to and the flow divisor: a half float near 1 is 1/2048 apart, so
    # the grid alone put the final warp up to 0.23 px off at 1920 wide (0.47 px
    # at 3840). Kept users read the full-precision output directly; users in
    # half precision keep their cast.
    from onnx import TensorProto

    g = model.graph
    by_output = {o: n for n in g.node for o in n.output}
    users = {}
    for n in g.node:
        for x in n.input:
            users.setdefault(x, []).append(n)

    def to(n):
        return next((a.i for a in n.attribute if a.name == 'to'), None)

    rename, drop = {}, set()
    for c in g.node:
        if c.op_type != 'Cast' or to(c) != TensorProto.FLOAT16:
            continue
        src = by_output.get(c.input[0])
        if src is None or src.name not in keep or src.op_type == 'Cast':
            continue
        for u in users.get(c.output[0], ()):
            if u.op_type == 'Cast' and to(u) == TensorProto.FLOAT:
                rename[u.output[0]] = c.input[0]
                drop.add(u.name)
    if any(o.name in rename for o in g.output):
        raise vs.Error('ButterEye: unexpected RIFE graph (output cast)')
    for n in g.node:
        for i, x in enumerate(n.input):
            if x in rename:
                n.input[i] = rename[x]
    gone = [n for n in g.node if n.name in drop]
    used = {x for n in g.node if n.name not in drop for x in n.input}
    used.update(o.name for o in g.output)
    gone += [n for n in g.node if n.op_type == 'Cast' and n.name not in drop
             and n.output[0] not in used and by_output.get(n.input[0]) is not None
             and to(n) == TensorProto.FLOAT16]
    for n in gone:
        g.node.remove(n)
    dead = {o for n in gone for o in n.output}
    infos = [v for v in g.value_info if v.name not in dead]
    del g.value_info[:]
    g.value_info.extend(infos)
    return len(drop)


# RIFE IFNet flow blocks (v4.x, vs-mlrt v2 export): down-resize factors and
# output-flow multipliers at scale 1, and the flow rescale for blocks 1-3
_FLOW_BLOCKS = (16.0, 8.0, 4.0, 2.0)
_FLOW_NEXT = (0.125, 0.25, 0.5)


def _scale_flow(model, k):
    # RIFE with its optical flow at k x the resolution, warping and blending at
    # full size (Practical-RIFE's 'scale'; spike M0(q)). vs-mlrt patches its v1
    # exports the same way and refuses v4.7+; the v2 export of v4.26 has the
    # same structure. Any constant that isn't exactly as expected stops here.
    # Live playback no longer asks for it (spike M0(x)); the benchmark does.
    from onnx.numpy_helper import from_array, to_array

    g = model.graph
    users = {}
    for n in g.node:
        for x in n.input:
            users[x] = users.get(x, 0) + 1
    const = {n.output[0]: n for n in g.node if n.op_type == 'Constant'}
    produced = {o: n for n in g.node for o in n.output}
    named = {n.name: n for n in g.node}

    def private(name):
        if name not in const or users.get(name) != 1:
            raise vs.Error('ButterEye: unexpected RIFE graph (%s)' % name)
        return const[name]

    def rewrite(cnode, fn):
        t = cnode.attribute[0].t
        t.CopyFrom(from_array(fn(to_array(t).copy()), t.name))

    for i, s in enumerate(_FLOW_BLOCKS):
        down, up = named.get('/block%d/Resize' % i), named.get('/block%d/Resize_1' % i)
        mul = named.get('/block%d/Mul' % i)
        if down is None or up is None or mul is None:
            raise vs.Error('ButterEye: unexpected RIFE graph (block %d)' % i)
        cd, cu = private(down.input[2]), private(up.input[2])
        cm = private(next(x for x in mul.input if x in const))
        if (list(to_array(cd.attribute[0].t)) != [1, 1, 1 / s, 1 / s]
                or list(to_array(cu.attribute[0].t)) != [1, 1, s, s]
                or float(to_array(cm.attribute[0].t)) != s):
            raise vs.Error('ButterEye: unexpected RIFE graph (block %d constants)' % i)
        rewrite(cd, lambda a: (a * [1, 1, k, k]).astype(a.dtype))
        rewrite(cu, lambda a: (a / [1, 1, k, k]).astype(a.dtype))
        rewrite(cm, lambda a: (a / k).astype(a.dtype))
    found = []
    for n in g.node:
        if n.op_type != 'Mul' or n.name.startswith('/block'):
            continue
        cs = [x for x in n.input if x in const]
        others = [x for x in n.input if x not in const]
        if len(cs) != 1 or len(others) != 1:
            continue
        v = to_array(const[cs[0]].attribute[0].t)
        src = produced.get(others[0])
        if (v.size == 1 and float(v) in _FLOW_NEXT and src is not None
                and (src.name == '/block0/Mul' or src.op_type == 'Add')):
            found.append((float(v), n))
    if sorted(v for v, _ in found) != sorted(_FLOW_NEXT):
        raise vs.Error('ButterEye: unexpected RIFE graph (flow rescale)')
    for _, n in found:
        rewrite(private(next(x for x in n.input if x in const)), lambda a: (a * k).astype(a.dtype))
    # The input is padded to a multiple of 64 so that the coarsest block's
    # picture (1/16, then its own two halvings) comes out whole. At k that
    # picture is k/16 of the frame: pad to 64/k (1080 lines -> 1152 at 0.5, not
    # 1088, which the first block returned 1152 lines for and failed to build)
    pad = _PAD_MULTIPLE / k
    if pad != int(pad):
        raise vs.Error('ButterEye: flow scale %g is not supported' % k)
    for c in _pad_multiples(g, const):
        rewrite(private(c.output[0]), lambda a: (a * 0 + int(pad)).astype(a.dtype))
    return model


#: what the RIFE export pads its input to (its own constants, checked)
_PAD_MULTIPLE = 64


def _pad_multiples(g, const):
    # The constants of the input padding, (m - h % m) % m for the height and
    # the width: Mod(Gather(Shape(input)), m), Sub(m, that), Mod(that, m)
    from onnx.numpy_helper import to_array

    prod = {o: n for n in g.node for o in n.output}
    users = {}
    for n in g.node:
        for x in n.input:
            users.setdefault(x, []).append(n)

    def made(name, op):
        n = prod.get(name)
        return n if n is not None and n.op_type == op else None

    def value(name):
        if name not in const:
            return None
        a = to_array(const[name].attribute[0].t)
        return a.reshape(-1)[0] if a.size == 1 else None

    def only(name, op):
        us = users.get(name, [])
        return us[0] if len(us) == 1 and us[0].op_type == op else None

    found = []
    for m1 in g.node:
        gather = made(m1.input[0], 'Gather') if m1.op_type == 'Mod' else None
        shape = made(gather.input[0], 'Shape') if gather is not None else None
        if shape is None or shape.input[0] != g.input[0].name:
            continue
        sub = only(m1.output[0], 'Sub')
        m2 = only(sub.output[0], 'Mod') if sub is not None else None
        if (m2 is None or list(sub.input[1:]) != [m1.output[0]]
                or m2.input[0] != sub.output[0]):
            raise vs.Error('ButterEye: unexpected RIFE graph (input pad)')
        names = (m1.input[1], sub.input[0], m2.input[1])
        if any(value(x) != _PAD_MULTIPLE for x in names):
            raise vs.Error('ButterEye: unexpected RIFE graph (input pad multiples)')
        found += [const[x] for x in names]
    if len(found) != 6:
        raise vs.Error('ButterEye: unexpected RIFE graph (input pad)')
    return found


def _flow_models(trt):
    # vs-mlrt reads models_path/rife_v2/<onnx>.onnx; at a flow scale other than 1
    # that is a patched copy kept with the engine (written when it is built)
    k = float(trt.get('flow_scale') or 1.0)
    if k == 1.0:
        return trt['models_dir']
    folder = os.path.join(trt['engine_dir'], 'models')
    dst = os.path.join(folder, 'rife_v2', trt['onnx'] + '.onnx')
    if not os.path.isfile(dst):
        if not trt.get('build'):
            raise vs.Error('ButterEye: the TensorRT engine for this size is not built yet')
        import onnx

        model = _scale_flow(onnx.load(os.path.join(trt['models_dir'], 'rife_v2',
                                                   trt['onnx'] + '.onnx')), k)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        onnx.save(model, dst + '.part')
        os.replace(dst + '.part', dst)
    return folder


def _drba(rgb, src, multi, marked, half, infer):
    # DistilDRBA (contrib/drba_export.py): a network for 2D animation that
    # reads three frames - the one before, the one the output is nearest to
    # and the one after - and a time, 1.0 at the middle frame, 0.5 halfway
    # back, 1.5 halfway on. What moves on every frame (pans, zooms) comes out
    # smooth; a drawing held on twos or threes keeps its own pace instead of
    # being bent between poses. Output frame n is at source time n / multi:
    # the middle frame m is the nearest source frame, the time 1 + n / multi - m.
    # ``src`` carries _SceneChangeNext when ``marked``: the network never sees
    # a frame from another shot, and the slots across a cut repeat a frame.
    num, den = multi.numerator, multi.denominator
    last = rgb.num_frames - 1
    length = min(int(rgb.num_frames * multi), 2 ** 31 - 1)
    before, after = _shift(rgb, -1), _shift(rgb, 1)
    if marked:
        def same_shot(other, flags):
            return core.std.FrameEval(
                rgb, lambda n, f: rgb if f.props.get('_SceneChangeNext') else other,
                prop_src=flags)
        before, after = same_shot(before, _shift(src, -1)), same_shot(after, src)

    def nearest(n):
        return (2 * n * den + num) // (2 * num)

    def middle(n):
        return min(nearest(n), last)

    def at(clip):
        blank = core.std.BlankClip(clip, length=length, keep=True)
        return core.std.FrameEval(blank, lambda n: clip[middle(n)])

    times = {}
    gray = core.std.BlankClip(rgb, format=vs.GRAYH if half else vs.GRAYS, length=length, keep=True)

    def time(n):
        t = 1 + Fraction(n * den, num) - middle(n)
        if t not in times:
            times[t] = core.std.BlankClip(gray, color=float(t), keep=True)
        return times[t]

    mid = at(rgb)
    out = infer([at(before), mid, at(after), core.std.FrameEval(gray, time)])
    # the source frame where the output falls on one, and at a cut the frame
    # of the shot the output's time is in (the flags of the frame to its left)
    left = at(_shift(rgb, -1))
    cut_before = at(_shift(src, -1)) if marked else None

    def pick(n, f=None):
        m = nearest(n)
        if n * den == m * num or m > last:  # on a source frame, or past the last
            return mid
        if n * den > m * num:  # after the middle frame: a cut right after it
            return mid if f is not None and f[0].props.get('_SceneChangeNext') else out
        return left if f is not None and f[1].props.get('_SceneChangeNext') else out

    if marked:
        res = core.std.FrameEval(out, pick, prop_src=[at(src), cut_before])
    else:
        res = core.std.FrameEval(out, pick)
    return core.std.AssumeFPS(res, fpsnum=src.fps_num * num, fpsden=src.fps_den * den)


def _rife_trt(clip, cfg, props, target):
    # vs-mlrt's vstrt (SCOPE §5.2). Engines are built out of process before
    # playback; inside mpv a missing engine fails fast instead of freezing the
    # player for minutes ('build' is set only for that out-of-process build).
    if sys.platform == 'darwin':
        # Ahead of the engine check below, which would otherwise blame a missing
        # engine for something no build can produce: there is no CUDA and no
        # TensorRT for macOS, and no Apple Silicon Mac has an NVIDIA GPU.
        raise vs.Error('ButterEye: TensorRT is not available on macOS')
    trt = cfg.get('trt') or {}
    engine_dir = trt['engine_dir']
    if not trt.get('build') and not os.path.isfile(os.path.join(engine_dir, 'ready.json')):
        raise vs.Error('ButterEye: the TensorRT engine for this size is not built yet')
    sys.dont_write_bytecode = True  # nothing is written next to vsmlrt.py
    # vsmlrt looks for a loaded plugin when it is imported: load vstrt first
    if not hasattr(core, 'trt') and os.name == 'nt':  # vs-mlrt's Windows build
        core.std.LoadPlugin(os.path.join(trt['vstrt_dir'], 'vstrt.dll'))
    if not hasattr(core, 'trt'):
        core.std.LoadPlugin(os.path.join(trt['vstrt_dir'], 'libvstrt.so'))
    if trt['vsmlrt_dir'] not in sys.path:
        sys.path.insert(0, trt['vsmlrt_dir'])
    # ButterEye's Python folder first: onnx needs the protobuf installed with it,
    # and Fedora's python3-protobuf (3.19) is too old for it (spike M0(l))
    for extra in reversed(trt.get('python_dirs') or ()):
        if extra not in sys.path:
            sys.path.insert(0, extra)
    import vsmlrt

    drba = str(trt['model']).startswith('drba')
    vsmlrt.trtexec_path = trt['trtexec']
    vsmlrt.models_path = trt['models_dir'] if drba else _flow_models(trt)
    vsmlrt.convert_model = _fp16_model
    # RIFE's final warp in fp32 (plain, cascade and hold fill share the engine).
    # An engine built without it lives in a folder of its own (EngineKey)
    _FP16['warp'] = not drba and bool(trt.get('precise_warp'))
    matrix = _matrix(cfg, clip, props)
    rng = _range(cfg, props)
    loc = _chromaloc(cfg, props)
    half = bool(trt.get('half_io'))
    streams = int(trt.get('streams') or 2)

    def backend(n):
        return vsmlrt.Backend.TRT(fp16=bool(trt.get('fp16')), num_streams=n,
                                  output_format=1 if half else 0, engine_folder=engine_dir,
                                  device_id=int(cfg.get('gpu_id') or 0))

    def pairs(pair_clip, steps):
        # Hold fill, as RIFE-ncnn does it (_rife): a second instance of the same
        # engine at fixed steps of 1/steps between the pairs. One instance for
        # every step (the time is an input of the model), on half the streams.
        k = steps - 1
        a = _to_rgb(core.std.SelectEvery(pair_clip, 2, 0), vs.RGBH if half else vs.RGBS,
                    matrix, rng, loc)
        b = _to_rgb(core.std.SelectEvery(pair_clip, 2, 1), vs.RGBH if half else vs.RGBS,
                    matrix, rng, loc)
        times = core.std.Interleave([
            core.std.BlankClip(a, format=vs.GRAYH if half else vs.GRAYS, color=j / steps, length=1)
            for j in range(1, steps)]).std.Loop(a.num_frames)
        rgb = vsmlrt.RIFEMerge(core.std.Interleave([a] * k), core.std.Interleave([b] * k), times,
                               model=vsmlrt.RIFEModel[trt['model']],
                               backend=backend(max(1, streams // 2)), _implementation=2)
        out = _to_yuv(rgb, pair_clip.format, matrix, rng, loc, cfg)
        return {j: core.std.SelectEvery(out, k, j - 1) for j in range(1, steps)}

    multi = target / Fraction(clip.fps_num, clip.fps_den)
    if drba:
        # cuts only: DRBA reads held drawings itself and keeps them as drawn
        clip, marked = _prepare(clip, cfg, cfg.get('sc_threshold'))
        rgb = _to_rgb(clip, vs.RGBH if half else vs.RGBS, matrix, rng, loc)
        onnx_path = os.path.join(trt['models_dir'], 'drba', trt['onnx'] + '.onnx')
        _FP16['grid'] = True
        rgb = _drba(rgb, clip, multi, marked, half,
                    lambda clips: vsmlrt.inference(clips, onnx_path, backend=backend(streams)))
        fmt = _output_format(clip, cfg)
        out = _to_yuv(rgb, fmt, matrix, rng, loc, cfg)
        return _passthrough(clip, out, target, marked, cfg)
    # cuts and hold fill: vsmlrt reads _SceneChangeNext; no still skip here
    clip, marked = _prepare(clip, cfg, cfg.get('sc_threshold'), pairs)
    rgb = _to_rgb(clip, vs.RGBH if half else vs.RGBS, matrix, rng, loc)
    backend = backend(streams)
    rgb = vsmlrt.RIFE(rgb, multi=int(multi) if multi.denominator == 1 else multi,
                      model=vsmlrt.RIFEModel[trt['model']], backend=backend,
                      video_player=True, _implementation=2)
    fmt = _output_format(clip, cfg)
    out = _to_yuv(rgb, fmt, matrix, rng, loc, cfg)
    return _passthrough(clip, out, target, marked, cfg)


def _mvtools(clip, cfg, target):
    _load('mv', 'mvtools.so')
    core.num_threads = min(core.num_threads, MV_THREADS_MAX)
    # pel 2 (half-pixel vectors) up to 1080p: at pel 1 a pan of 1 px per frame
    # comes out as exact repeats (judder) and 3 px as uneven steps. Above 1080p
    # pel 1, where a pixel is small and pel 2 costs ~1.35x the CPU. Offline
    # renders ask for 2 (mv_pel)
    pel = cfg.get('mv_pel')
    if pel not in (1, 2, 4):
        pel = 1 if clip.width > 1920 or clip.height > 1080 else 2

    def vectors(c, retry=True):
        sup = core.mv.Super(c, pel=pel)
        # a wider search (searchparam 4, not 2), and a wider retry for blocks
        # that match badly (badsad): +0.05-0.17 dB on every clip measured, at
        # the same cost. Not for a held drawing's in-betweens: on flat shading
        # the retry finds false matches (motion steps 0.01 -> 0.16 uneven)
        # SATD for the match (dct 5) and a stronger pull towards the neighbours'
        # vectors (lambda 2000), 2026-12-10: worst areas 0.189 -> 0.210 on 169
        # real moments, 0.276 -> 0.303 on 99, whole-frame error 0.7-1.9 % lower,
        # a fade 0.68 -> 0.99; the same speed at 1080p, ~10 % slower in BlockFPS
        # at 4K (docs/spikes/m1b.md). Measured with the retry only
        search = dict(blksize=16, overlap=4, searchparam=4)
        if retry:
            search.update(badsad=1000, badrange=-24, dct=5)
            search['lambda'] = 2000
        return (sup, core.mv.Analyse(sup, isb=True, **search),
                core.mv.Analyse(sup, isb=False, **search))

    def pairs(pair_clip, steps):
        sup, bv, fv = vectors(pair_clip, retry=False)
        return {j: core.std.SelectEvery(core.mv.FlowInter(pair_clip, sup, bv, fv,
                                                          time=100.0 * j / steps), 2, 0)
                for j in range(1, steps)}

    # MVTools has its own scene detection, which blends across the cut: the
    # marks repeat the frame instead (integer multipliers), as the other engines do
    threshold = cfg.get('sc_threshold')
    if threshold is None:
        threshold = DEFAULT_SC_THRESHOLD
    clip, marked = _prepare(clip, cfg, threshold, pairs, still=True)
    sup, bv, fv = vectors(clip)
    # BlockFPS: ~2.2x faster in mpv with the same fidelity; blocks show only in very
    # fast motion, so live play uses it only when FlowFPS can't keep up (M0(p))
    fps = core.mv.BlockFPS if cfg.get('mv_mode') == 'block' else core.mv.FlowFPS
    out = fps(clip, sup, bv, fv, num=target.numerator, den=target.denominator)
    return _passthrough(clip, out, target, marked) if marked else out


def _mvgpu_input(clip, cfg):
    _load('mvgpu', 'libmvgpu.so')
    if clip.format.subsampling_w != 1 or clip.format.subsampling_h != 1:
        # mpv hands over what it decoded; 4:2:2 and 4:4:4 go to 4:2:0 here
        fmt = core.query_video_format(vs.YUV, vs.INTEGER, clip.format.bits_per_sample, 1, 1)
        loc = _chromaloc(cfg, None)
        clip = core.resize.Bicubic(clip, format=fmt.id, chromaloc_in_s=loc, chromaloc_s=loc)
    return clip


def _cascade(clip, cfg, mid, target):
    # RIFE made ``mid`` (twice the source rate); motion vectors make the rest.
    # Between two frames RIFE has already brought close together the block
    # search has a third or less of the motion to find, and the picture scores
    # like RIFE at the full multiplier at a fraction of its cost (docs/spikes/
    # m0u.md). A frame RIFE repeated at a cut or a still pair carries
    # _SceneChangeNext from the source frame it copies, so mvgpu repeats it too.
    clip = core.std.AssumeFPS(clip, fpsnum=mid.numerator, fpsden=mid.denominator)
    clip = _mvgpu_input(clip, cfg)
    opts = {}
    if cfg.get('cascade_gpu_id') is not None:
        opts['device'] = int(cfg['cascade_gpu_id'])
    return core.mvgpu.Interpolate(clip, fps_num=target.numerator, fps_den=target.denominator,
                                  **opts)


def _mvgpu(clip, cfg, target):
    # ButterEye's GPU block motion-vector engine (Vulkan, mvgpu/). It takes YUV
    # 4:2:0 at 8-16 bits as it comes (no RGB round trip) and returns source
    # frames untouched; a frame marked _SceneChangeNext is repeated instead of
    # interpolated across the cut, like RIFE.
    clip = _mvgpu_input(clip, cfg)
    opts = {}
    if cfg.get('gpu_id') is not None:
        opts['device'] = int(cfg['gpu_id'])

    def pairs(pair_clip, steps):
        out = core.mvgpu.Interpolate(pair_clip, fps_num=pair_clip.fps_num * steps,
                                     fps_den=pair_clip.fps_den, **opts)
        return {j: core.std.SelectEvery(out, 2 * steps, j) for j in range(1, steps)}

    clip, _ = _prepare(clip, cfg, cfg.get('sc_threshold'), pairs, still=True)
    return core.mvgpu.Interpolate(clip, fps_num=target.numerator, fps_den=target.denominator,
                                  **opts)


def _shrink(clip, cfg):
    # Smooth at a smaller size when the core asks for one (too demanding at the
    # source size); mpv scales the output to the window like any video.
    size = cfg.get('size')
    if not (isinstance(size, list) and len(size) == 2):
        return clip
    width, height = int(size[0]), int(size[1])
    if width <= 0 or height <= 0 or (width, height) == (clip.width, clip.height):
        return clip
    opts = {}
    if clip.format.color_family == vs.YUV:
        loc = _chromaloc(cfg, None)
        opts = {'chromaloc_in_s': loc, 'chromaloc_s': loc}
    return core.resize.Spline36(clip, width=width, height=height, **opts)


#: engines that run on the GPU, so znedi3 (CPU) anti-aliasing has the CPU to itself
GPU_ENGINES = ('rife-ncnn', 'rife-trt', 'mvgpu')
#: znedi3's cheapest useful network (8x6 neighbourhood, 32 neurons): it runs on
#: every source frame, twice, on the CPU
AA_NNEDI3 = {'nsize': 0, 'nns': 1, 'qual': 1}


def _aa(clip):
    # Anti-aliasing before smoothing (Profile.aa): stair-stepped edges (game
    # captures, cheap upscales) would otherwise be carried into every in-between
    # frame, where they crawl. znedi3 doubles the luma height, the clip is
    # transposed and doubled again, and Spline36 scales it back; field=1 keeps
    # the source rows at odd positions, half a doubled pixel off, which
    # src_left/src_top take back. Luma only: chroma is half size and aliasing
    # shows in luma. Without the znedi3 plugin (or its nnedi3_weights.bin) the
    # clip goes on as it is: AA is an extra, never a reason to stop smoothing.
    fmt = clip.format
    if fmt.color_family not in (vs.YUV, vs.GRAY) or fmt.sample_type != vs.INTEGER:
        return clip
    try:
        if not hasattr(core, 'znedi3'):
            _load('znedi3', 'libznedi3.so')
        y = core.std.ShufflePlanes(clip, 0, vs.GRAY) if fmt.color_family == vs.YUV else clip
        up = core.znedi3.nnedi3(y, field=1, dh=True, **AA_NNEDI3)
        up = core.std.Transpose(up)
        up = core.znedi3.nnedi3(up, field=1, dh=True, **AA_NNEDI3)
        up = core.std.Transpose(up)
        y = core.resize.Spline36(up, y.width, y.height, src_left=0.5, src_top=0.5)
    except (vs.Error, AttributeError):
        return clip
    if fmt.color_family == vs.GRAY:
        return y
    return core.std.ShufflePlanes([y, clip], [0, 1, 2], vs.YUV)


def _repeat(clip, target):
    # ``clip`` at ``target`` fps by repeating frames, as mpv shows it unsmoothed:
    # output frame n is source frame floor(n * src / target). An integer
    # multiplier interleaves the clip with itself; any other is picked per frame
    # (a 2x Interleave of mpv's placeholder length still fits a frame count, a
    # 1001x one for 23.976 -> 60 would not)
    ratio = target / Fraction(clip.fps_num, clip.fps_den)
    if ratio.denominator == 1:
        return core.std.Interleave([clip] * ratio.numerator) if ratio.numerator > 1 else clip
    p, q = ratio.numerator, ratio.denominator
    base = core.std.BlankClip(clip, length=min(clip.num_frames * p // q, 2 ** 31 - 1),
                              fpsnum=target.numerator, fpsden=target.denominator)

    def pick(n):
        return _shift(clip, n * q // p - n)

    return core.std.FrameEval(base, pick)


def _compare(clip, out, target, cfg):
    # A/B view (compare="split"): the source as it plays unsmoothed on the left
    # half, the smoothed picture on the right, from the same position in the
    # film, so the seam shows what interpolation adds. Crops are whole chroma
    # samples (even for 4:2:0). The right half is still computed at full width.
    if target <= Fraction(clip.fps_num, clip.fps_den):
        return out
    left = _repeat(clip, target)
    if left.format.id != out.format.id:
        loc = _chromaloc(cfg, None)
        left = core.resize.Spline36(left, format=out.format.id, chromaloc_in_s=loc,
                                    chromaloc_s=loc)
    n = min(left.num_frames, out.num_frames)
    left, out = left[:n], out[:n]
    step = 1 << out.format.subsampling_w
    half = out.width // 2 // step * step
    if half <= 0 or half >= out.width or left.width != out.width or left.height != out.height:
        return out
    stack = core.std.StackHorizontal([
        core.std.CropAbs(left, width=half, height=out.height, left=0, top=0),
        core.std.CropAbs(out, width=out.width - half, height=out.height, left=half, top=0),
    ])
    # the smoothed frame's properties (StackHorizontal keeps the first clip's)
    return core.std.CopyFrameProps(stack, out) if hasattr(core.std, 'CopyFrameProps') else stack


def build():
    cfg = _settings()
    clip, props = _source(cfg)
    # settled once for every conversion, and stamped on the frames: zimg takes
    # a frame's _ChromaLocation over a chromaloc_in_s argument
    cfg['chromaloc'] = _chromaloc(cfg, props)
    clip = core.std.SetFrameProps(clip, _ChromaLocation=CHROMA_LOCS.index(cfg['chromaloc']))
    clip = _shrink(clip, cfg)
    plain = clip  # what the A/B view shows unsmoothed
    target = _rate(cfg.get('target_fps'))
    backend = cfg.get('backend')
    # a cascade: the RIFE engine runs to ``cascade_fps``, mvgpu from there
    final = None
    if cfg.get('cascade_fps') and backend in ('rife-ncnn', 'rife-trt'):
        mid = _rate(cfg.get('cascade_fps'))
        if Fraction(clip.fps_num, clip.fps_den) < mid < target:
            final, target = target, mid
    if cfg.get('aa') and backend in GPU_ENGINES:
        clip = _aa(clip)
    if backend == 'rife-ncnn':
        out = _rife(clip, cfg, props, target)
    elif backend == 'rife-trt':
        out = _rife_trt(clip, cfg, props, target)
    elif backend == 'mvtools':
        out = _mvtools(clip, cfg, target)
    elif backend == 'mvgpu':
        out = _mvgpu(clip, cfg, target)
    else:
        raise vs.Error('ButterEye: unknown backend')
    if final is not None:
        out, target = _cascade(out, cfg, target, final), final
    if cfg.get('compare') == 'split':
        out = _compare(plain, out, target, cfg)
    out = core.std.AssumeFPS(out, fpsnum=target.numerator, fpsden=target.denominator)
    bits = int(cfg.get('out_bits') or 0)
    if bits and out.format.sample_type == vs.INTEGER and out.format.bits_per_sample != bits:
        # MVTools and mvgpu work at the source's depth: a copy encoded shallower
        # is reduced here with the chosen dither, not by the encoder's scaler
        out = _depth(out, core.query_video_format(out.format.color_family, vs.INTEGER, bits,
                                                  out.format.subsampling_w,
                                                  out.format.subsampling_h), cfg)
    # MVTools reads frames 0 and 1 while the graph is built, before mpv can serve
    # any: mpv hands over black ones, and every filter between the source and
    # MVTools (the analysis, hold fill, Super) would keep what it made of them,
    # half a second of black output at each start. Built: forget all of it
    core.clear_cache()
    return out


build().set_output()
