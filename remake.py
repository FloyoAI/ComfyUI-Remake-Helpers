"""Five helpers that let one workflow run a masked Viggle Remake on a stretch of a film, start to finish.

Remake Plan     first and last film frame -> the numbers the rest of the graph needs (clip length, seconds, kept ends)
Remake Windows  a stretch of any length -> overlapping windows one Remake can do, as a plan for a loop
Remake Window   the plan and a loop index -> that window's numbers
Remake Pins     the edited frames that worked -> ref_1..ref_4, their pin positions, and the prompt with the times filled in
Remake Paste    the redrawn clip -> back into the full film, through the mask, with soft edges and eased ends"""
import json
import math

import torch

from .util import _blur, _fit, _look_for, _looks

FPS = 24
PER_WINDOW = ("INT", {"default": 0, "min": 0, "max": 3, "tooltip": "Edited frames per window. 0: by length, 2 or 3. 1: only the one just after the redraw starts."})


def _tc(frame):
    return f"{frame // FPS // 60:02d}:{frame // FPS % 60:02d}.{int(frame % FPS / FPS * 1000):03d}"


def _join(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


class RemakePlan:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "first_frame": ("INT", {"default": 0, "min": 0, "max": 1000000, "tooltip": "First film frame of the stretch to redraw (first frame of the film is 0)."}),
            "last_frame": ("INT", {"default": 293, "min": 0, "max": 1000000, "tooltip": "Last film frame of the stretch. The length must be 17n+5 frames, from 90 to 345."}),
            "keep_start": ("INT", {"default": 12, "min": 0, "max": 340, "tooltip": "At least this many frames at the start of the stretch are left as they are (rounded up to whole blocks of 17)."}),
            "keep_end": ("INT", {"default": 20, "min": 0, "max": 340, "tooltip": "At least this many frames at the end of the stretch are left as they are (rounded to a block edge)."}),
            "pin_seconds": ("FLOAT", {"default": 6.5, "min": 1.0, "max": 30.0, "step": 0.5, "tooltip": "One edited frame about every this many seconds of the redrawn part: at least 2, at most 3."}),
            "release": ("INT", {"default": 15, "min": 0, "max": 100, "tooltip": "Frames before the kept end over which the changed look lets go. No edited frame is placed there."}),
        }, "optional": {
            "longest": ("INT", {"default": 294, "min": 90, "max": 345, "step": 17, "tooltip": "Longest window allowed, in frames. 294 is the longest that has worked; 345 came back with the patch left grey."}),
            "pins_per_window": PER_WINDOW,
        }}

    RETURN_TYPES = ("INT", "INT", "INT", "FLOAT", "FLOAT", "INT", "INT", "INT", "STRING", "INT")
    RETURN_NAMES = ("first_frame", "last_frame", "frames", "start_seconds", "seconds", "keep_head", "keep_from", "frames_less_1", "pin_frames", "handback_frame")
    FUNCTION = "run"
    CATEGORY = "video/remake"
    DESCRIPTION = "Turns the first and last film frame of a stretch into the numbers a masked Viggle Remake needs."

    def run(self, first_frame, last_frame, keep_start, keep_end, pin_seconds=6.5, release=15, longest=294, pins_per_window=0):
        return _window(first_frame, last_frame, keep_start, keep_end, pin_seconds, release, longest, count=pins_per_window)


