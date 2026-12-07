#!/usr/bin/env python3
"""ASTRAL AGE — One Minute of Star Magic (fix round v2).

Draws the 60 s vertical pilot (1080x1920, 24 fps, 8 scenes x 7.5 s) with
numpy + PIL, seeded and fully deterministic, then pipes raw frames to
ffmpeg for the 1080x1920 upscale and muxes the pre-existing synthesised
score (audio.wav, kept unchanged — this program never writes it).

Fixes vs v1 (targeting the unanimous CHARACTERS/VISUALS criticism):
  1. Sigils varied — the golden wheel survives ONLY in the bookend shots
     1 and 8. Shot 3 gets a triangular constellation seal, shot 5 an
     eye-sigil (no wheel rim), shot 6 four different sigils (spiral,
     hexagram, crescent, diamond).
  2. Shot 5 (Oracle) densified — foreground ridge with crystal shards,
     orbiting chrome shards, denser stars, light rays fanning from behind
     the sphere, kneeling traveller ~1.5x larger.
  3. Shot 7 (return) densified — drifting mist bands, two extra chrome
     spires, foreground rock silhouettes, more stars, larger traveller
     with a clearly visible glowing staff.
  4. Traveller mark — a small gold crescent clasp at the cloak's neck in
     every shot he appears in, plus a glowing gold staff tip where he
     carries a staff (shots 2, 4, 7).
  5. Glow depth at the peaks — layered nested halos behind the Oracle
     sphere (shot 5) and the transformation burst (shot 6), plus a bloom
     halo around the brightest sigil in each.

Run:  python3 generate_video.py   (from the repository root)
Writes video.mp4 next to this script.  keyframes.jpg is made afterwards
with the exact ffmpeg/ffprobe/awk commands from RULES.txt.
"""

import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 540, 960
FPS = 24
DUR = 60.0
SCENE = 7.5
FRAMES = int(DUR * FPS)          # 1440
FADE = 0.6                       # crossfade between scenes, seconds
SEED = 20261207

# ---------------------------------------------------------------- palette
GOLD = (233, 190, 90, 255)
GOLD_SOFT = (233, 190, 90, 170)
CYAN = (126, 224, 220, 255)
PINK = (244, 178, 205, 255)
CREAM = (250, 232, 190, 255)
CLOAK = (18, 13, 32, 255)
FACE = (6, 4, 14, 255)
RIDGE_COL = (10, 8, 22, 255)
CHROME_LT = (238, 242, 248, 255)
CHROME_DK = (150, 160, 180, 255)
WHITE = (255, 255, 255, 255)

FONT_DIR = "/usr/share/fonts/truetype/dejavu"
TITLE_FONT = ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSerif-Bold.ttf"), 44)
SUB_FONT = ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSerif.ttf"), 19)
SMALL_FONT = ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSerif.ttf"), 17)
TINY_FONT = ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSerif.ttf"), 15)

# ---------------------------------------------------------------- helpers
def ss(x):
    """Smoothstep clamp 0..1."""
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def lerp(a, b, u):
    return a + (b - a) * u


def fade_alpha(layer, a):
    """Scale an RGBA layer's alpha channel by a (0..1), in place."""
    al = layer.split()[3].point(lambda v: int(v * a))
    layer.putalpha(al)
    return layer


_GLOW_CACHE = {}


def get_glow(color, size, power=2.0):
    """Radial-falloff glow sprite (cached). color is an RGB tuple."""
    key = (color, size, power)
    spr = _GLOW_CACHE.get(key)
    if spr is not None:
        return spr
    r = size // 2
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    dist = np.sqrt((xx - r) ** 2 + (yy - r) ** 2) / max(r, 1)
    a = np.clip(1.0 - dist, 0.0, 1.0) ** power * 255.0
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    arr[:, :, 0] = color[0]
    arr[:, :, 1] = color[1]
    arr[:, :, 2] = color[2]
    arr[:, :, 3] = a.astype(np.uint8)
    spr = Image.fromarray(arr, "RGBA")
    _GLOW_CACHE[key] = spr
    return spr


