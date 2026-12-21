"""Small picture and text helpers the Remake nodes share. Only torch."""
import re

import torch


def _looks(text):
    """the planner's lines, "<film frame>: <look>" one per line, each the frame where that look begins -> {frame: look}. Anything else on a line is ignored."""
    out = {}
    for line in (text or "").splitlines():
        # (.+)$ and strip() afterwards, not \s*(.+?)\s*$: the lazy form backtracks quadratically on long runs of spaces
        m = re.match(r"^[\s>*#\-]*(?:frame\s*)?(\d+)[\s*]*[:|=—–-]+(.+)$", line, re.I)
        if m:
            out[int(m.group(1))] = m.group(2).strip().rstrip("|").strip()
    return out


def _look_for(looks, frame, name):
    """the look in force at this frame: each line names the frame where its look BEGINS (before the first: the first)"""
    if not looks:
        raise ValueError(f"{name}: looks are connected but no line reads \"<frame number>: <look>\"")
    begun = [k for k in looks if k <= frame]
    return looks[max(begun)] if begun else looks[min(looks)]


def _fit(img, h, w):
    if img.shape[1] == h and img.shape[2] == w:
        return img
    x = torch.nn.functional.interpolate(img.movedim(-1, 1), size=(h, w), mode="bicubic", align_corners=False, antialias=True)
    return x.movedim(1, -1).clamp(0, 1)


def _blur(x, sigma):          # [1,1,H,W]
    r = max(1, int(sigma * 3))
    k = torch.exp(-torch.arange(-r, r + 1, dtype=torch.float32) ** 2 / (2 * sigma * sigma))
    k = (k / k.sum()).to(x.device)
    x = torch.nn.functional.conv2d(torch.nn.functional.pad(x, (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
    return torch.nn.functional.conv2d(torch.nn.functional.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1))