def _window(first_frame, last_frame, keep_start, keep_end, pin_seconds, release, longest, name="Remake Plan", count=0):
    n = last_frame - first_frame + 1
    if n < 90 or n > 345 or (n - 5) % 17:
        ok = [first_frame + 17 * k + 4 for k in range(5, 21)]
        near = min(ok, key=lambda x: abs(x - last_frame))
        raise ValueError(f"{name}: frames {first_frame} to {last_frame} is {n} frames. The length must be 17n+5, from 90 to 345. Nearest last_frame that fits: {near}")
    if n > longest:
        raise ValueError(f"{name}: {n} frames is longer than one window may be ({longest}). A window of 345 frames came back with the patch left grey; "
                         f"use Remake Windows for a longer stretch, or raise 'longest' to try anyway.")
    head = -(-keep_start // 17) * 17
    tail = (n - keep_end) // 17 * 17
    if head >= tail:
        raise ValueError(f"{name}: nothing left to redraw between the kept start ({head} frames) and the kept end (from frame {tail})")
    # which film frames to edit: the first half a second into the redrawn part, the last about seven tenths through it,
    # the rest evenly between (the layouts that held the look from end to end when tried by hand)
    span = max(1, tail - release - head)
    k = min(3, count) if count else min(3, max(2, math.ceil(span / FPS / pin_seconds)))
    a, b = head + min(13, span // 4), head + round(span * 0.717)
    pins = sorted({first_frame + round(a + (b - a) * i / max(1, k - 1)) for i in range(k)})
    return first_frame, last_frame, n, first_frame / FPS, n / FPS, head, tail, n - 1, ", ".join(str(x) for x in pins), first_frame + tail - 1


class RemakeWindows:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "start_frame": ("INT", {"default": 0, "min": 0, "max": 1000000, "tooltip": "Film frame where the change begins."}),
            "end_frame": ("INT", {"default": 240, "min": 0, "max": 1000000, "tooltip": "Film frame where the film's own picture takes over again."}),
            "film": ("IMAGE", {"tooltip": "Every frame of the film (only counted here)."}),
            "longest": ("INT", {"default": 294, "min": 90, "max": 345, "step": 17, "tooltip": "Longest single window, in frames (17n+5). 294 is the longest that has worked."}),
            "keep_start": ("INT", {"default": 12, "min": 0, "max": 340}),
            "keep_end": ("INT", {"default": 20, "min": 0, "max": 340}),
            "pin_seconds": ("FLOAT", {"default": 6.5, "min": 1.0, "max": 30.0, "step": 0.5, "tooltip": "One edited frame about every this many seconds of each window's redrawn part: at least 2, at most 3."}),
            "release": ("INT", {"default": 15, "min": 0, "max": 100}),
        }, "optional": {
            "pins_per_window": PER_WINDOW,
        }}

    RETURN_TYPES = ("INT", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("windows", "plan", "pin_frames", "report")
    FUNCTION = "run"
    CATEGORY = "video/remake"
    DESCRIPTION = ("Cuts a stretch of any length into windows a masked Viggle Remake can do. Each window after the first starts inside the part the one before "
                   "it has already redrawn, so the changed look carries across. Returns how many windows, the plan (for Remake Window inside a loop) and every frame to edit.")

    def run(self, start_frame, end_frame, film, longest, keep_start, keep_end, pin_seconds, release, pins_per_window=0):
        total = film.shape[0]
        head = -(-keep_start // 17) * 17
        if (longest - 5) % 17:
            raise ValueError(f"Remake Windows: longest must be 17n+5, got {longest}")
        kf_max = (longest - keep_end) // 17 * 17
        stride = kf_max - release - head - 2          # the next window's kept start lies where this one is still fully changed
        if kf_max < 68 or stride < 17:                 # otherwise the loop below never ends, or cuts one paid window per few frames
            raise ValueError(f"Remake Windows: keep_start {keep_start}, keep_end {keep_end} and release {release} leave too little of a {longest}-frame window "
                             f"to redraw: each window would move on by {stride} frames, and it must be at least 17. Lower them, or raise longest.")
        if end_frame - start_frame + 1 < 51:
            raise ValueError("Remake Windows: the stretch is shorter than the shortest window can redraw (51 frames, about 2 seconds)")
        if end_frame >= total:
            raise ValueError(f"Remake Windows: end_frame {end_frame} is past the film's last frame, {total - 1}")
        first, wins = max(0, start_frame - head), []
        while True:
            need = end_frame - first + 1
            if need <= kf_max:
                kf = max(68, -(-need // 17) * 17)
                n = max(90, 17 * -(-(kf + keep_end - 5) // 17) + 5)
                wins.append((first, first + n - 1))
                break
            wins.append((first, first + longest - 1))
            first = min(first + stride, end_frame - 67)
        last = max(b for _, b in wins)
        if last >= total:
            raise ValueError(f"Remake Windows: the windows need film up to frame {last}, but the film ends at {total - 1}. Latest end_frame that fits: about {end_frame - (last - total + 1)}")
        plan, pins, lines = [], [], []
        for a, b in wins:
            w = _window(a, b, keep_start, keep_end, pin_seconds, release, longest, "Remake Windows", pins_per_window)
            plan.append(list(w)); pins += [int(x) for x in w[8].split(",")]
        for k, w in enumerate(plan):   # a window that another one follows ends on that one's first edited frame, not on the film's own face
            nxt = min(int(x) for x in plan[k + 1][8].split(",")) if k + 1 < len(plan) else -1
            w.append(nxt if w[0] + w[5] <= nxt < w[0] + w[6] else -1)
            lines.append(f"window {k + 1}: film frames {w[0]} to {w[1]}, redrawn {w[0] + w[5]} to {w[9]} ({(w[0] + w[5]) / FPS:.1f} to {w[9] / FPS:.1f} s), edited frames {w[8]}"
                         + (f", ends on edited frame {w[10]}" if w[10] >= 0 else ", ends on the film's own frame"))
        report = "\n".join(lines)
        print("[Remake Windows]\n" + report, flush=True)
        return len(plan), json.dumps(plan), ", ".join(str(x) for x in sorted(set(pins))), report


class RemakeWindow:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "plan": ("STRING", {"forceInput": True, "tooltip": "plan of Remake Windows."}),
            "index": ("INT", {"default": 0, "min": 0, "max": 1000, "forceInput": True, "tooltip": "Which window: iteration_index of Start Loop."}),
        }}

    RETURN_TYPES = ("INT", "INT", "INT", "FLOAT", "FLOAT", "INT", "INT", "INT", "INT", "INT")
    RETURN_NAMES = ("first_frame", "last_frame", "frames", "start_seconds", "seconds", "keep_head", "keep_from", "frames_less_1", "handback_frame", "end_pin")
    FUNCTION = "run"
    CATEGORY = "video/remake"
    DESCRIPTION = "One window's numbers out of the plan of Remake Windows, for use inside a loop."

    def run(self, plan, index):
        # ComfyUI checks min/max only on typed-in values, not linked ones, so a negative index would quietly pick a window from the end
        try:
            plan = json.loads(plan)
            if not isinstance(plan, list) or not 0 <= index < len(plan) or not isinstance(plan[index], list):
                raise IndexError(f"index {index}, plan of {len(plan) if isinstance(plan, list) else 0} window(s)")
            w = plan[index]
            return (*(int(w[k]) for k in (0, 1, 2)), float(w[3]), float(w[4]), *(int(w[k]) for k in (5, 6, 7, 9)), int(w[10]) if len(w) > 10 else -1)
        except (ValueError, TypeError, IndexError, OverflowError) as e:
            raise ValueError(f"Remake Window: no window {index} in this plan ({e}). Connect plan from Remake Windows and index from the loop's iteration_index.") from None


class RemakePins:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": ("IMAGE", {"tooltip": "The edited frames that worked, one picture per frame."}),
                "numbers": ("STRING", {"forceInput": True, "tooltip": "Their film frame numbers, in the same order, e.g. 126, 285."}),
                "prompt": ("STRING", {"default": "", "multiline": True, "tooltip":
                           "The Remake prompt. Filled in: {pictures} {times} for the edited frames, {end_picture} {end_time}, {t_on} {t_hold} {t_join}. "
                           "{{each: ... {picture} ... {time} ... {look} ...}} is repeated once per edited frame ({look} needs looks connected). {{if_last: ...}} is kept only when the film takes over after this window, {{if_more: ...}} only when another window follows."}),
                "first_frame": ("INT", {"default": 0, "min": 0, "max": 1000000, "forceInput": True}),
                "frames": ("INT", {"default": 124, "min": 90, "max": 345, "forceInput": True}),
                "keep_head": ("INT", {"default": 17, "min": 0, "max": 345, "forceInput": True}),
                "keep_from": ("INT", {"default": 255, "min": 0, "max": 345, "forceInput": True}),
                "release": ("INT", {"default": 15, "min": 0, "max": 100, "tooltip": "{t_hold} is this many frames before the kept end: where the changed look starts to let go."}),
            },
            "optional": {
                "end_image": ("IMAGE", {"tooltip": "Optional: the untouched film frame at handback_frame (the last redrawn frame). Pinned there, so the redraw arrives at the film's own face and light exactly where the film takes over."}),
                "end_pin": ("INT", {"default": -1, "min": -1, "max": 1000000, "forceInput": True, "tooltip":
                            "end_pin of Remake Window. When another window follows this one, it is that window's first edited frame: it is pinned as this window's last picture, "
                            "in place of end_image, so the changed look is held across the join. -1: no window follows."}),
                "looks": ("STRING", {"forceInput": True, "tooltip": "Optional: looks that change over the film, one line each: \"<film frame number>: <look>\". "
                          "Fills {look} inside {{each: ...}}, and {first_look} and {last_look} anywhere."}),
            },
        }

    RETURN_TYPES = ("IMAGE", "IMAGE", "IMAGE", "IMAGE", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("ref_1", "ref_2", "ref_3", "ref_4", "pins", "prompt", "report")
    FUNCTION = "run"
    CATEGORY = "video/remake"
    DESCRIPTION = "Hands the edited frames to Viggle Remake Conditioning as pinned pictures, however many of them worked, and fills the times into the prompt."

    def run(self, images, numbers, prompt, first_frame, frames, keep_head, keep_from, release, end_image=None, end_pin=-1, looks=None):
        try:
            nums = [int(x) for x in numbers.replace(",", " ").split()]
        except ValueError:
            raise ValueError(f"Remake Pins: numbers must be film frame numbers separated by commas, e.g. 126, 285; got {numbers[:80]!r}") from None
        if len(nums) != images.shape[0]:
            raise ValueError(f"Remake Pins: {len(nums)} numbers for {images.shape[0]} pictures")
        more = end_pin is not None and end_pin >= 0          # another window follows: stay changed to the end, and end on its first edited frame
        if more:
            end_image = None
        carried = more and end_pin in nums and keep_head <= end_pin - first_frame < keep_from
        pairs = sorted((n - first_frame, i) for i, n in enumerate(nums)
                       if keep_head <= n - first_frame < max(keep_head + 1, keep_from - release) or (carried and n == end_pin))
        room = 4 - (1 if end_image is not None else 0)
        dropped = len(nums) - len(pairs)
        if len(pairs) > room:          # Remake takes four pictures: keep ones spread over the stretch
            keep = sorted({round(k * (len(pairs) - 1) / (room - 1)) for k in range(room)}) if room > 1 else [0]
            pairs = [pairs[k] for k in keep]
        refs = [images[i:i + 1] for _, i in pairs]
        pins = [p for p, _ in pairs]
        edited = len(refs)
        if end_image is not None:
            refs.append(end_image[:1])
            pins.append(max(0, keep_from - 1))
        if not refs:
            raise ValueError("Remake Pins: no picture to pin")
        pics = [f"<Picture {k + 1}>" for k in range(edited)]
        times = [_tc(p) for p in pins[:edited]]
        if looks is not None:
            table = _looks(looks)
            said = [_look_for(table, first_frame + p, "Remake Pins") for p in pins[:edited]]
        else:
            said = [""] * edited

        for word, keep in (("{{if_last:", not more), ("{{if_more:", more)):          # text for a window the film follows / one another window follows
            while True:
                a = prompt.find(word)
                b = prompt.find("}}", a)
                if a < 0 or b < 0:
                    break
                prompt = prompt[:a] + (prompt[a + len(word):b].strip() if keep else "\x00") + prompt[b + 2:]
        prompt = "\n".join(x.replace("\x00 ", "").replace("\x00", "") for x in prompt.split("\n") if "\x00" not in x or x.replace("\x00", "").strip())
        out, pos = "", 0
        while True:                    # {{each: ...}} once per edited frame; one per line when it stands alone on a line
            a = prompt.find("{{each:", pos)
            b = prompt.find("}}", a)
            if a < 0 or b < 0:
                break
            body = prompt[a + 7:b].strip()
            alone = prompt[:a].rsplit("\n", 1)[-1].strip() == "" and prompt[b + 2:].split("\n", 1)[0].strip() == ""
            out += prompt[pos:a] + ("\n" if alone else " ").join(body.replace("{picture}", p).replace("{time}", t).replace("{look}", w) for p, t, w in zip(pics, times, said))
            pos = b + 2
        out += prompt[pos:]
        fill = {"{pictures}": _join(pics), "{times}": _join(times), "{end_picture}": f"<Picture {edited + 1}>" if end_image is not None else "",
                "{end_time}": _tc(max(0, keep_from - 1)), "{t_on}": _tc(keep_head), "{t_hold}": _tc(keep_from if more else max(keep_head, keep_from - release)), "{t_join}": _tc(keep_from),
                "{first_look}": said[0] if said else "", "{last_look}": said[-1] if said else ""}
        for k, v in fill.items():
            out = out.replace(k, v)
        report = f"{edited} edited frame(s) pinned at {', '.join(str(p) for p in pins[:edited]) or '-'}" + (f", film's own frame pinned at the hand-back, {max(0, keep_from - 1)}" if end_image is not None else "") \
                 + (f"; the last is the next window's first edited frame, so the look holds across the join" if carried else "; the next window's first edited frame is missing, so this window has no end picture" if more else "") \
                 + (f"; {dropped} outside this window's redrawn part left out" if dropped else "") + (f"; {len(nums) - dropped - edited} left out (four pictures at most)" if len(nums) - dropped > edited else "")
        print("[Remake Pins] " + report, flush=True)
        refs += [None] * (4 - len(refs))
        return (*refs, ", ".join(str(p) for p in pins), out, report)


def _not_color(img, rgb, similarity, blend):
    """1 where the picture is NOT the colour (ffmpeg's chromakey, same numbers): [N,H,W,3] -> [N,1,H,W]"""
    r, g, b = img[..., 0] * 255, img[..., 1] * 255, img[..., 2] * 255
    u = 128 + (-0.168736 * r - 0.331264 * g + 0.5 * b) * 224 / 255
    v = 128 + (0.5 * r - 0.418688 * g - 0.081312 * b) * 224 / 255
    kr, kg, kb = rgb
    ku = 128 - 0.16874 * kr - 0.33126 * kg + 0.5 * kb
    kv = 128 + 0.5 * kr - 0.41869 * kg - 0.08131 * kb
    d = torch.sqrt(((u - ku) ** 2 + (v - kv) ** 2) / (255.0 * 255.0 * 2.0))[:, None]
    d = torch.nn.functional.avg_pool2d(torch.nn.functional.pad(d, (1, 1, 1, 1), mode="replicate"), 3, 1)
    return ((d - similarity) / blend).clamp(0, 1) if blend > 1e-4 else (d > similarity).float()


class RemakePaste:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "film": ("IMAGE", {"tooltip": "Every frame of the film."}),
            "new": ("IMAGE", {"tooltip": "The redrawn stretch, any size."}),
            "mask": ("MASK", {"tooltip": "Where the redrawn stretch replaces the film, one per frame of the stretch, any size."}),
            "first_frame": ("INT", {"default": 0, "min": 0, "max": 1000000, "forceInput": True}),
            "keep_head": ("INT", {"default": 17, "min": 0, "max": 345, "forceInput": True}),
            "keep_from": ("INT", {"default": 255, "min": 0, "max": 345, "forceInput": True}),
            "shrink": ("INT", {"default": 0, "min": 0, "max": 256, "tooltip": "Pull the mask edge in by this many film pixels before pasting, so the band just inside the mask (often hair) stays the film's own."}),
            "soften": ("FLOAT", {"default": 4.0, "min": 0.0, "max": 64.0, "step": 0.5, "tooltip": "Softness of the mask edge, in film pixels."}),
            "ease_in": ("INT", {"default": 6, "min": 0, "max": 48, "tooltip": "Frames over which the new picture comes in after the kept start."}),
            "ease_out": ("INT", {"default": 8, "min": 0, "max": 48, "tooltip": "Frames over which it goes out before the kept end."}),
            "protect_color": ("STRING", {"default": "008737", "tooltip": "Film pixels of this colour (hex) are never replaced, e.g. a green screen. Empty: none."}),
            "protect_range": ("FLOAT", {"default": 0.13, "min": 0.01, "max": 1.0, "step": 0.01, "tooltip": "How close to the colour counts as the colour."}),
        }, "optional": {
            "refuse_grey": ("BOOLEAN", {"default": True, "tooltip": "Stop with an error when the redraw left the patch flat grey on many frames, instead of pasting grey into the film."}),
            "match_color": ("BOOLEAN", {"default": False, "tooltip": "Bring the new picture's brightness and colour inside the mask to the film's, frame by frame, so nothing shifts where the film takes over again."}),
            "match_light": ("BOOLEAN", {"default": False, "tooltip": "Pull the broad light and colour of the new picture inside the mask back to the film's, frame by frame, and keep the new picture's detail (the expression). Removes a tint or a haze the redraw left on part of the face."}),
            "skip_flat": ("BOOLEAN", {"default": True, "tooltip": "On the few frames where the redraw left the patch flat grey, keep the film's own picture there, eased in and out, instead of pasting grey."}),
        }}

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("film",)
    FUNCTION = "run"
    CATEGORY = "video/remake"
    DESCRIPTION = "Puts a redrawn stretch back into the full film through its mask, with a soft edge and eased ends. Everything else in the film is untouched."

    def run(self, film, new, mask, first_frame, keep_head, keep_from, soften, ease_in, ease_out, protect_color, protect_range, shrink=0, match_color=False, refuse_grey=True, skip_flat=True, match_light=False):
        n, h, w = new.shape[0], film.shape[1], film.shape[2]
        if first_frame < 0:            # linked values skip ComfyUI's min check; a negative start would paste into the end of the film
            raise ValueError(f"Remake Paste: first_frame is {first_frame}; it must be 0 or more")
        if first_frame + n > film.shape[0]:
            raise ValueError(f"Remake Paste: the stretch ({first_frame} + {n} frames) runs past the film's {film.shape[0]} frames")
        if mask.shape[0] != n:
            raise ValueError(f"Remake Paste: {mask.shape[0]} mask frames for {n} new frames")
        c = protect_color.strip().lstrip("#")
        if c and (len(c) != 6 or any(x not in "0123456789abcdefABCDEF" for x in c)):          # a typo must not silently turn the protection off
            raise ValueError(f"Remake Paste: protect_color must be a 6-digit hex colour such as 008737, or empty for none; got {protect_color!r}")
        rgb = tuple(int(c[k:k + 2], 16) for k in (0, 2, 4)) if c else None
        out = film[..., :3].to("cpu", copy=True)                         # the film may arrive on the GPU; every other picture here is on the CPU
        k = shrink + 1                                                   # one pixel in from the edge, plus `shrink`
        weights, fix, grey, redrawn, flat = [], torch.zeros(n, 3), 0, 0, torch.zeros(n)
        for i in range(n):             # where the new picture goes, and how far its colour is from the film's there
            old = film[first_frame + i:first_frame + i + 1, ..., :3].float().cpu()
            m = torch.nn.functional.interpolate(mask[i:i + 1, None].float().cpu(), size=(h, w), mode="bilinear", align_corners=False)
            m = -torch.nn.functional.max_pool2d(-m, (1, 2 * k + 1), 1, (0, k))
            m = -torch.nn.functional.max_pool2d(-m, (2 * k + 1, 1), 1, (k, 0))
            if soften > 0:
                m = _blur(m, soften)
            if rgb:
                m = m * _blur(_not_color(old, rgb, protect_range, 0.05), 0.8)
            m = m.clamp(0, 1)[0, 0]
            weights.append(m.half())
            sel = m[::3, ::3] > 0.5
            if int(sel.sum()) >= 50 and keep_head <= i < keep_from and (match_color or refuse_grey or skip_flat):
                b = _fit(new[i:i + 1, ..., :3].float().cpu(), h, w)[0, ::3, ::3]
                redrawn += 1
                part = float(((b[sel] - 0.5).abs().max(-1).values < 0.05).float().mean())          # how much of the patch is still the grey it was given
                grey += part > 0.5
                flat[i] = float(part > 0.25)
                if match_color:
                    fix[i] = fix[i - 1] if flat[i] and i else old[0, ::3, ::3][sel].median(0).values - b[sel].median(0).values
        if refuse_grey and redrawn and grey > 0.2 * redrawn:
            raise RuntimeError(f"Remake Paste: the redraw left the patch flat grey on {grey} of {redrawn} frames, so nothing was pasted. The window may be too long, or the pinned pictures did not take.")
        keep = torch.ones(n)
        if skip_flat and flat.any():   # flat frames keep the film; three frames either side too (the grey fades in and out), then an ease of four
            wide = torch.nn.functional.max_pool1d(flat[None, None], 7, 1, 3)[0, 0].bool().tolist()
            wide = [x or not keep_head <= i < keep_from for i, x in enumerate(wide)]
            i = 0
            while i < n:               # a short redrawn piece between two kept stretches would fade in and straight out again: the film keeps it too
                if not wide[i]:
                    j = i
                    while j < n and not wide[j]:
                        j += 1
                    if j - i < 24 and (i > keep_head or j < keep_from):
                        wide[i:j] = [True] * (j - i)
                    i = j
                else:
                    i += 1
            for i in range(n):         # eased like the window's own ends: out over ease_out frames before a kept stretch, in over ease_in after it
                if keep_head <= i < keep_from:
                    ahead = next((d for d in range(ease_out + 1) if i + d < n and wide[i + d] and keep_head <= i + d < keep_from), ease_out + 1)
                    back = next((d for d in range(ease_in + 1) if i - d >= 0 and wide[i - d] and keep_head <= i - d < keep_from), ease_in + 1)
                    keep[i] = min(ahead / (ease_out + 1), back / (ease_in + 1), 1.0)
            print(f"[Remake Paste] the redraw left the patch flat grey on {int(flat.sum())} frame(s) ({', '.join(str(first_frame + int(i)) for i in flat.nonzero()[:, 0][:40])}); the film's own picture is kept there", flush=True)
        if match_color:                # evened out over time, so the correction itself cannot flicker
            box = torch.ones(1, 1, 9) / 9
            fix = torch.nn.functional.conv1d(torch.nn.functional.pad(fix.T[:, None], (4, 4), mode="replicate"), box)[:, 0].T
        for i in range(n):
            lo = min(1.0, max(0.0, (i - keep_head) / ease_in)) if ease_in else float(i >= keep_head)
            hi = min(1.0, max(0.0, (keep_from - i) / ease_out)) if ease_out else float(i < keep_from)
            if lo * hi * float(keep[i]) <= 0:
                continue
            m = (weights[i].float() * lo * hi * float(keep[i]))[..., None]
            old = out[first_frame + i].float()
            pic = _fit(new[i:i + 1, ..., :3].float().cpu(), h, w)[0] + fix[i]
            if match_light:            # the difference to the film, blurred wide: brightness over about a quarter of a face, colour over a tenth
                wt = weights[i].float()[None, None]
                d = ((old - pic) * wt[0, 0, ..., None]).movedim(-1, 0)[:, None]
                dy = (d * torch.tensor([0.299, 0.587, 0.114]).view(3, 1, 1, 1)).sum(0, keepdim=True)
                sy, sc = 28.0 * h / 960, 10.0 * h / 960
                pic = pic + ((_blur(dy, sy) / (_blur(wt, sy) + 1e-4)) + _blur(d - dy, sc) / (_blur(wt, sc) + 1e-4))[:, 0].movedim(0, -1)
            out[first_frame + i] = old * (1 - m) + pic.clamp(0, 1) * m
        return (out,)