def paste_glow(img, cx, cy, color, size, power=2.0, alpha=1.0):
    spr = get_glow(color, size, power)
    if alpha < 1.0:
        spr = spr.copy()
        fade_alpha(spr, alpha)
    img.alpha_composite(spr, (int(cx - size // 2), int(cy - size // 2)))


_SPHERE_CACHE = {}


def get_sphere(size):
    """Chrome sphere sprite with an offset specular highlight (cached)."""
    spr = _SPHERE_CACHE.get(size)
    if spr is not None:
        return spr
    r = size // 2
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    x = (xx - r) / r
    y = (yy - r) / r
    rr = np.sqrt(x * x + y * y)
    mask = np.clip(1.0 - (rr - 0.96) / 0.04, 0.0, 1.0)
    base = 0.42 + 0.38 * (1.0 - np.clip(rr, 0.0, 1.0) ** 1.5)
    spec = np.exp(-(((x + 0.38) ** 2 + (y + 0.38) ** 2) / 0.09))
    v = np.clip(base + spec * 0.75, 0.0, 1.0)
    dark = np.array([64, 70, 92], dtype=np.float32)
    light = np.array([244, 247, 252], dtype=np.float32)
    rgb = dark[None, None, :] * (1.0 - v[:, :, None]) + light[None, None, :] * v[:, :, None]
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    arr[:, :, :3] = rgb.astype(np.uint8)
    arr[:, :, 3] = (mask * 255).astype(np.uint8)
    spr = Image.fromarray(arr, "RGBA")
    _SPHERE_CACHE[size] = spr
    return spr


def paste_sphere(img, cx, cy, r):
    spr = get_sphere(int(r * 2))
    img.alpha_composite(spr, (int(cx - r), int(cy - r)))


def make_sky(top, bottom, seed, nstars=100, blobs=()):
    """Vertical gradient + soft nebula blobs + seeded starfield."""
    rng = np.random.RandomState(seed)
    grad = np.zeros((H, W, 3), dtype=np.float32)
    t = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    top_a = np.array(top, dtype=np.float32)
    bot_a = np.array(bottom, dtype=np.float32)
    grad[:] = top_a[None, None, :] * (1.0 - t) + bot_a[None, None, :] * t
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for (cx, cy, r, col, amp) in blobs:
        d2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / (r * r)
        fall = np.exp(-d2 * 2.0) * amp
        for ch in range(3):
            grad[:, :, ch] += fall * col[ch]
    img = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    d = ImageDraw.Draw(img)
    for _ in range(nstars):
        x = int(rng.randint(0, W))
        y = int(rng.randint(0, int(H * 0.92)))
        r = int(rng.choice([1, 1, 1, 2, 2, 3]))
        b = int(rng.randint(140, 255))
        col = [(255, 255, 255), (255, 240, 200), (200, 230, 255)][int(rng.randint(0, 3))]
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (b,))
        if r >= 3:
            d.line([x - r * 3, y, x + r * 3, y], fill=col + (110,))
            d.line([x, y - r * 3, x, y + r * 3], fill=col + (110,))
    return img


def draw_ridge(d, y_base, amp, seed, color=RIDGE_COL):
    rng = np.random.RandomState(seed)
    pts = [(0, H)]
    x = 0
    while x < W:
        pts.append((x, y_base - int(rng.randint(0, amp))))
        x += int(rng.randint(28, 70))
    pts.append((W, y_base - int(rng.randint(0, amp))))
    pts.append((W, H))
    d.polygon(pts, fill=color)


def draw_moon(img, cx, cy, r, color, craters=True):
    paste_glow(img, cx, cy, color[:3], int(r * 3.4), power=2.4, alpha=0.55)
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color + (255,))
    if craters:
        shade = (color[0] - 38, color[1] - 38, color[2] - 28, 255)
        for (ox, oy, cr) in [(-0.34, -0.22, 0.20), (0.30, 0.18, 0.15),
                             (0.05, 0.42, 0.11), (-0.08, 0.05, 0.08)]:
            d.ellipse([cx + ox * r - cr * r, cy + oy * r - cr * r,
                       cx + ox * r + cr * r, cy + oy * r + cr * r], fill=shade)


def draw_spaced_text(img, cx, y, text, font, fill, spacing=6, alpha=1.0):
    """Letterspaced centred text with a soft blurred glow copy underneath."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    widths = [d.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2.0
    for ch, wch in zip(text, widths):
        d.text((x, y), ch, font=font, fill=fill)
        x += wch + spacing
    glow = layer.filter(ImageFilter.GaussianBlur(7))
    fade_alpha(glow, 0.55 * alpha)
    img.alpha_composite(glow)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)

# ---------------------------------------------------------------- sigils
def draw_wheel(img, cx, cy, r, rot, alpha=1.0):
    """Golden wheel sigil — bookend shots 1 and 8 ONLY."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=GOLD, width=4)
    d.ellipse([cx - r * 0.55, cy - r * 0.55, cx + r * 0.55, cy + r * 0.55],
              outline=GOLD, width=3)
    for k in range(8):
        a = rot + k * math.pi / 4
        x1 = cx + math.cos(a) * r * 0.55
        y1 = cy + math.sin(a) * r * 0.55
        x2 = cx + math.cos(a) * r
        y2 = cy + math.sin(a) * r
        d.line([x1, y1, x2, y2], fill=GOLD, width=3)
        d.ellipse([x2 - 5, y2 - 5, x2 + 5, y2 + 5], fill=CYAN)
    d.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=GOLD)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)


