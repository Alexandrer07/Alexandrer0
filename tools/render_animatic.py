#!/usr/bin/env python3
"""Render a stylised, procedurally generated ANIMATIC of the 40 s documentary.

This is a timing / composition reference, not the photoreal film: every shot is
drawn with numpy + Pillow so the edit, pacing, camera moves and transitions can
be judged (and cut to music/narration) before spending credits on AI video.

Writes one clip per segment into output/animatic_clips/ with exactly the length
tools/assemble.py expects, then assembles them into output/animatic_preview.mp4.

    python3 tools/render_animatic.py            # everything
    python3 tools/render_animatic.py shot3      # re-render one segment only
"""
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble  # noqa: E402

ROOT = assemble.ROOT
W, H = 540, 960          # rendered at half size, upscaled to 1080x1920 by the assembler
SS = 2                   # supersampling for vector shapes
OUT_DIR = os.path.join(ROOT, "output", "animatic_clips")

YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


# ----------------------------------------------------------------- utilities
def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def vgrad(top, bottom, h=H, w=W, power=1.0):
    t = (np.linspace(0, 1, h, dtype=np.float32) ** power)[:, None, None]
    return np.broadcast_to(np.array(top, np.float32) * (1 - t) + np.array(bottom, np.float32) * t, (h, w, 3)).copy()