def draw_triangle_seal(img, cx, cy, R, rot, alpha=1.0):
    """Triangular constellation seal — shot 3, replaces the wheel."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = []
    for k in range(3):
        a = rot - math.pi / 2 + k * 2 * math.pi / 3
        pts.append((cx + math.cos(a) * R, cy + math.sin(a) * R))
    d.polygon(pts, outline=GOLD, width=4)
    inner = [(cx + (px - cx) * 0.55, cy + (py - cy) * 0.55) for px, py in pts]
    d.polygon(inner, outline=GOLD_SOFT, width=2)
    # vertex glyphs: circle (top), diamond (left), four-point star (right)
    vx, vy = pts[0]
    d.ellipse([vx - 11, vy - 11, vx + 11, vy + 11], outline=GOLD, width=3)
    d.ellipse([vx - 4, vy - 4, vx + 4, vy + 4], fill=CYAN)
    vx, vy = pts[1]
    s = 12
    d.polygon([(vx, vy - s), (vx + s, vy), (vx, vy + s), (vx - s, vy)],
              outline=GOLD, width=3)
    d.ellipse([vx - 4, vy - 4, vx + 4, vy + 4], fill=CYAN)
    vx, vy = pts[2]
    s = 13
    d.polygon([(vx, vy - s), (vx + s * 0.32, vy - s * 0.32), (vx + s, vy),
               (vx + s * 0.32, vy + s * 0.32), (vx, vy + s),
               (vx - s * 0.32, vy + s * 0.32), (vx - s, vy),
               (vx - s * 0.32, vy - s * 0.32)], outline=GOLD, width=3)
    d.ellipse([vx - 4, vy - 4, vx + 4, vy + 4], fill=CYAN)
    # small gold beads along each edge
    for k in range(3):
        ax, ay = pts[k]
        bx, by = pts[(k + 1) % 3]
        for f in (0.33, 0.66):
            mx, my = lerp(ax, bx, f), lerp(ay, by, f)
            d.ellipse([mx - 3, my - 3, mx + 3, my + 3], fill=GOLD_SOFT)
    d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=GOLD)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)


def draw_eye_sigil(img, cx, cy, w, hh, alpha=1.0):
    """Oracle eye-sigil — almond eye, crescent pupil, radiating lashes.
    Deliberately NOT a wheel: no circular rim."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # almond outline: upper lid arc through the top, lower lid through bottom
    d.arc([cx - w, cy - hh, cx + w, cy + hh], 200, 340, fill=GOLD, width=5)
    d.arc([cx - w, cy - hh, cx + w, cy + hh], 20, 160, fill=GOLD, width=5)
    # iris ring + crescent pupil (vertical crescent, opening left)
    d.ellipse([cx - 22, cy - hh * 0.85, cx + 22, cy + hh * 0.85],
              outline=GOLD, width=3)
    d.arc([cx - 15, cy - hh * 0.62, cx + 15, cy + hh * 0.62],
          295, 65, fill=GOLD, width=8)
    d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=CYAN)
    # radiating lashes around the eye
    for deg in (215, 240, 265, 290, 315, 25, 50, 75, 100, 125, 150):
        a = math.radians(deg)
        ex = cx + math.cos(a) * w
        ey = cy + math.sin(a) * hh
        ox = cx + math.cos(a) * (w + 16)
        oy = cy + math.sin(a) * (hh + 16)
        d.line([ex, ey, ox, oy], fill=GOLD, width=3)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)


def draw_spiral(img, cx, cy, r, rot, alpha=1.0):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = []
    for i in range(90):
        th = rot + i * 0.085
        rr = r * (0.10 + 0.90 * i / 90.0)
        pts.append((cx + math.cos(th) * rr, cy + math.sin(th) * rr))
    d.line(pts, fill=GOLD, width=3)
    d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=CYAN)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)


def draw_hexagram(img, cx, cy, r, rot, alpha=1.0):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for off in (0.0, math.pi):
        pts = []
        for k in range(3):
            a = rot + off - math.pi / 2 + k * 2 * math.pi / 3
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
        d.polygon(pts, outline=GOLD, width=3)
    d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=CYAN)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)


def draw_crescent_sigil(img, cx, cy, r, rot, alpha=1.0):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.arc([cx - r, cy - r, cx + r, cy + r], rot + 40, rot + 320,
          fill=GOLD, width=11)
    # small star at the crescent's open side
    sx = cx + math.cos(math.radians(rot)) * r * 0.55
    sy = cy + math.sin(math.radians(rot)) * r * 0.55
    s = 9
    d.polygon([(sx, sy - s), (sx + s * 0.3, sy - s * 0.3), (sx + s, sy),
               (sx + s * 0.3, sy + s * 0.3), (sx, sy + s),
               (sx - s * 0.3, sy + s * 0.3), (sx - s, sy),
               (sx - s * 0.3, sy - s * 0.3)], fill=CYAN)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)


def draw_diamond_sigil(img, cx, cy, r, rot, alpha=1.0):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    a0 = math.radians(rot)
    pts = []
    for k in range(4):
        a = a0 + k * math.pi / 2
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    d.polygon(pts, outline=GOLD, width=3)
    pts2 = [(cx + (px - cx) * 0.5, cy + (py - cy) * 0.5) for px, py in pts]
    d.polygon(pts2, outline=GOLD_SOFT, width=2)
    d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=CYAN)
    if alpha < 1.0:
        fade_alpha(layer, alpha)
    img.alpha_composite(layer)


# ---------------------------------------------------------------- props
def draw_octa(d, cx, cy, s):
    d.polygon([(cx, cy - s), (cx + s * 0.62, cy), (cx, cy + s)],
              fill=CHROME_LT)
    d.polygon([(cx, cy - s), (cx, cy + s), (cx - s * 0.62, cy)],
              fill=CHROME_DK)
    d.line([(cx, cy - s), (cx + s * 0.62, cy), (cx, cy + s),
            (cx - s * 0.62, cy), (cx, cy - s)],
           fill=(255, 255, 255, 180), width=2)


def draw_spire(d, x, base_y, hgt, wdt):
    d.polygon([(x, base_y - hgt), (x + wdt, base_y), (x, base_y)],
              fill=(200, 208, 224, 255))
    d.polygon([(x, base_y - hgt), (x, base_y), (x - wdt, base_y)],
              fill=(120, 128, 150, 255))
    d.ellipse([x - 3, base_y - hgt - 3, x + 3, base_y - hgt + 3], fill=GOLD)


def draw_crystal(d, x, base_y, hgt, wdt, tint=(190, 235, 235, 255)):
    d.polygon([(x, base_y - hgt), (x + wdt, base_y), (x, base_y)],
              fill=tint)
    d.polygon([(x, base_y - hgt), (x, base_y), (x - wdt, base_y)],
              fill=(120, 150, 170, 255))
    d.line([(x, base_y - hgt), (x, base_y)], fill=GOLD, width=2)

# ---------------------------------------------------------------- traveller
def draw_traveller(img, x, base_y, h, pose="stand", arm="down",
                   staff=False, flare=0.0):
    """Hooded traveller silhouette. Identifying mark (fix 4): a small gold
    crescent clasp at the cloak's neck in EVERY shot; a glowing gold staff
    tip where he carries a staff. Silhouette otherwise unchanged."""
    d = ImageDraw.Draw(img)
    sh = 0.13 * h
    bw = 0.20 * h + flare
    if pose == "kneel":
        # crouched: shorter, wider cloak, hood bowed forward
        top_y = base_y - 0.62 * h
        sh = 0.17 * h
        bw = 0.30 * h
    else:
        top_y = base_y - 0.84 * h
    d.polygon([(x - sh, top_y), (x + sh, top_y),
               (x + bw, base_y), (x - bw, base_y)], fill=CLOAK)
    # hood: pointed cap + round hood + dark face + gold eyes
    if pose == "kneel":
        hx, hy = x + 0.04 * h, base_y - 0.66 * h
    else:
        hx, hy = x, base_y - 0.90 * h
    hr = 0.095 * h
    d.polygon([(hx - hr, hy), (hx + hr, hy), (hx, hy - hr * 1.5)], fill=CLOAK)
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=CLOAK)
    d.ellipse([hx - hr * 0.62, hy - hr * 0.45, hx + hr * 0.62, hy + hr * 0.55],
              fill=FACE)
    d.ellipse([hx - hr * 0.34 - 2, hy - hr * 0.10 - 2,
               hx - hr * 0.34 + 2, hy - hr * 0.10 + 2], fill=GOLD)
    d.ellipse([hx + hr * 0.34 - 2, hy - hr * 0.10 - 2,
               hx + hr * 0.34 + 2, hy - hr * 0.10 + 2], fill=GOLD)
    # gold crescent clasp at the cloak's neck — the traveller's mark
    cx, cy = x, top_y + 0.02 * h
    cr = max(3, int(0.028 * h))
    d.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=GOLD)
    d.ellipse([cx - cr + cr * 0.7, cy - cr, cx + cr + cr * 0.7, cy + cr],
              fill=CLOAK)
    # arms
    aw = max(3, int(0.035 * h))
    sx, sy = x + 0.08 * h, top_y + 0.06 * h
    if arm == "raised":
        d.line([sx, sy, x + 0.24 * h, top_y - 0.16 * h], fill=CLOAK, width=aw)
    elif arm == "reach":
        d.line([sx, sy, x + 0.16 * h, top_y - 0.32 * h], fill=CLOAK, width=aw)
    elif arm == "staff":
        d.line([sx, sy, x + 0.20 * h, top_y + 0.22 * h], fill=CLOAK, width=aw)
    elif arm == "kneel":
        d.line([sx, sy, x + 0.22 * h, top_y + 0.30 * h], fill=CLOAK, width=aw)
    # staff with glowing gold tip
    if staff:
        stx = x + 0.24 * h
        d.line([stx, base_y, stx, base_y - 1.02 * h],
               fill=(96, 74, 60, 255), width=4)
        tip_y = base_y - 1.02 * h
        paste_glow(img, stx, tip_y, (233, 190, 90), 64, power=2.0, alpha=0.9)
        d.ellipse([stx - 6, tip_y - 6, stx + 6, tip_y + 6], fill=GOLD)
    return (x, top_y)