def noise_tile(size, cells, seed, octaves=5):
    """Tileable fractal value noise in [0,1], shape (size, size)."""
    r = np.random.default_rng(seed)
    out = np.zeros((size, size), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        n = cells * 2 ** o
        if n >= size:
            break
        g = r.random((n, n)).astype(np.float32)
        g = np.pad(g, 2, mode="wrap")
        big = (n + 4) * size // n
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((big, big), Image.BICUBIC)
        off = 2 * size // n
        out += amp * np.asarray(im, np.float32)[off:off + size, off:off + size] / 255
        tot += amp
        amp *= 0.5
    out /= tot
    return (out - out.min()) / (out.max() - out.min() + 1e-6)


def noise_rect(w, h, cells, seed, octaves=5):
    """Non-tiling fractal noise of arbitrary shape."""
    r = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        gw = cells * 2 ** o
        gh = max(2, int(gw * h / w))
        g = (r.random((gh + 1, gw + 1)) * 255).astype(np.uint8)
        out += amp * np.asarray(Image.fromarray(g).resize((w, h), Image.BICUBIC), np.float32) / 255
        tot += amp
        amp *= 0.5
    out /= tot
    return (out - out.min()) / (out.max() - out.min() + 1e-6)


VIGNETTE = (1 - 0.55 * (((XX - W / 2) / (W * 0.75)) ** 2 + ((YY - H / 2) / (H * 0.75)) ** 2)).clip(0.35, 1)[..., None]


def finish(img, rng, grain=0.025, vignette=True):
    if vignette:
        img = img * VIGNETTE
    img = img + rng.normal(0, grain, (H, W, 1)).astype(np.float32)
    return (np.clip(img, 0, 1) ** (1 / 1.0) * 255).astype(np.uint8)


def god_rays(t, src_x=W * 0.45, src_y=-H * 0.35, strength=1.0, depth=2.4, speed=0.15):
    ang = np.arctan2(XX - src_x, YY - src_y)
    r = (0.5 + 0.5 * np.sin(ang * 23 + t * speed * 3.1)) ** 6 * 0.6
    r += (0.5 + 0.5 * np.sin(ang * 41 - t * speed * 4.7 + 1.3)) ** 8 * 0.5
    r += (0.5 + 0.5 * np.sin(ang * 13 + t * speed * 2.3 + 2.1)) ** 4 * 0.4
    return (r * np.exp(-YY / H * depth) * strength)[..., None]


class Particles:
    def __init__(self, n, seed, drift=(4, -6), size=(1, 3)):
        r = np.random.default_rng(seed)
        self.p = r.random((n, 2)) * [W, H]
        self.z = r.random(n) * 0.9 + 0.1
        self.ph = r.random(n) * 6.28
        self.drift = np.array(drift, np.float32)
        self.size = size

    def step(self, dt, t, zoom=0.0):
        self.p += self.drift * dt * self.z[:, None]
        self.p[:, 0] += np.sin(t * 0.7 + self.ph) * 3 * dt
        if zoom:  # push-in: particles stream outward from the centre, faster when near
            c = np.array([W / 2, H / 2])
            self.p += (self.p - c) * zoom * dt * self.z[:, None]
            out = (self.p[:, 0] < 0) | (self.p[:, 0] >= W) | (self.p[:, 1] < 0) | (self.p[:, 1] >= H)
            if out.any():
                r = np.random.default_rng(int(t * 1000))
                self.p[out] = c + (r.random((out.sum(), 2)) - 0.5) * [W * 0.4, H * 0.4]
        self.p %= [W, H]

    def draw(self, img, color, alpha=0.6):
        col = np.array(color, np.float32)
        for k in range(self.size[1]):
            m = self.z * self.size[1] > k
            x = (self.p[m, 0] + (k % 2)).astype(int) % W
            y = (self.p[m, 1] + (k // 2)).astype(int) % H
            img[y, x] = img[y, x] * (1 - alpha * self.z[m, None]) + col * alpha * self.z[m, None]


def to_pil(img):
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((W * SS, H * SS), Image.BILINEAR)


def from_pil(im):
    return np.asarray(im.resize((W, H), Image.LANCZOS), np.float32) / 255


def c255(c):
    return tuple(int(max(0, min(1, v)) * 255) for v in c)


def mix(a, b, t):
    return tuple(lerp(x, y, t) for x, y in zip(a, b))


def xform(pts, cx, cy, L, heading=0.0, flip=False, ysc=1.0):
    ca, sa = math.cos(heading), math.sin(heading)
    out = []
    for x, y in pts:
        if flip:
            x = -x
        y *= ysc
        xr, yr = x * ca - y * sa, x * sa + y * ca
        out.append(((cx + xr * L) * SS, (cy - yr * L) * SS))
    return out


# --------------------------------------------------------------- creatures
SHARK_TOP = [(0.50, 0.0), (0.47, 0.03), (0.40, 0.058), (0.28, 0.08), (0.14, 0.088), (0.11, 0.09), (0.03, 0.21),
             (0.005, 0.205), (-0.02, 0.085), (-0.14, 0.062), (-0.20, 0.05), (-0.215, 0.085), (-0.235, 0.085),
             (-0.24, 0.045), (-0.30, 0.032), (-0.37, 0.02)]
SHARK_BOT = [(-0.37, -0.02), (-0.30, -0.032), (-0.31, -0.07), (-0.26, -0.04), (-0.14, -0.055), (-0.17, -0.10),
             (-0.09, -0.06), (0.05, -0.075), (-0.04, -0.21), (0.0, -0.205), (0.15, -0.08), (0.28, -0.07),
             (0.40, -0.05), (0.47, -0.025)]
SHARK_TAIL = [(-0.38, 0.02), (-0.47, 0.12), (-0.545, 0.215), (-0.52, 0.12), (-0.47, 0.0), (-0.52, -0.08),
              (-0.53, -0.135), (-0.45, -0.07), (-0.38, -0.02)]


def shark_side(phase, primitive=False):
    tail = []
    sweep = 0.75 + 0.25 * math.cos(phase)
    for x, y in SHARK_TAIL:
        tail.append((-0.38 + (x + 0.38) * sweep, y + 0.015 * math.sin(phase) * (x + 0.38) / -0.16))
    pts = SHARK_TOP + tail + SHARK_BOT
    if primitive:  # slimmer body, blunter snout, spines in front of both dorsal fins
        pts = [(x, y * 0.78) for x, y in pts]
    return pts


def draw_shark_side(d, cx, cy, L, phase, color, flip=False, heading=0.0, primitive=False,
                    belly=None, eye=None, ysc=1.0):
    pts = shark_side(phase, primitive)

    def xf(p, *args):
        return xform(p, *args, ysc=ysc)

    d.polygon(xf(pts, cx, cy, L, heading, flip), fill=c255(color))
    if primitive:
        for bx, tx, ty in ((0.13, 0.10, 0.18), (-0.19, -0.21, 0.12)):
            d.line(xf([(bx, 0.06), (tx, ty)], cx, cy, L, heading, flip), fill=c255(color), width=max(1, int(L * 0.012 * SS)))
    if belly is not None:  # countershading: pale underside with a wavy demarcation line
        line = [(x, -0.01 + 0.012 * math.sin(x * 25)) for x in np.linspace(0.46, -0.36, 24)]
        bel = [(-0.36, -0.02), (-0.30, -0.032), (-0.14, -0.055), (0.05, -0.075), (0.15, -0.08), (0.28, -0.07),
               (0.40, -0.05), (0.47, -0.025), (0.49, -0.005)]
        d.polygon(xf(line + bel, cx, cy, L, heading, flip), fill=c255(belly))
        for k in range(5):  # gill slits
            gx = 0.27 - k * 0.022
            d.line(xf([(gx, 0.03), (gx - 0.012, -0.045)], cx, cy, L, heading, flip),
                   fill=c255(mix(color, (0, 0, 0), 0.45)), width=max(1, int(L * 0.004 * SS)))
    if eye is not None:
        (ex, ey), = xf([(0.395, 0.022)], cx, cy, L, heading, flip)
        r = L * 0.009 * SS
        d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=c255(eye))


def draw_shark_front(d, cx, cy, s, phase, color):
    sw = math.sin(phase)
    body = [(cx + 0.15 * s * math.cos(a), cy + 0.13 * s * math.sin(a) + 0.03 * s) for a in np.linspace(0, 2 * math.pi, 48)]
    snout = [(cx + 0.11 * s * math.cos(a), cy + 0.08 * s * math.sin(a) + 0.11 * s) for a in np.linspace(0, 2 * math.pi, 32)]
    dorsal = [(cx - 0.05 * s, cy - 0.06 * s), (cx - 0.005 * s, cy - 0.27 * s), (cx + 0.015 * s, cy - 0.26 * s), (cx + 0.05 * s, cy - 0.06 * s)]
    tail = [(cx + 0.05 * sw * s - 0.015 * s, cy + 0.1 * s), (cx + 0.10 * sw * s, cy + 0.30 * s), (cx + 0.05 * sw * s + 0.015 * s, cy + 0.1 * s)]
    fins = []
    for side in (-1, 1):
        fl = 0.012 * s * sw * side
        fins.append([(cx + side * 0.10 * s, cy + 0.04 * s), (cx + side * 0.24 * s, cy + 0.10 * s + fl),
                     (cx + side * 0.37 * s, cy + 0.20 * s + fl), (cx + side * 0.355 * s, cy + 0.225 * s + fl),
                     (cx + side * 0.22 * s, cy + 0.17 * s + fl), (cx + side * 0.08 * s, cy + 0.14 * s)])
    for poly in [tail, dorsal, body, snout] + fins:
        d.polygon([(x * SS, y * SS) for x, y in poly], fill=c255(color))


def draw_ostracoderm(d, cx, cy, L, phase, body_col, shield_col, flip=False):
    tail_y = 0.03 * math.sin(phase)
    body = [(0.5, 0.0), (0.45, 0.07), (0.3, 0.10), (0.1, 0.09), (-0.1, 0.05), (-0.35, 0.02 + tail_y),
            (-0.5, 0.09 + tail_y), (-0.44, tail_y), (-0.5, -0.06 + tail_y), (-0.35, -0.02 + tail_y),
            (-0.1, -0.04), (0.1, -0.05), (0.3, -0.06), (0.45, -0.04)]
    shield = [(0.5, 0.0), (0.45, 0.075), (0.3, 0.105), (0.08, 0.095), (0.0, 0.03), (0.08, -0.05), (0.3, -0.06), (0.45, -0.04)]
    d.polygon(xform(body, cx, cy, L, 0, flip), fill=c255(body_col))
    d.polygon(xform(shield, cx, cy, L, 0, flip), fill=c255(shield_col))
    for k in range(3):
        bx = 0.25 - k * 0.09
        d.line(xform([(bx, 0.09), (bx - 0.02, -0.05)], cx, cy, L, 0, flip), fill=c255(body_col), width=SS)
    (ex, ey), = xform([(0.40, 0.035)], cx, cy, L, 0, flip)
    d.ellipse([ex - L * 0.012 * SS, ey - L * 0.012 * SS, ex + L * 0.012 * SS, ey + L * 0.012 * SS], fill=(10, 14, 12))


def draw_trilobite(d, cx, cy, s, col, dark):
    x, y = cx * SS, cy * SS
    w, h = 26 * s * SS, 11 * s * SS
    d.ellipse([x - w / 2, y - h / 2, x + w / 2, y + h / 2], fill=c255(col))
    d.pieslice([x + w * 0.18, y - h * 0.62, x + w * 0.62, y + h * 0.62], 270, 90, fill=c255(mix(col, (1, 1, 1), 0.12)))
    for k in range(7):
        sx = x - w * 0.35 + k * w * 0.085
        d.line([(sx, y - h * 0.42), (sx, y + h * 0.42)], fill=c255(dark), width=SS)
    d.line([(x - w * 0.48, y), (x + w * 0.2, y)], fill=c255(dark), width=SS)


def rot_about(pts, px, py, a):
    ca, sa = math.cos(a), math.sin(a)
    return [(px + (x - px) * ca - (y - py) * sa, py + (x - px) * sa + (y - py) * ca) for x, y in pts]


def draw_sauropod(d, cx, cy, L, lift, col):
    body = [(0.55, -0.05), (0.3, 0.12), (0.1, 0.2), (-0.1, 0.17), (-0.18, 0.12)]
    neck = [(-0.20, 0.14), (-0.33, 0.42), (-0.40, 0.48), (-0.45, 0.47), (-0.44, 0.44), (-0.36, 0.40), (-0.26, 0.06)]
    neck = rot_about(neck, -0.2, 0.1, -lift)
    rest = [(-0.21, -0.05), (-0.2, -0.3), (-0.13, -0.3), (-0.12, -0.06), (0.12, -0.06), (0.13, -0.3), (0.2, -0.3),
            (0.22, -0.02), (0.35, 0.0)]
    d.polygon(xform(body + neck + rest, cx, cy, L), fill=c255(col))


def draw_theropod(d, cx, cy, L, lift, col, step=0.0):
    tail = [(0.5, 0.15), (0.1, 0.25), (-0.05, 0.27)]
    head = [(-0.12, 0.33), (-0.28, 0.42), (-0.33, 0.40), (-0.32, 0.35), (-0.18, 0.27)]
    head = rot_about(head, -0.1, 0.27, -lift)
    rest = [(-0.08, 0.15), (-0.03, 0.10), (-0.01 + step, -0.2), (0.06 + step, -0.2), (0.07, 0.07), (0.12, 0.11), (0.5, 0.13)]
    d.polygon(xform(tail + head + rest, cx, cy, L), fill=c255(col))


def add_glow(img, x, y, sigma2, amp, color):
    """Add a gaussian glow, evaluated only inside its 3-sigma box."""
    r = int(3 * math.sqrt(sigma2)) + 1
    x0, x1, y0, y1 = max(0, int(x) - r), min(W, int(x) + r), max(0, int(y) - r), min(H, int(y) + r)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    img[y0:y1, x0:x1] += (np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / sigma2) * amp)[..., None] * np.asarray(color, np.float32)


# ------------------------------------------------------------------- shots
def shot1(n, fps):
    """Deep ocean, shark emerges from the gloom toward camera, sunbeams, push-in."""
    rng = np.random.default_rng(1)
    bg = vgrad((0.06, 0.24, 0.38), (0.0, 0.015, 0.05), power=0.8)
    parts = Particles(260, 11, drift=(2, -4))
    murk = noise_rect(W, H, 3, 5) [..., None]
    for i in range(n):
        t, u = i / fps, i / max(1, n - 1)
        img = bg * (0.9 + 0.2 * murk)
        img = img + god_rays(t, strength=0.30 + 0.05 * u) * np.array([0.45, 0.75, 1.0], np.float32)
        parts.step(1 / fps, t, zoom=0.05 + 0.25 * u)
        parts.draw(img, (0.7, 0.85, 0.9), 0.5)
        fog_c = img[int(H * 0.55), W // 2]
        s = lerp(70, 980, ease(u) ** 1.6)
        vis = min(1.0, 0.12 + 1.1 * ease(u) ** 1.2)
        im = to_pil(img)
        draw_shark_front(ImageDraw.Draw(im), W / 2 + 14 * math.sin(t * 0.9), lerp(H * 0.52, H * 0.56, u), s, t * 3.2,
                         mix(tuple(fog_c), (0.005, 0.02, 0.035), vis))
        yield finish(from_pil(im), rng)


def shot2(n, fps):
    """Ordovician sea: primitive shark among armoured jawless fish and trilobites, tracking shot."""
    rng = np.random.default_rng(2)
    bg = vgrad((0.18, 0.40, 0.37), (0.04, 0.14, 0.13), power=0.9)
    murk = noise_tile(512, 3, 21)
    bed_tex = noise_tile(1024, 6, 22)
    bed_hi = noise_tile(1024, 24, 23, octaves=3)
    parts = Particles(180, 12, drift=(-6, -3))
    pan = 42.0  # px/s camera tracking speed
    fishes = [  # world x, y, length, speed, depth fog, phase
        (120, H * 0.30, 120, 18, 0.55, 0.0), (420, H * 0.58, 160, 10, 0.25, 1.3),
        (-60, H * 0.40, 95, 26, 0.70, 2.0), (700, H * 0.67, 140, 6, 0.15, 0.4)]
    r = np.random.default_rng(3)
    trilos = [(r.uniform(-100, W + pan * 12), r.uniform(H * 0.80, H * 0.97), r.uniform(0.8, 1.6), r.uniform(-4, 4)) for _ in range(14)]
    for i in range(n):
        t, u = i / fps, i / max(1, n - 1)
        cam = pan * t
        mx = (XX.astype(int) + int(cam * 0.3) + int(t * 8)) % 512
        img = bg * (0.85 + 0.3 * murk[YY.astype(int) % 512, mx][..., None])
        img = img + god_rays(t, src_x=W * 0.6, strength=0.16, depth=3.0) * np.array([0.6, 0.9, 0.8], np.float32)
        # seabed with a soft undulating top edge, scrolling at full camera speed
        edge = H * 0.79 + 18 * np.sin((XX[0] + cam) / 90) + 10 * np.sin((XX[0] + cam) / 37)
        band = np.clip((YY - edge[None, :]) / 6, 0, 1)[..., None]
        bx = (XX.astype(int) + int(cam)) % 1024
        by = (YY.astype(int) * 3) % 1024
        sed = (0.20 + 0.25 * bed_tex[by, bx] + 0.08 * bed_hi[by, bx])[..., None] * np.array([0.75, 0.85, 0.7], np.float32)
        fogbed = np.clip((YY - H * 0.79) / (H * 0.21), 0, 1)[..., None]
        img = img * (1 - band) + (sed * (0.55 + 0.45 * fogbed) + img * 0.35 * (1 - fogbed)) * band
        im = to_pil(img)
        d = ImageDraw.Draw(im)
        for (tx, ty, ts, tv) in trilos:
            x = tx + tv * t - cam
            draw_trilobite(d, x, ty, ts, (0.36, 0.30, 0.22), (0.17, 0.14, 0.1))
        fog = (0.12, 0.30, 0.28)
        for (fx, fy, fl, fv, ff, fp) in sorted(fishes, key=lambda f: -f[4]):
            x = fx + fv * t - cam * (1 - ff * 0.6)
            draw_ostracoderm(d, x, fy + 6 * math.sin(t + fp), fl, t * 5 + fp,
                             mix((0.22, 0.24, 0.18), fog, ff), mix((0.48, 0.45, 0.33), fog, ff))
        # the hero: a small, slender primitive shark held near frame centre
        sx = W * 0.47 + 30 * math.sin(t * 0.35)
        draw_shark_side(d, sx, H * 0.47 + 14 * math.sin(t * 0.6), 230, t * 4.5,
                        mix((0.16, 0.20, 0.20), fog, 0.12), heading=0.03 * math.sin(t * 0.6), primitive=True)
        img = from_pil(im)
        parts.step(1 / fps, t)
        parts.draw(img, (0.65, 0.8, 0.7), 0.4)
        yield finish(img, rng)


def shot3(n, fps):
    """Barren Ordovician/Silurian coast: bare rock, moss only, grey sky, wind; aerial drone fly-over."""
    rng = np.random.default_rng(4)
    T = 1024
    hgt = noise_tile(T, 5, 31)
    moss = noise_tile(T, 10, 32)
    cloud_sh = noise_tile(T, 3, 34)
    rough = noise_tile(T, 40, 35, octaves=3)
    U, V = np.mgrid[0:T, 0:T]  # U: row (distance ahead), V: column (sideways)
    coast_line = T * 0.55 + T * 0.22 * (noise_tile(T, 3, 36)[:, 0] - 0.5)  # per-row (v) coast position in u
    dist = (V - coast_line[U]).astype(np.float32)  # >0 : sea (only used for moss placement)
    shade = np.clip(1 + 6 * (np.roll(hgt, -1, 1) - hgt) + 4 * (np.roll(hgt, -1, 0) - hgt), 0.5, 1.5)
    rock = (0.30 + 0.25 * hgt + 0.10 * rough)[..., None] * np.array([1.0, 0.96, 0.9], np.float32) * shade[..., None]
    moss_m = np.clip((moss - 0.55) * 6, 0, 1) * np.clip(1 - hgt * 1.3, 0, 1) * np.clip(-dist / 40, 0, 1)
    moss_c = np.array([0.24, 0.36, 0.16], np.float32) * (0.7 + 0.5 * rough)[..., None]
    land = rock * (1 - moss_m[..., None]) + moss_c * moss_m[..., None]
    sea_c = np.array([0.20, 0.27, 0.30], np.float32) * (0.85 + 0.2 * rough[..., None])
    sky = vgrad((0.50, 0.53, 0.56), (0.74, 0.75, 0.76), power=0.7)
    clouds = noise_rect(W * 3, H, 4, 37)
    hy = H * 0.30
    dy = np.maximum(YY - hy, 0.5)
    f, cam_h, tex = 420.0, 60.0, 8.0
    Z = cam_h * f / dy
    Xw = (XX - W / 2) * Z / f
    haze = (1 - np.exp(-Z / 700))[..., None]
    haze_c = np.array([0.70, 0.72, 0.74], np.float32)
    below = (YY > hy)[..., None]
    for i in range(n):
        t, u = i / fps, i / max(1, n - 1)
        zc = 9 * t  # fly forward
        xc = 0.8 * t - 5
        uu = (Xw + xc) * tex + T * 0.40      # unwrapped sideways coordinate: one coastline only
        tu = uu.astype(int) % T
        tv = ((Z + zc) * tex).astype(int) % T
        dd = uu - coast_line[tv]
        sea_m = np.clip(dd / 6, 0, 1)[..., None]
        foam = (np.exp(-((dd - 6) / 5) ** 2) * (0.35 + 0.25 * np.sin(t * 2 + tv * 0.05)))[..., None]
        g = land[tv, tu] * (1 - sea_m) + sea_c[tv, tu] * sea_m + foam
        sh = cloud_sh[((Z + zc - 4 * t) * 2).astype(int) % T, ((Xw + 6 * t) * 2).astype(int) % T][..., None]
        g = g * (0.75 + 0.4 * sh)
        g = g * (1 - haze) + haze_c * haze
        sk = sky * (0.92 + 0.12 * clouds[:, (np.arange(W) + int(t * 14)) % (W * 3)][..., None])
        img = np.where(below, g, sk)
        # wind: faint streaks of spray / dust blowing across the frame
        streak = (np.sin((XX * 0.02 - YY * 0.08 + t * 6)) * np.sin(YY * 0.013 + t)) > 0.985
        img = img + streak[..., None] * 0.04
        yield finish(img, rng, grain=0.02)


def shot4a(n, fps):
    """Late Cretaceous coast at dusk: dinosaurs look up as a fiery meteor crosses the sky; ends on the flash."""
    rng = np.random.default_rng(5)
    sky = vgrad((0.10, 0.09, 0.18), (0.95, 0.50, 0.22), h=int(H * 0.62), power=1.3)
    sea = vgrad((0.55, 0.30, 0.20), (0.12, 0.08, 0.10), h=H - int(H * 0.62), power=0.8)
    base = np.concatenate([sky, sea], 0)
    shimmer = noise_tile(512, 32, 41, octaves=2)
    stars = (np.random.default_rng(42).random((H, W)) > 0.9985) * (YY < H * 0.35)
    p0, p1 = np.array([-W * 0.25, H * 0.05]), np.array([W * 1.05, H * 0.50])
    trail = []
    for i in range(n):
        t, u = i / fps, i / max(1, n - 1)
        m = ease(min(1, u / 0.92))
        head = p0 + (p1 - p0) * m
        trail.append(head.copy())
        glow_amt = 0.25 + 1.2 * m ** 3
        img = base.copy()
        img[int(H * 0.62):] *= (0.85 + 0.3 * shimmer[(YY[int(H * 0.62):].astype(int) * 4 + i) % 512, XX[int(H * 0.62):].astype(int) % 512])[..., None]
        img += stars[..., None] * 0.5 * (1 - m)
        # meteor: hot head + long glowing trail + sky illumination
        add_glow(img, head[0], head[1], 2500 + 6000 * glow_amt, 0.35 * glow_amt, (1, 0.6, 0.3))  # sky lit by the fireball
        hist = trail[-60:]
        for k, pt in enumerate(hist):
            age = (len(hist) - k) / 60
            add_glow(img, pt[0], pt[1], 30 + 400 * age, 0.30 * (1 - age), (1.0, 0.55, 0.2))
        add_glow(img, head[0], head[1], 3000, 0.6 * glow_amt, (1.0, 0.85, 0.55))
        add_glow(img, head[0], head[1], 60, 3.0, (1.0, 0.9, 0.7))
        im = to_pil(img)
        d = ImageDraw.Draw(im)
        sil = (0.03, 0.02, 0.03)
        # shoreline and cycad-like plants
        shore = [(0, H * 0.70), (W * 0.35, H * 0.66), (W * 0.62, H * 0.72), (W, H * 0.80), (W, H), (0, H)]
        d.polygon([(x * SS, y * SS) for x, y in shore], fill=c255(sil))
        for (px, py, ps) in ((40, H * 0.69, 60), (W * 0.83, H * 0.79, 80), (W * 0.5, H * 0.70, 40)):
            for a in np.linspace(-2.6, -0.5, 7):
                d.line([(px * SS, py * SS), ((px + math.cos(a) * ps) * SS, (py + math.sin(a) * ps * 0.8) * SS)], fill=c255(sil), width=3 * SS)
        lift = 0.55 * ease((u - 0.15) / 0.5)
        draw_sauropod(d, W * 0.30, H * 0.625, 300, lift, sil)
        draw_sauropod(d, W * 0.68, H * 0.645, 210, lift * 0.9, sil)
        draw_theropod(d, W * 0.50, H * 0.675, 120, lift * 0.8, sil)
        draw_theropod(d, W * 0.88, H * 0.745, 150, lift * 0.7, sil, step=0.03)
        img = from_pil(im)
        flash = ease((u - 0.88) / 0.12)
        img = img * (1 - flash) + flash
        if u > 0.8:  # camera shake as the shock arrives
            sx, sy = rng.integers(-3, 4, 2)
            img = np.roll(img, (sy, sx), (0, 1))
        yield finish(img, rng)


def shot4b(n, fps):
    """Underwater after the impact: a shark swims on, untroubled, as light flickers from above."""
    rng = np.random.default_rng(6)
    bg = vgrad((0.10, 0.28, 0.34), (0.01, 0.04, 0.07), power=0.9)
    murk = noise_rect(W, H, 3, 51)[..., None]
    ash = Particles(220, 13, drift=(3, 22), size=(1, 3))
    motes = Particles(120, 14, drift=(2, -3))
    flick = np.random.default_rng(52).random(n + 10)
    for i in range(n):
        t, u = i / fps, i / max(1, n - 1)
        fl = 0.6 * flick[i] + 0.4 * flick[i + 1]
        fl = 1.0 + (0.9 * max(0, 1 - u * 1.2)) * (fl - 0.3) + 0.7 * math.exp(-t * 3)  # bright after the cut, settling
        warm = np.array([1.0, 0.62, 0.30], np.float32) * (0.25 + 0.3 * fl)
        img = bg * (0.85 + 0.25 * murk) * (0.8 + 0.25 * fl)
        img = img + god_rays(t, src_x=W * 0.55, strength=0.22 * fl, speed=0.6) * (np.array([0.5, 0.8, 1.0], np.float32) * 0.5 + warm * 0.5)
        img = img + (np.exp(-YY / (H * 0.25)) * 0.12 * fl)[..., None] * warm
        im = to_pil(img)
        sx = lerp(-W * 0.25, W * 1.15, u)
        draw_shark_side(ImageDraw.Draw(im), sx, H * 0.52 + 10 * math.sin(t * 0.8), 360, t * 3.6,
                        (0.03, 0.06, 0.08), heading=0.04 * math.sin(t * 0.8))
        img = from_pil(im)
        ash.step(1 / fps, t)
        ash.draw(img, (0.05, 0.05, 0.05), 0.35)
        motes.step(1 / fps, t)
        motes.draw(img, (0.8, 0.7, 0.55), 0.35)
        yield finish(img, rng)


def shot5a(n, fps):
    """Modern great white, close-up, gliding past the lens in clear blue water."""
    rng = np.random.default_rng(7)
    bg = vgrad((0.22, 0.62, 0.88), (0.02, 0.22, 0.45), power=0.9)
    for i in range(n):
        t, u = i / fps, i / max(1, n - 1)
        a = XX * 0.035 + np.sin(YY * 0.02 + t * 1.3) * 2.0
        b = YY * 0.03 + np.sin(XX * 0.025 - t * 1.1) * 2.0
        caust = (np.abs(np.sin(a) * np.sin(b)) < 0.07) * np.exp(-YY / (H * 0.45))
        img = bg + caust[..., None] * 0.09 + god_rays(t, src_x=W * 0.3, strength=0.18, speed=0.5) * np.array([0.7, 0.9, 1.0], np.float32)
        im = to_pil(img)
        cx = lerp(W * 1.25, -W * 0.25, u)
        draw_shark_side(ImageDraw.Draw(im), cx, H * 0.50 + 8 * math.sin(t), 760, t * 3.0, (0.36, 0.40, 0.44), flip=True,
                        belly=(0.88, 0.90, 0.90), eye=(0.02, 0.02, 0.03), heading=0.0, ysc=1.45)
        yield finish(from_pil(im), rng, grain=0.018)


def shot5b(n, fps):
    """Sunlit forest of tall trees; camera tilts up from the ferns to the canopy."""
    rng = np.random.default_rng(8)
    CH = int(H * 1.9)
    canvas = Image.new("RGB", (W * SS, CH * SS))
    cg = vgrad((0.95, 0.93, 0.75), (0.30, 0.45, 0.25), h=CH, power=0.6)
    canvas = Image.fromarray((cg * 255).astype(np.uint8)).resize((W * SS, CH * SS))
    d = ImageDraw.Draw(canvas)
    r = np.random.default_rng(81)
    for depth in (0.6, 0.35, 0.0):  # far trees are paler (aerial perspective)
        col = mix((0.20, 0.17, 0.12), (0.62, 0.70, 0.52), depth)
        for _ in range(7):
            x = r.uniform(-20, W + 20)
            w0 = r.uniform(18, 40) * (1 - depth * 0.6)
            d.polygon([((x - w0 / 2) * SS, CH * SS), ((x - w0 / 5) * SS, 0), ((x + w0 / 5) * SS, 0), ((x + w0 / 2) * SS, CH * SS)], fill=c255(col))
        leaf = mix((0.16, 0.36, 0.12), (0.55, 0.68, 0.45), depth)
        for _ in range(140):
            x, y, rr = r.uniform(-40, W + 40), r.uniform(0, CH * 0.33), r.uniform(25, 70)
            d.ellipse([(x - rr) * SS, (y - rr) * SS, (x + rr) * SS, (y + rr) * SS], fill=c255(mix(leaf, (0.9, 0.95, 0.5), r.uniform(0, 0.25))))
    for _ in range(90):  # ferns on the forest floor
        x, y = r.uniform(0, W), r.uniform(CH * 0.86, CH)
        for a in np.linspace(-2.8, -0.35, 6):
            d.line([(x * SS, y * SS), ((x + math.cos(a) * 40) * SS, (y + math.sin(a) * 30) * SS)], fill=c255((0.18, 0.40, 0.14)), width=3 * SS)
    canvas = np.asarray(canvas.resize((W, CH), Image.LANCZOS), np.float32) / 255
    for i in range(n):
        t, u = i / fps, i / max(1, n - 1)
        y0 = int(lerp(CH - H, 0, ease(u * 0.95 + 0.05 * u)))
        img = canvas[y0:y0 + H].copy()
        img = img + god_rays(t, src_x=W * 0.7, src_y=-H * 0.2, strength=0.22, depth=1.2, speed=0.3) * np.array([1.0, 0.9, 0.6], np.float32)
        yield finish(img, rng, grain=0.018)


SHOTS = {"shot1": shot1, "shot2": shot2, "shot3": shot3, "shot4a": shot4a, "shot4b": shot4b, "shot5a": shot5a, "shot5b": shot5b}


def render(seg_id, seconds, fps):
    n = int(round(seconds * fps)) + 1
    path = os.path.join(OUT_DIR, f"{seg_id}.mp4")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13) if os.path.exists(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") else ImageFont.load_default()
    p = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "16",
                          "-preset", "medium", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    for k, frame in enumerate(SHOTS[seg_id](n, fps)):
        im = Image.fromarray(frame)
        ImageDraw.Draw(im).text((12, 10), f"ANIMATIC  {seg_id.upper()}", font=font, fill=(255, 255, 255, 140))
        p.stdin.write(im.tobytes())
        if k % 24 == 0:
            print(f"\r{seg_id}: {k}/{n}", end="", flush=True)
    p.stdin.close()
    p.wait()
    print(f"\r{seg_id}: {n} frames -> {os.path.relpath(path, ROOT)}")


def main():
    tl = assemble.load_timeline(os.path.join(ROOT, "timeline.json"))
    os.makedirs(OUT_DIR, exist_ok=True)
    only = set(sys.argv[1:])
    for seg, L in zip(tl["segments"], assemble.clip_lengths(tl)):
        if not only or seg["id"] in only:
            render(seg["id"], L, tl["fps"])
    assemble.build(tl, OUT_DIR, os.path.join(ROOT, "output", "animatic_preview.mp4"), crf=32)


if __name__ == "__main__":
    main()