# ---------------------------------------------------------------- scene bases
def build_bases():
    bases = []
    # --- shot 1 / 8: chrome ridge under the huge pink moon
    b1 = make_sky((24, 10, 48), (88, 32, 96), seed=SEED + 1, nstars=110,
                  blobs=[(120, 300, 260, (150, 60, 140), 0.26),
                         (430, 620, 300, (90, 50, 130), 0.22),
                         (270, 120, 200, (60, 40, 110), 0.18)])
    draw_moon(b1, 420, 118, 72, PINK[:3])
    d = ImageDraw.Draw(b1)
    draw_ridge(d, 905, 26, seed=SEED + 11)
    bases.append(b1)
    # --- shot 2: chrome temple
    b2 = make_sky((20, 12, 52), (80, 36, 100), seed=SEED + 2, nstars=100,
                  blobs=[(270, 420, 320, (120, 70, 150), 0.30),
                         (90, 150, 220, (60, 40, 110), 0.18)])
    d = ImageDraw.Draw(b2)
    draw_ridge(d, 920, 22, seed=SEED + 12)
    bases.append(b2)
    # --- shot 3: sigil constellation (constellation lines are static)
    b3 = make_sky((22, 10, 50), (84, 34, 98), seed=SEED + 3, nstars=110,
                  blobs=[(270, 200, 280, (130, 60, 140), 0.24),
                         (420, 700, 260, (80, 50, 120), 0.20)])
    d = ImageDraw.Draw(b3)
    rng = np.random.RandomState(SEED + 13)
    pts = []
    for _ in range(7):
        pts.append((int(rng.randint(60, 480)), int(rng.randint(40, 210))))
    d.line(pts, fill=(233, 190, 90, 150), width=2)
    for (px, py) in pts:
        d.ellipse([px - 3, py - 3, px + 3, py + 3], fill=GOLD)
    draw_ridge(d, 905, 24, seed=SEED + 13)
    bases.append(b3)
    # --- shot 4: star bridge over a nebula sea
    b4 = make_sky((20, 10, 48), (76, 30, 92), seed=SEED + 4, nstars=100,
                  blobs=[(120, 700, 300, (140, 60, 130), 0.30),
                         (430, 750, 280, (90, 60, 140), 0.26),
                         (270, 300, 240, (70, 45, 115), 0.18)])
    d = ImageDraw.Draw(b4)
    for (my, alpha) in ((780, 60), (830, 80), (880, 70)):
        d.ellipse([-80, my - 26, W + 80, my + 26],
                  fill=(150, 80, 150, alpha))
    bases.append(b4)
    # --- shot 5: the Oracle (denser starfield; foreground ridge + crystals)
    b5 = make_sky((18, 10, 46), (72, 30, 92), seed=SEED + 5, nstars=165,
                  blobs=[(270, 380, 340, (130, 70, 150), 0.30),
                         (80, 180, 220, (60, 40, 110), 0.18),
                         (460, 820, 260, (90, 50, 120), 0.20)])
    d = ImageDraw.Draw(b5)
    draw_ridge(d, 930, 30, seed=SEED + 15)
    for (cx, ch, cw) in [(70, 90, 16), (150, 64, 12), (420, 84, 14),
                         (490, 58, 11), (330, 48, 9), (230, 56, 10)]:
        draw_crystal(d, cx, 952, ch, cw)
    bases.append(b5)
    # --- shot 6: transformation
    b6 = make_sky((22, 10, 50), (86, 34, 98), seed=SEED + 6, nstars=110,
                  blobs=[(270, 420, 320, (140, 70, 140), 0.28),
                         (100, 800, 260, (80, 50, 120), 0.20)])
    d = ImageDraw.Draw(b6)
    draw_ridge(d, 925, 24, seed=SEED + 16)
    bases.append(b6)
    # --- shot 7: return (twin moons, five spires, foreground rocks)
    b7 = make_sky((26, 12, 52), (96, 44, 96), seed=SEED + 7, nstars=135,
                  blobs=[(270, 600, 320, (200, 120, 120), 0.26),
                         (90, 250, 220, (80, 50, 120), 0.18),
                         (450, 200, 200, (70, 60, 130), 0.16)])
    draw_moon(b7, 150, 130, 52, CREAM[:3])
    draw_moon(b7, 395, 95, 40, (170, 220, 235))
    d = ImageDraw.Draw(b7)
    draw_ridge(d, 912, 20, seed=SEED + 18)
    for (sx, sh, sw) in [(70, 240, 16), (150, 300, 20), (300, 200, 14),
                         (420, 330, 22), (495, 260, 17)]:
        draw_spire(d, sx, 905, sh, sw)
    # foreground rock silhouettes along the bottom edge
    rng = np.random.RandomState(SEED + 17)
    pts = [(0, H)]
    x = 0
    while x < W:
        pts.append((x, 952 - int(rng.randint(0, 34))))
        x += int(rng.randint(30, 64))
    pts.append((W, 952 - int(rng.randint(0, 34))))
    pts.append((W, H))
    d.polygon(pts, fill=(8, 6, 18, 255))
    bases.append(b7)
    # --- shot 8: closing echo of shot 1
    bases.append(b1)
    return bases

# ---------------------------------------------------------------- scenes
def s1(img, lt):
    """Hook — traveller on the ridge, golden wheel ignites above his hand."""
    u = lt / SCENE
    # wheel: ignites over the first 1.5 s, slow rotation, breathing glow
    appear = ss((lt - 0.3) / 1.2)
    pulse = 0.75 + 0.25 * math.sin(lt * 2.0)
    paste_glow(img, 235, 300, (233, 190, 90), 300, power=2.4,
               alpha=0.38 * appear * pulse)
    draw_wheel(img, 235, 300, 95, rot=lt * 0.15, alpha=appear)
    draw_traveller(img, 200, 870, 330, pose="stand", arm="raised")
    ta = ss((lt - 2.0) / 1.5)
    if ta > 0:
        draw_spaced_text(img, W // 2, 792, "ASTRAL AGE", TITLE_FONT, GOLD,
                         spacing=8, alpha=ta)
        draw_spaced_text(img, W // 2, 848, "A PILOT — ONE MINUTE OF STAR MAGIC",
                         SMALL_FONT, (240, 220, 190, 255), spacing=3, alpha=ta)


def s2(img, lt):
    """Chrome temple — octahedrons bob around a glowing portal arch;
    the traveller walks an eased bezier path toward it, staff in hand."""
    u = lt / SCENE
    cx, cy = 270, 430
    shimmer = 0.65 + 0.35 * math.sin(lt * 2.4)
    paste_glow(img, cx, cy, (233, 190, 90), 420, power=2.4, alpha=0.35 * shimmer)
    paste_glow(img, cx, cy, (126, 224, 220), 300, power=2.4, alpha=0.25 * shimmer)
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 150, cy - 170, cx + 150, cy + 170], outline=GOLD, width=5)
    d.ellipse([cx - 118, cy - 138, cx + 118, cy + 138], outline=CYAN, width=3)
    d.ellipse([cx - 118, cy - 138, cx + 118, cy + 138],
              outline=(233, 190, 90, 90), width=10)
    # bobbing octahedrons
    rng = np.random.RandomState(SEED + 22)
    for _ in range(5):
        ox = int(rng.randint(60, 480))
        oy = int(rng.randint(90, 420))
        ph = rng.uniform(0, 6.28)
        bob = math.sin(lt * 0.9 + ph) * 12
        draw_octa(d, ox, oy + bob, int(rng.choice([26, 32, 38])))
    # traveller walks a bezier toward the portal, growing as he nears
    e = ss(u)
    p0 = (110.0, 870.0)
    p1 = (190.0, 810.0)
    p2 = (272.0, 840.0)
    tx = (1 - e) ** 2 * p0[0] + 2 * (1 - e) * e * p1[0] + e * e * p2[0]
    ty = (1 - e) ** 2 * p0[1] + 2 * (1 - e) * e * p1[1] + e * e * p2[1]
    th = lerp(300, 340, e)
    draw_traveller(img, tx, ty, th, pose="stand", arm="staff", staff=True)


def s3(img, lt):
    """Sigil constellation — triangular seal fills the sky; beam from
    the traveller's hand to the seal."""
    u = lt / SCENE
    cx, cy = 270, 330
    appear = ss((lt - 0.4) / 1.2)
    paste_glow(img, cx, cy, (233, 190, 90), 380, power=2.4, alpha=0.35 * appear)
    draw_triangle_seal(img, cx, cy, 168, rot=lt * 0.08, alpha=appear)
    # beam from the raised hand to the seal, swelling mid-shot
    beam = ss((lt - 2.0) / 1.0) * (1.0 - ss((lt - 6.2) / 1.0))
    if beam > 0:
        hx, hy = 270 + 0.16 * 330, 870 - 0.84 * 330 - 0.32 * 330
        d = ImageDraw.Draw(img)
        for wdt, al in ((9, 0.25), (4, 0.8), (2, 1.0)):
            d.line([hx, hy, cx, cy], fill=(255, 220, 140, int(255 * al * beam)),
                   width=wdt)
        paste_glow(img, cx, cy, (255, 220, 140), 150, power=2.0, alpha=0.7 * beam)
    draw_traveller(img, 270, 870, 330, pose="stand", arm="reach")


def s4(img, lt):
    """Star bridge — traveller crosses a luminous golden arc over the
    nebula sea, chrome spheres orbiting below."""
    u = lt / SCENE
    e = ss(u)
    d = ImageDraw.Draw(img)
    # golden arc: upper half of an ellipse centred below the frame
    bbox = (-60, 660, 600, 1440)
    paste_glow(img, 270, 700, (233, 190, 90), 420, power=2.4, alpha=0.25)
    d.arc(bbox, 180, 360, fill=GOLD, width=7)
    d.arc(bbox, 180, 360, fill=(255, 230, 160, 200), width=2)
    # chrome spheres orbiting below the arc
    for k, (rr, spd, ph) in enumerate(((36, 0.30, 0.0), (27, 0.42, 2.1),
                                       (22, 0.55, 4.2))):
        a = math.radians(200 + (lt * spd * 57.3 + ph * 57.3) % 140)
        sx = 270 + math.cos(a) * 300
        sy = 1050 + math.sin(a) * 390
        paste_sphere(img, sx, sy, rr)
    # traveller walks the arc, staff in hand
    a = math.radians(lerp(205, 335, e))
    tx = 270 + math.cos(a) * 330
    ty = 1050 + math.sin(a) * 390
    draw_traveller(img, tx, ty, 320, pose="stand", arm="staff", staff=True)


def s5(img, lt):
    """The Oracle — ringed chrome sphere with an eye-sigil, layered glow,
    fanning rays, orbiting shards, crystal ridge, large kneeling traveller."""
    u = lt / SCENE
    cx, cy, r = 270, 380, 190
    # layered nested halos behind the sphere (fix 5: luminosity, not geometry)
    for size, al in ((560, 0.10), (440, 0.18), (340, 0.30), (260, 0.45)):
        paste_glow(img, cx, cy, (233, 190, 90), size, power=2.4, alpha=al)
    paste_glow(img, cx, cy, (126, 224, 220), 300, power=2.4, alpha=0.18)
    # light rays fanning from behind the sphere
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dl = ImageDraw.Draw(layer)
    for k in range(7):
        a = math.radians(-160 + k * 26.7)
        tipx = cx + math.cos(a) * 520
        tipy = cy + math.sin(a) * 520
        px = cx + math.cos(a + 0.045) * (r - 10)
        py = cy + math.sin(a + 0.045) * (r - 10)
        qx = cx + math.cos(a - 0.045) * (r - 10)
        qy = cy + math.sin(a - 0.045) * (r - 10)
        dl.polygon([(px, py), (qx, qy), (tipx, tipy)], fill=(255, 220, 140, 42))
    img.alpha_composite(layer)
    # the sphere + tilted ring
    paste_sphere(img, cx, cy, r)
    ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ring)
    dr.ellipse([cx - 300, cy - 52, cx + 300, cy + 52], outline=GOLD, width=5)
    dr.ellipse([cx - 300, cy - 52, cx + 300, cy + 52],
               outline=(126, 224, 220, 160), width=2)
    ring = ring.rotate(-12, resample=Image.BICUBIC, center=(cx, cy))
    img.alpha_composite(ring)
    # eye-sigil on the sphere + bloom halo around it (fix 5)
    paste_glow(img, cx, cy, (255, 220, 140), 190, power=2.0, alpha=0.45)
    draw_eye_sigil(img, cx, cy, 108, 46)
    # small orbiting chrome shards on a tilted ellipse
    for k in range(6):
        a = lt * 0.28 + k * math.pi / 3
        sx = cx + math.cos(a) * 275
        sy = cy + math.sin(a) * 88 - 30
        s = 13 + 6 * math.sin(a)
        d = ImageDraw.Draw(img)
        draw_octa(d, sx, sy, int(s))
    # kneeling traveller, ~1.5x the v1 figure, below the sphere
    draw_traveller(img, 270, 890, 300, pose="kneel", arm="kneel")


def s6(img, lt):
    """Transformation — swirling energy rings, four DIFFERENT sigils
    orbiting a light burst that peaks mid-shot."""
    u = lt / SCENE
    cx, cy = 270, 420
    burst = math.sin(math.pi * u)          # 0 -> 1 -> 0 across the shot
    # layered nested halos behind the burst (fix 5)
    for size, base in ((520, 0.14), (400, 0.26), (300, 0.38), (210, 0.55)):
        paste_glow(img, cx, cy, (233, 190, 90), size, power=2.4,
                   alpha=base * (0.35 + 0.65 * burst))
    paste_glow(img, cx, cy, (126, 224, 220), 260, power=2.4,
               alpha=0.22 * burst)
    # swirling energy rings
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dl = ImageDraw.Draw(layer)
    for rad, spd, col, wdt in ((200, 0.55, GOLD, 4), (262, -0.38, CYAN, 3),
                               (322, 0.22, GOLD_SOFT, 3)):
        dl.arc([cx - rad, cy - rad, cx + rad, cy + rad],
               math.degrees(lt * spd) % 360,
               math.degrees(lt * spd) % 360 + 250, fill=col, width=wdt)
    img.alpha_composite(layer)
    # four DIFFERENT orbiting sigils (fix 1): spiral, hexagram, crescent, diamond
    sigils = (draw_spiral, draw_hexagram, draw_crescent_sigil, draw_diamond_sigil)
    for k, fn in enumerate(sigils):
        a = lt * 0.35 + k * math.pi / 2
        sx = cx + math.cos(a) * 250
        sy = cy + math.sin(a) * 250
        if fn is draw_hexagram:
            # bloom halo around the brightest sigil (fix 5)
            paste_glow(img, sx, sy, (255, 220, 140), 170, power=2.0,
                       alpha=0.35 + 0.25 * burst)
        fn(img, sx, sy, 52, rot=lt * 0.5 + k)
    # central light burst core — soft radial falloff, not a hard disc
    core = int(26 + 70 * burst)
    paste_glow(img, cx, cy, (255, 240, 200), core * 2 + 140, power=1.6,
               alpha=0.95)
    d = ImageDraw.Draw(img)
    inner = max(8, int(core * 0.42))
    d.ellipse([cx - inner, cy - inner, cx + inner, cy + inner],
              fill=(255, 246, 220, 255))
    # traveller, arm raised, cloak flaring with the surge
    flare = 14 * math.sin(lt * 2.0) * burst + 6 * burst
    draw_traveller(img, 270, 870, 330, pose="stand", arm="raised", flare=flare)


def s7(img, lt):
    """Return — traveller with glowing staff walks under twin moons past
    chrome spires, through drifting mist."""
    u = lt / SCENE
    # low drifting mist bands across the lower third (fix 3)
    for k, (my, wdt, spd) in enumerate(((640, 420, 0.20), (720, 480, 0.13),
                                        (800, 440, 0.27))):
        drift = math.sin(lt * spd + k * 2.1) * 26
        mist = get_glow((190, 170, 220), 90, power=1.4)
        band = Image.new("RGBA", (W, 90), (0, 0, 0, 0))
        band.alpha_composite(mist.resize((wdt, 90)), (int(W // 2 - wdt // 2 + drift), 0))
        fade_alpha(band, 0.22)
        img.alpha_composite(band, (0, my))
    # walking traveller, larger, staff clearly visible (fix 3 + 4)
    bob = abs(math.sin(lt * 2.2)) * 6
    draw_traveller(img, 270, 880 - bob, 380, pose="stand", arm="staff",
                   staff=True)


def s8(img, lt):
    """Closing echo of shot 1 — ridge, pink moon, wheel, end card."""
    u = lt / SCENE
    appear = ss((lt - 0.2) / 1.2)
    pulse = 0.75 + 0.25 * math.sin(lt * 2.0)
    paste_glow(img, 235, 300, (233, 190, 90), 300, power=2.4,
               alpha=0.38 * appear * pulse)
    draw_wheel(img, 235, 300, 95, rot=lt * 0.12, alpha=appear)
    draw_traveller(img, 200, 870, 330, pose="stand", arm="raised")
    ta = ss((lt - 1.5) / 1.5)
    if ta > 0:
        draw_spaced_text(img, W // 2, 792, "ASTRAL AGE", TITLE_FONT, GOLD,
                         spacing=8, alpha=ta)
        draw_spaced_text(img, W // 2, 848,
                         "COMING SOON · AN ORIGINAL NEW AGE FANTASY",
                         TINY_FONT, (240, 220, 190, 255), spacing=1, alpha=ta)


SCENES = (s1, s2, s3, s4, s5, s6, s7, s8)
BASES = None

# ---------------------------------------------------------------- render
def render_scene(si, lt):
    img = BASES[si].copy()
    SCENES[si](img, lt)
    return img


def render_frame(f):
    t = f / FPS
    si = min(int(t // SCENE), len(SCENES) - 1)
    lt = t - si * SCENE
    if si < len(SCENES) - 1 and lt > SCENE - FADE:
        a = ss((lt - (SCENE - FADE)) / FADE)
        cur = render_scene(si, lt)
        nxt = render_scene(si + 1, lt - (SCENE - FADE))
        return Image.blend(cur, nxt, a)
    return render_scene(si, lt)


def main():
    global BASES
    print("building scene bases ...", flush=True)
    BASES = build_bases()
    out_path = os.path.join(HERE, "video.mp4")
    audio_path = os.path.join(HERE, "audio.wav")
    if not os.path.exists(audio_path):
        print("missing audio.wav — the pre-existing score is required",
              file=sys.stderr)
        return 1
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-framerate", str(FPS), "-i", "-",
        "-i", audio_path,
        "-vf", "scale=1080:1920:flags=lanczos",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", "-shortest", out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f in range(FRAMES):
            frame = render_frame(f)
            proc.stdin.write(frame.convert("RGB").tobytes())
            if f % 240 == 0:
                print(f"frame {f}/{FRAMES}", flush=True)
    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode != 0:
        print("ffmpeg failed", file=sys.stderr)
        return 1
    print(f"wrote {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
