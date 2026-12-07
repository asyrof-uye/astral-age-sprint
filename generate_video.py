#!/usr/bin/env python3
"""ASTRAL AGE — One Minute of Star Magic.
Original 80s New Age space-magic fantasy pilot, rendered frame by frame
with numpy + PIL (deterministic, seeded) and encoded with ffmpeg.
1080x1920 vertical, 24 fps, 60 s, 8 shots of 7.5 s.
"""
import math, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 576, 1024          # render size (overscan); ffmpeg upscales to 1080x1920
VW, VH = 540, 960         # camera window
FPS = 24
DUR = 60.0
NFRAMES = int(FPS * DUR)
NSHOTS = 8
SHOT_LEN = DUR / NSHOTS    # 7.5 s

GOLD = (255, 214, 138)
CYAN = (120, 230, 255)
MAGENTA = (255, 110, 200)
VIOLET = (150, 110, 255)
INK = (13, 10, 36)

# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x

def ease_in_out(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)

def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) * (1 - x)

def ease_in(x):
    x = clamp(x)
    return x * x

def smooth(x):
    return x * x * (3 - 2 * x)

def bez2(p0, p1, p2, t):
    """Quadratic bezier point."""
    u = 1 - t
    return (u*u*p0[0] + 2*u*t*p1[0] + t*t*p2[0],
            u*u*p0[1] + 2*u*t*p1[1] + t*t*p2[1])

def bez2_tangent(p0, p1, p2, t):
    u = 1 - t
    return (2*u*(p1[0]-p0[0]) + 2*t*(p2[0]-p1[0]),
            2*u*(p1[1]-p0[1]) + 2*t*(p2[1]-p1[1]))

# ---------------------------------------------------------------- gradients
def vgrad(w, h, stops):
    """Vertical gradient. stops: list of (pos0..1, (r,g,b))."""
    ys = np.linspace(0, 1, h, dtype=np.float32)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        vals = np.array([s[1][c] for s in stops], dtype=np.float32)
        pos = np.array([s[0] for s in stops], dtype=np.float32)
        arr[:, :, c] = np.interp(ys, pos, vals)[:, None]
    return Image.fromarray(arr.astype(np.uint8), "RGB")

def radial_glow(size, color, inner_alpha=255):
    """Soft radial glow disc, RGBA."""
    s = size
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    cx = cy = s / 2.0
    r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (s / 2.0)
    a = np.clip(1 - r, 0, 1) ** 2.2 * inner_alpha
    img = np.zeros((s, s, 4), dtype=np.uint8)
    img[..., 0], img[..., 1], img[..., 2] = color
    img[..., 3] = a.astype(np.uint8)
    return Image.fromarray(img, "RGBA")

# ---------------------------------------------------------------- nebula
def nebula_layer(seed, w, h, palette, nblobs=46):
    """Soft cloudy nebula on transparent layer."""
    rng = random.Random(seed)
    small = Image.new("RGBA", (w // 3, h // 3), (0, 0, 0, 0))
    d = ImageDraw.Draw(small)
    for _ in range(nblobs):
        x = rng.uniform(0, small.width)
        y = rng.uniform(0, small.height)
        rx = rng.uniform(18, 70)
        ry = rng.uniform(10, 42)
        col = rng.choice(palette)
        a = rng.randint(28, 70)
        d.ellipse([x - rx, y - ry, x + rx, y + ry], fill=col + (a,))
    small = small.filter(ImageFilter.GaussianBlur(14))
    return small.resize((w, h), Image.BICUBIC)

def make_stars(seed, n, w, h, ymax=None):
    rng = random.Random(seed)
    stars = []
    for _ in range(n):
        stars.append((rng.uniform(0, w), rng.uniform(0, ymax or h),
                      rng.uniform(0.6, 2.2), rng.uniform(0, 6.28),
                      rng.choice([(255, 255, 255), (200, 225, 255),
                                  (255, 230, 190), (190, 240, 255)])))
    return stars

def draw_stars(img, stars, t, base_alpha=200):
    """Draw twinkling stars via an RGBA overlay (alpha-safe on RGB base)."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for (x, y, r, ph, col) in stars:
        tw = 0.55 + 0.45 * math.sin(t * 1.7 + ph)
        a = int(base_alpha * tw)
        if r > 1.6:
            d.line([x - r * 2.2, y, x + r * 2.2, y], fill=col + (int(a * 0.45),), width=1)
            d.line([x, y - r * 2.2, x, y + r * 2.2], fill=col + (int(a * 0.45),), width=1)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))
    base = img.convert("RGBA")
    base.alpha_composite(overlay)
    return base.convert("RGB")

# ---------------------------------------------------------------- chrome
def chrome_sphere(size, tint=(210, 225, 255)):
    """Pre-rendered chrome sphere with specular highlight, RGBA."""
    s = size
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    cx = cy = s / 2.0
    dx = (xx - cx) / (s / 2.0)
    dy = (yy - cy) / (s / 2.0)
    r2 = dx * dx + dy * dy
    mask = r2 <= 1.0
    # vertical metallic gradient + fresnel rim
    base = 0.25 + 0.75 * np.clip(1 - dy * 0.5 - 0.2, 0, 1)
    spec = np.exp(-(((dx - 0.38) ** 2 + (dy + 0.42) ** 2) / 0.045))
    rim = np.clip((np.sqrt(np.clip(r2, 0, 1)) - 0.82) / 0.18, 0, 1) ** 2
    shade = np.clip(base + spec * 0.9 + rim * 0.35 - 0.12, 0, 1.15)
    img = np.zeros((s, s, 4), dtype=np.uint8)
    for c in range(3):
        img[..., c] = np.clip(shade * tint[c], 0, 255).astype(np.uint8)
    img[..., 3] = (mask * 255).astype(np.uint8)
    # soft edge
    out = Image.fromarray(img, "RGBA")
    return out

def chrome_poly(img, pts, light_from="left"):
    """Flat chrome polygon: vertical silver gradient clipped to the polygon."""
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    grad = np.zeros((img.size[1], img.size[0], 3), dtype=np.uint8)
    ys = np.linspace(0, 1, img.size[1])
    top = np.array([235, 242, 255], dtype=np.float32)
    mid = np.array([140, 155, 190], dtype=np.float32)
    bot = np.array([70, 80, 120], dtype=np.float32)
    col = np.where((ys < 0.5)[:, None],
                   top + (mid - top) * (ys / 0.5)[:, None],
                   mid + (bot - mid) * ((ys - 0.5) / 0.5)[:, None])
    grad[:] = col[:, None, :].astype(np.uint8)
    gimg = Image.fromarray(grad, "RGB")
    img.paste(gimg, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.line(pts + [pts[0]], fill=(255, 255, 255, 160), width=2)
    return img

# ---------------------------------------------------------------- sigil
def make_sigil(size, seed=7, color=GOLD, accent=CYAN):
    """Glowing rune wheel, RGBA."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = s / 2.0
    R = s * 0.46
    rng = random.Random(seed)
    d.ellipse([c - R, c - R, c + R, c + R], outline=color + (255,), width=4)
    d.ellipse([c - R * 0.78, c - R * 0.78, c + R * 0.78, c + R * 0.78],
              outline=color + (200,), width=2)
    d.ellipse([c - R * 0.30, c - R * 0.30, c + R * 0.30, c + R * 0.30],
              outline=accent + (220,), width=3)
    for k in range(8):
        a = k * math.pi / 4 + 0.12
        x1, y1 = c + math.cos(a) * R * 0.30, c + math.sin(a) * R * 0.30
        x2, y2 = c + math.cos(a) * R * 0.78, c + math.sin(a) * R * 0.78
        d.line([x1, y1, x2, y2], fill=color + (220,), width=3)
        # rune tick near the rim
        mx, my = c + math.cos(a) * R * 0.90, c + math.sin(a) * R * 0.90
        r = 7
        d.ellipse([mx - r, my - r, mx + r, my + r], fill=accent + (255,))
    for k in range(8):
        a = k * math.pi / 4 + math.pi / 8
        x1, y1 = c + math.cos(a) * R * 0.55, c + math.sin(a) * R * 0.55
        x2, y2 = c + math.cos(a + 0.35) * R * 0.62, c + math.sin(a + 0.35) * R * 0.62
        d.line([x1, y1, x2, y2], fill=color + (160,), width=2)
    # centre star
    for k in range(5):
        a = -math.pi / 2 + k * 2 * math.pi / 5
        x, y = c + math.cos(a) * R * 0.22, c + math.sin(a) * R * 0.22
        a2 = a + 2 * math.pi / 5
        x2, y2 = c + math.cos(a2) * R * 0.22, c + math.sin(a2) * R * 0.22
        d.line([x, y, x2, y2], fill=accent + (230,), width=3)
    return img

def add_glow(img, layer, blur=18, strength=1.0):
    """Screen-add a blurred copy of `layer` onto `img` (both RGBA/RGB)."""
    glow = layer.filter(ImageFilter.GaussianBlur(blur))
    if strength != 1.0:
        a = glow.split()[3].point(lambda v: int(v * strength))
        glow.putalpha(a)
    base = img.convert("RGBA")
    base.alpha_composite(glow)
    return base.convert("RGB")

# ---------------------------------------------------------------- traveller
def traveller_figure(scale=1.0, arm="down", staff=False, cloak_sway=0.0):
    """Hooded traveller silhouette, RGBA. Height ~ 300*scale px.
    Returns (image, (hand_x, hand_y)) in local coords."""
    S = scale
    hgt = int(300 * S)
    wdt = int(170 * S)
    img = Image.new("RGBA", (wdt, hgt), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = wdt / 2.0
    # --- cloak body: bezier-ish outline, hem swaying with cloak_sway
    top_y = 62 * S
    hem_y = 292 * S
    sway = cloak_sway * 14 * S
    left, right = [], []
    for i in range(13):
        t = i / 12.0
        y = top_y + (hem_y - top_y) * t
        half = (26 + 34 * t * t) * S + math.sin(t * 3.1) * 2 * S
        hem_flare = sway * math.sin(t * 2.4)
        left.append((cx - half + hem_flare * t, y))
        right.append((cx + half + hem_flare * t, y))
    body = left + list(reversed(right))
    # rim light: same shape shifted, gold, drawn first
    rim = [(x + 3.5 * S, y - 2 * S) for (x, y) in body]
    d.polygon(rim, fill=(255, 205, 120, 255))
    d.polygon(body, fill=(16, 12, 44, 255))
    # cloak fold lines
    for fx in (-0.45, 0.0, 0.45):
        x0 = cx + fx * 40 * S
        d.line([x0, top_y + 30 * S, x0 + fx * 12 * S + sway * 0.4, hem_y - 8 * S],
               fill=(38, 30, 80, 255), width=max(1, int(2 * S)))
    # --- hood: pointed cowl
    hood = []
    for i in range(25):
        a = math.pi * i / 24.0
        x = cx + math.cos(a) * 34 * S
        y = 34 * S + math.sin(a) * 30 * S
        hood.append((x, y))
    hood.append((cx + 4 * S, -2 * S))  # pointed tip
    d.polygon(hood, fill=(16, 12, 44, 255))
    # face shadow + glowing eyes
    d.ellipse([cx - 15 * S, 22 * S, cx + 15 * S, 52 * S], fill=(5, 3, 16, 255))
    for ex in (-6, 6):
        d.ellipse([cx + ex * S - 2.2 * S, 34 * S, cx + ex * S + 2.2 * S, 38.5 * S],
                  fill=(255, 214, 138, 255))
    # --- arm
    hand = None
    if arm == "up":
        sx, sy = cx + 24 * S, top_y + 22 * S
        ex, ey = cx + 62 * S, top_y - 46 * S
        d.line([sx, sy, ex, ey], fill=(16, 12, 44, 255), width=int(13 * S))
        d.ellipse([ex - 7 * S, ey - 7 * S, ex + 7 * S, ey + 7 * S], fill=(16, 12, 44, 255))
        hand = (ex, ey)
    elif arm == "reach":
        sx, sy = cx + 24 * S, top_y + 22 * S
        ex, ey = cx + 58 * S, top_y - 8 * S
        d.line([sx, sy, ex, ey], fill=(16, 12, 44, 255), width=int(13 * S))
        d.ellipse([ex - 7 * S, ey - 7 * S, ex + 7 * S, ey + 7 * S], fill=(16, 12, 44, 255))
        hand = (ex, ey)
    else:
        sx, sy = cx + 26 * S, top_y + 26 * S
        ex, ey = cx + 34 * S, top_y + 92 * S
        d.line([sx, sy, ex, ey], fill=(16, 12, 44, 255), width=int(12 * S))
        hand = (ex, ey)
    if staff:
        sx = cx + 40 * S
        d.line([sx, top_y + 10 * S, sx, hem_y - 6 * S], fill=(90, 70, 40, 255),
               width=max(2, int(4 * S)))
        orb = radial_glow(int(44 * S), CYAN)
        img.paste(orb, (int(sx - 22 * S), int(top_y - 16 * S)), orb)
        d.ellipse([sx - 6 * S, top_y + 2 * S, sx + 6 * S, top_y + 14 * S],
                  fill=(200, 245, 255, 255))
    return img, hand

# ---------------------------------------------------------------- titles
def letterspaced_text(draw, xy, text, font, fill, spacing=6):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + spacing
    return x

def title_block(img, text, sub, t, fade_in=(0.15, 0.5), y_frac=0.80):
    """Gold serif title with glow, fading in over t in fade_in range."""
    a = clamp((t - fade_in[0]) / (fade_in[1] - fade_in[0]))
    if a <= 0:
        return img
    base = img.convert("RGBA")
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    try:
        f_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 54)
        f_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    except Exception:
        f_big = ImageFont.load_default()
        f_small = ImageFont.load_default()
    # measure
    wsum = sum(d.textlength(c, font=f_big) + 8 for c in text)
    x0 = (img.width - wsum) // 2
    y0 = int(img.height * y_frac)
    glow_l = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_l)
    letterspaced_text(gd, (x0, y0), text, f_big, (255, 200, 110, int(230 * a)), 8)
    glow_l = glow_l.filter(ImageFilter.GaussianBlur(10))
    base.alpha_composite(glow_l)
    d2 = ImageDraw.Draw(base)
    letterspaced_text(d2, (x0, y0), text, f_big, (255, 232, 180, int(255 * a)), 8)
    # underline flourish
    d2.line([x0 + 10, y0 + 66, x0 + wsum - 10, y0 + 66], fill=(255, 200, 110, int(200 * a)), width=2)
    if sub:
        sw = d2.textlength(sub, font=f_small)
        d2.text(((img.width - sw) / 2, y0 + 78), sub, font=f_small,
                fill=(210, 225, 255, int(235 * a)))
    return base.convert("RGB")

# ---------------------------------------------------------------- shared assets
NEB_PALETTE = [(150, 80, 220), (255, 90, 180), (60, 140, 255), (255, 150, 90)]
NEB1 = nebula_layer(11, 640, 1120, NEB_PALETTE)
NEB2 = nebula_layer(23, 640, 1120, [(90, 60, 200), (40, 120, 255), (255, 80, 140)])
STARS = make_stars(42, 220, W, H)
SPHERE_BIG = chrome_sphere(300)
SPHERE_MED = chrome_sphere(150)
SPHERE_SML = chrome_sphere(80)
SIGIL = make_sigil(420, seed=7)
SIGIL_SML = make_sigil(200, seed=9)

GRADS = [
    [(0.0, (8, 6, 30)), (0.55, (38, 18, 78)), (0.8, (96, 34, 110)), (1.0, (20, 8, 44))],
    [(0.0, (6, 8, 34)), (0.5, (26, 24, 88)), (0.8, (80, 40, 120)), (1.0, (16, 10, 40))],
    [(0.0, (10, 6, 40)), (0.5, (44, 20, 96)), (0.8, (120, 50, 110)), (1.0, (22, 10, 48))],
    [(0.0, (6, 10, 36)), (0.5, (24, 30, 96)), (0.8, (70, 60, 140)), (1.0, (14, 12, 44))],
    [(0.0, (12, 8, 44)), (0.5, (50, 22, 90)), (0.8, (110, 44, 100)), (1.0, (24, 10, 46))],
    [(0.0, (8, 6, 36)), (0.5, (40, 18, 92)), (0.8, (130, 60, 90)), (1.0, (20, 10, 42))],
    [(0.0, (10, 10, 40)), (0.55, (52, 30, 88)), (0.8, (140, 80, 110)), (1.0, (26, 12, 44))],
    [(0.0, (8, 6, 30)), (0.55, (38, 18, 78)), (0.8, (96, 34, 110)), (1.0, (20, 8, 44))],
]
BG = [vgrad(W, H, g) for g in GRADS]

def sky(shot, t):
    """Base sky: gradient + drifting nebula + stars."""
    img = BG[shot].copy()
    drift = math.sin(t * 0.35) * 18
    neb = NEB1.crop((int(32 + drift * 0.4), int(48 + math.sin(t * 0.22) * 10),
                     int(32 + drift * 0.4) + W, int(48 + math.sin(t * 0.22) * 10) + H))
    img.paste(neb, (0, 0), neb)
    neb2 = NEB2.crop((int(20 - drift * 0.3), int(30 - math.sin(t * 0.18) * 8),
                      int(20 - drift * 0.3) + W, int(30 - math.sin(t * 0.18) * 8) + H))
    img.paste(neb2, (0, 0), neb2)
    img = draw_stars(img, STARS, t)
    return img.convert("RGB")

def ridge(img, y, color=(24, 18, 58)):
    """Chrome ridge silhouette along the bottom."""
    d = ImageDraw.Draw(img)
    pts = [(0, H)]
    for i in range(25):
        x = i * W / 24.0
        yy = y + math.sin(i * 0.9) * 14 + math.sin(i * 2.3) * 6
        pts.append((x, yy))
    pts.append((W, H))
    d.polygon(pts, fill=color)
    # chrome edge highlight
    for i in range(24):
        x0 = i * W / 24.0
        x1 = (i + 1) * W / 24.0
        y0 = y + math.sin(i * 0.9) * 14 + math.sin(i * 2.3) * 6
        y1 = y + math.sin((i + 1) * 0.9) * 14 + math.sin((i + 1) * 2.3) * 6
        d.line([x0, y0, x1, y1], fill=(200, 220, 255), width=2)
    return img

def place_traveller(img, fig, x, y_bottom):
    """Paste traveller figure so its feet sit at y_bottom."""
    img.paste(fig, (int(x - fig.width / 2), int(y_bottom - fig.height)), fig)
    return img

# ---------------------------------------------------------------- shots
def shot0(t):
    """Hook: traveller on ridge, sigil ignites above raised hand."""
    img = sky(0, t)
    # huge moon-planet, fully in frame
    moon = radial_glow(320, (255, 190, 220))
    img.paste(moon, (300, 70), moon)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([330, 100, 560, 330], fill=(235, 200, 225, 255))
    d.ellipse([348, 118, 542, 312], fill=(255, 225, 240, 255))
    d.ellipse([385, 155, 430, 200], fill=(215, 180, 205, 255))
    d.ellipse([480, 235, 525, 280], fill=(220, 185, 210, 255))
    ridge(img, 880)
    # traveller, arm raised, centre-left
    sway = math.sin(t * 1.1)
    fig, hand = traveller_figure(scale=1.05, arm="up", cloak_sway=sway)
    fx, fy = 250, 872
    place_traveller(img, fig, fx, fy)
    hx, hy = fx - fig.width / 2 + hand[0], fy - fig.height + hand[1]
    # sigil igniting just above the hand: grows + spins in
    grow = ease_out(t / 0.45)
    sig = SIGIL_SML.resize((int(200 * max(grow, 0.05)),) * 2)
    sig = sig.rotate(t * 40, resample=Image.BICUBIC, expand=False)
    img.paste(sig, (int(hx - sig.width / 2), int(hy - 130 - sig.height / 2)), sig)
    glow = radial_glow(int(300 * grow + 40), GOLD)
    img.paste(glow, (int(hx - glow.width / 2), int(hy - 130 - glow.height / 2)), glow)
    img = add_glow(img, sig, blur=12)
    img = title_block(img, "ASTRAL AGE", "A PILOT  ·  ONE MINUTE OF STAR MAGIC", t, (0.35, 0.7), 0.82)
    return img

def shot1(t):
    """Chrome temple: floating geometry + glowing portal arch."""
    img = sky(1, t)
    d = ImageDraw.Draw(img)
    # portal arch (glowing ring, top half)
    cx, cy, R = W / 2, 640, 210
    arch = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ad = ImageDraw.Draw(arch)
    ad.ellipse([cx - R, cy - R, cx + R, cy + R], outline=GOLD + (255,), width=8)
    ad.ellipse([cx - R * 0.82, cy - R * 0.82, cx + R * 0.82, cy + R * 0.82],
               outline=CYAN + (200,), width=3)
    img = add_glow(img, arch, blur=22)
    base = img.convert("RGBA")
    base.alpha_composite(arch)
    img = base.convert("RGB")
    # portal interior shimmer
    inner = radial_glow(300, (140, 90, 255))
    img.paste(inner, (int(cx - 150), int(cy - 150)), inner)
    # floating chrome octahedrons (diamonds) bobbing
    for k, (ox, oy, s, ph) in enumerate([(110, 260, 74, 0.0), (470, 210, 56, 1.4),
                                          (90, 520, 46, 2.6), (490, 470, 64, 3.9),
                                          (300, 150, 40, 5.1)]):
        bob = math.sin(t * 1.3 + ph) * 12
        pts = [(ox, oy + bob - s), (ox + s * 0.7, oy + bob),
               (ox, oy + bob + s), (ox - s * 0.7, oy + bob)]
        chrome_poly(img, pts)
        d2 = ImageDraw.Draw(img)
        d2.line([ox, oy + bob - s, ox, oy + bob + s], fill=(255, 255, 255, 120), width=1)
    ridge(img, 900)
    # traveller walking toward the arch along an eased path
    px = bez2((90, 905), (280, 880), (288, 700), ease_in_out(t))[0]
    py = bez2((90, 905), (280, 880), (288, 700), ease_in_out(t))[1]
    fig, _ = traveller_figure(scale=0.95, arm="down", cloak_sway=math.sin(t * 2.2))
    place_traveller(img, fig, px, py)
    return img

def shot2(t):
    """Sigil constellation: giant rotating wheel in the sky."""
    img = sky(2, t)
    # constellation lines connecting bright stars
    pts = [(90, 180), (210, 120), (330, 200), (470, 130), (520, 260), (400, 320), (240, 300), (120, 280)]
    d = ImageDraw.Draw(img, "RGBA")
    for a, b in zip(pts, pts[1:] + [pts[0]]):
        d.line([a, b], fill=(150, 220, 255, 110), width=2)
    for (x, y) in pts:
        g = radial_glow(26, (200, 240, 255))
        img.paste(g, (int(x - 13), int(y - 13)), g)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(255, 255, 255, 255))
    # giant sigil wheel, slowly rotating, upper centre
    sig = SIGIL.rotate(t * 14, resample=Image.BICUBIC, expand=False)
    img.paste(sig, (int(W / 2 - 210), 330), sig)
    img = add_glow(img, sig, blur=20)
    ridge(img, 905)
    fig, hand = traveller_figure(scale=0.95, arm="reach", cloak_sway=math.sin(t * 1.4))
    fx, fy = 300, 898
    place_traveller(img, fig, fx, fy)
    hx, hy = fx - fig.width / 2 + hand[0], fy - fig.height + hand[1]
    # beam from hand to the wheel
    d2 = ImageDraw.Draw(img, "RGBA")
    d2.line([hx, hy, W / 2, 540], fill=(255, 220, 150, int(90 + 60 * math.sin(t * 3))), width=3)
    return img

def shot3(t):
    """Star bridge: traveller crosses a luminous arc over a nebula sea."""
    img = sky(3, t)
    d = ImageDraw.Draw(img, "RGBA")
    # nebula sea at the bottom, top edge faded in with a vertical alpha ramp
    sea = nebula_layer(55, W, 384, [(255, 90, 180), (60, 140, 255), (150, 80, 220)])
    ramp = np.linspace(0, 1, 384, dtype=np.float32) ** 1.4
    a = sea.split()[3]
    a = Image.fromarray((np.array(a, dtype=np.float32) * ramp[:, None]).astype(np.uint8))
    sea.putalpha(a)
    img.paste(sea, (0, 640), sea)
    # orbiting chrome spheres FIRST, so the glowing bridge reads over them
    for k in range(3):
        ang = t * 0.7 + k * 2.09 + 1.2
        ox = W / 2 + math.cos(ang) * 170
        oy = 820 + math.sin(ang) * 55
        s = SPHERE_SML if k != 1 else SPHERE_MED
        img.paste(s, (int(ox - s.width / 2), int(oy - s.height / 2)), s)
    # the bridge: glowing bezier arc, higher and thicker so it reads
    p0, p1, p2 = (30, 900), (288, 470), (546, 880)
    bridge = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(bridge)
    prev = p0
    for i in range(1, 41):
        pt = bez2(p0, p1, p2, i / 40.0)
        bd.line([prev, pt], fill=(255, 220, 150, 255), width=11)
        prev = pt
    img = add_glow(img, bridge, blur=16)
    base = img.convert("RGBA")
    base.alpha_composite(bridge)
    img = base.convert("RGB")
    # bridge planks of light
    d2 = ImageDraw.Draw(img, "RGBA")
    for i in range(9):
        pt = bez2(p0, p1, p2, i / 8.0)
        d2.line([pt[0] - 18, pt[1] + 10, pt[0] + 18, pt[1] + 10], fill=(255, 240, 200, 220), width=4)
    # traveller crossing along the arc, tangent rotation
    tt = ease_in_out(t)
    pos = bez2(p0, p1, p2, tt)
    tan = bez2_tangent(p0, p1, p2, tt)
    ang = math.degrees(math.atan2(tan[1], tan[0]))
    fig, _ = traveller_figure(scale=1.0, arm="down", cloak_sway=math.sin(t * 2.6))
    fig = fig.rotate(-ang * 0.12, resample=Image.BICUBIC, expand=True)
    place_traveller(img, fig, pos[0], pos[1] + 6)
    return img

def shot4(t):
    """The Oracle: huge chrome sphere with rings, traveller kneeling."""
    img = sky(4, t)
    cx, cy = W / 2, 430
    # halo + rings
    halo = radial_glow(560, (190, 160, 255))
    img.paste(halo, (int(cx - 280), int(cy - 280)), halo)
    d = ImageDraw.Draw(img, "RGBA")
    for ry, col, wd in [(330, (255, 210, 140, 220), 6), (380, (120, 230, 255, 160), 4)]:
        d.ellipse([cx - ry, cy - 52, cx + ry, cy + 52], outline=col, width=wd)
    img.paste(SPHERE_BIG, (int(cx - 150), int(cy - 150)), SPHERE_BIG)
    # eye-sigil on the sphere
    eye = make_sigil(120, seed=3, color=(255, 220, 150))
    eye = eye.rotate(t * 20, resample=Image.BICUBIC)
    img.paste(eye, (int(cx - 60), int(cy - 60)), eye)
    # light rays from the sphere
    for k in range(7):
        a = -math.pi * 0.85 + k * math.pi * 0.28
        x2 = cx + math.cos(a) * 420
        y2 = cy + math.sin(a) * 420
        d.line([cx, cy, x2, y2], fill=(255, 220, 160, 42), width=5)
    ridge(img, 900)
    # kneeling traveller: shorter figure, bowed (scale y compressed)
    fig, _ = traveller_figure(scale=0.8, arm="down", cloak_sway=0.0)
    fig = fig.resize((fig.width, int(fig.height * 0.78)))
    place_traveller(img, fig, 288, 895)
    return img

def shot5(t):
    """Transformation: swirling energy, orbiting sigils, light burst."""
    img = sky(5, t)
    cx, cy = W / 2, 520
    # swirling rings
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(3):
        rr = 130 + k * 70 + math.sin(t * 2 + k) * 14
        a0 = t * (1.2 + k * 0.5)
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr],
              start=math.degrees(a0), end=math.degrees(a0) + 200,
              fill=(255, 200, 120, 200), width=5)
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr],
              start=math.degrees(a0) + 220, end=math.degrees(a0) + 320,
              fill=(120, 230, 255, 170), width=4)
    # orbiting small sigils
    for k in range(4):
        ang = t * 1.1 + k * math.pi / 2
        ox = cx + math.cos(ang) * 190
        oy = cy + math.sin(ang) * 150
        s = SIGIL_SML.rotate(t * 60 + k * 40, resample=Image.BICUBIC)
        img.paste(s, (int(ox - 100), int(oy - 100)), s)
    # central burst, peaking at t=0.5
    burst = math.exp(-((t - 0.5) ** 2) / 0.03)
    glow = radial_glow(int(420 + burst * 260), (255, 220, 160))
    img.paste(glow, (int(cx - glow.width / 2), int(cy - glow.height / 2)), glow)
    ridge(img, 905)
    fig, _ = traveller_figure(scale=1.0, arm="up", cloak_sway=math.sin(t * 3.0) * 1.6)
    place_traveller(img, fig, cx, 898)
    return img

def shot6(t):
    """Return: traveller with staff under twin moons, pastel dawn."""
    img = sky(6, t)
    d = ImageDraw.Draw(img, "RGBA")
    for (mx, my, r, col) in [(150, 170, 62, (255, 235, 210)), (430, 120, 44, (200, 230, 255))]:
        g = radial_glow(int(r * 3.2), col)
        img.paste(g, (int(mx - g.width / 2), int(my - g.height / 2)), g)
        d.ellipse([mx - r, my - r, mx + r, my + r], fill=col + (255,))
        d.ellipse([mx - r * 0.55, my - r * 0.4, mx - r * 0.1, my + r * 0.1], fill=(225, 205, 190, 255))
    # distant chrome spires
    for (sx, sy, sh) in [(70, 700, 210), (500, 720, 180), (430, 760, 130), (150, 770, 120)]:
        chrome_poly(img, [(sx - 26, 900), (sx, sy), (sx + 26, 900)])
    ridge(img, 900)
    # traveller walking left->right along an eased path, staff in hand
    px = 120 + ease_in_out(t) * 330
    py = 895 - math.sin(t * math.pi) * 8
    fig, _ = traveller_figure(scale=0.92, arm="down", staff=True,
                              cloak_sway=math.sin(t * 2.4))
    place_traveller(img, fig, px, py)
    return img

def shot7(t):
    """Closing echo of the opening: traveller turns, sigil reignites."""
    img = sky(7, t)
    moon = radial_glow(320, (255, 190, 220))
    img.paste(moon, (300, 70), moon)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([330, 100, 560, 330], fill=(235, 200, 225, 255))
    d.ellipse([348, 118, 542, 312], fill=(255, 225, 240, 255))
    d.ellipse([385, 155, 430, 200], fill=(215, 180, 205, 255))
    d.ellipse([480, 235, 525, 280], fill=(220, 185, 210, 255))
    ridge(img, 880)
    sway = math.sin(t * 1.1)
    fig, hand = traveller_figure(scale=1.05, arm="up", cloak_sway=sway)
    fx, fy = 250, 872
    place_traveller(img, fig, fx, fy)
    hx, hy = fx - fig.width / 2 + hand[0], fy - fig.height + hand[1]
    grow = ease_out(t / 0.4)
    sig = SIGIL_SML.resize((int(200 * max(grow, 0.05)),) * 2)
    sig = sig.rotate(-t * 40, resample=Image.BICUBIC, expand=False)
    img.paste(sig, (int(hx - sig.width / 2), int(hy - 130 - sig.height / 2)), sig)
    glow = radial_glow(int(300 * grow + 40), GOLD)
    img.paste(glow, (int(hx - glow.width / 2), int(hy - 130 - glow.height / 2)), glow)
    img = add_glow(img, sig, blur=12)
    # end card
    img = title_block(img, "ASTRAL AGE", "COMING SOON  ·  AN ORIGINAL NEW AGE FANTASY", t, (0.45, 0.8), 0.80)
    return img

SHOTS = [shot0, shot1, shot2, shot3, shot4, shot5, shot6, shot7]

def frame_at(time_s):
    """Render one frame at absolute time, with eased crossfades at shot cuts."""
    idx = min(int(time_s // SHOT_LEN), NSHOTS - 1)
    local = (time_s - idx * SHOT_LEN) / SHOT_LEN
    img = SHOTS[idx](local)
    # crossfade 0.5 s into the next shot
    cut = SHOT_LEN - 0.5
    if idx < NSHOTS - 1 and time_s % SHOT_LEN > cut:
        a = ease_in_out(((time_s % SHOT_LEN) - cut) / 0.5)
        nxt = SHOTS[idx + 1](0.0)
        img = Image.blend(img, nxt, a)
    # damped camera: slow push-in crop from the overscan frame
    zoom = 1.0 + 0.03 * math.sin(time_s * 0.05)
    cw, ch = int(VW * zoom), int(VH * zoom)
    cx = (W - cw) // 2 + int(math.sin(time_s * 0.11) * 8)
    cy = (H - ch) // 2 + int(math.cos(time_s * 0.09) * 6)
    img = img.crop((cx, cy, cx + cw, cy + ch)).resize((VW, VH), Image.LANCZOS)
    return img

# ---------------------------------------------------------------- audio
def synth_audio(path, dur=DUR, sr=44100):
    """Original synth-pad drone + slow pentatonic arpeggio. No samples."""
    n = int(sr * dur)
    t = np.arange(n, dtype=np.float32) / sr
    # one chord per shot (7.5 s each): Am9 Fmaj7 Cmaj7 Gadd9 Em7 Dm9 Fmaj7 Am9
    chords = [
        [110.0, 164.81, 220.0, 261.63, 329.63],   # Am9
        [87.31, 174.61, 220.0, 261.63, 329.63],   # Fmaj7
        [130.81, 196.0, 246.94, 329.63, 392.0],   # Cmaj7
        [98.0, 196.0, 246.94, 293.66, 392.0],     # Gadd9
        [82.41, 164.81, 196.0, 246.94, 311.13],   # Em7
        [73.42, 146.83, 220.0, 261.63, 293.66],   # Dm9
        [87.31, 174.61, 220.0, 261.63, 329.63],   # Fmaj7
        [110.0, 164.81, 220.0, 261.63, 329.63],   # Am9
    ]
    mix = np.zeros(n, dtype=np.float32)
    for ci, freqs in enumerate(chords):
        start = int(ci * SHOT_LEN * sr)
        end = min(int((ci + 1) * SHOT_LEN * sr) + int(0.8 * sr), n)
        seg = np.arange(end - start, dtype=np.float32) / sr
        env = np.minimum(1.0, seg / 1.2) * np.clip((end - start) / sr - seg, 0, 1) ** 0.5
        env = np.clip(env, 0, 1) ** 1.5
        for f in freqs:
            for det, amp in [(0.0, 0.16), (0.4, 0.05), (-0.4, 0.05)]:
                mix[start:end] += amp * env * np.sin(2 * np.pi * (f + det) * seg)
                mix[start:end] += 0.04 * env * np.sin(2 * np.pi * (f * 2 + det) * seg)
        # slow shimmer LFO on the pad
        mix[start:end] *= (0.92 + 0.08 * np.sin(2 * np.pi * 0.11 * seg))
    # pentatonic arpeggio plucks, one every 0.375 s
    scale = [220.0, 261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33]
    rng = random.Random(99)
    step = 0
    tt = 0.5
    while tt < dur - 0.5:
        f = scale[rng.randrange(len(scale))]
        s0 = int(tt * sr)
        L = int(1.4 * sr)
        seg = np.arange(min(L, n - s0), dtype=np.float32) / sr
        pluck = np.exp(-seg * 3.2) * (np.sin(2 * np.pi * f * seg)
                                      + 0.25 * np.sin(2 * np.pi * f * 2 * seg))
        mix[s0:s0 + len(pluck)] += 0.11 * pluck
        tt += 0.375 if step % 4 != 3 else 0.75
        step += 1
    # gentle fade in/out
    fade = np.minimum(1.0, t / 2.0) * np.clip((dur - t) / 2.5, 0, 1)
    mix *= fade
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.85
    stereo = np.stack([mix, mix], axis=1)
    import wave
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((stereo * 32767).astype(np.int16).tobytes())
    return path

# ---------------------------------------------------------------- main
def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    audio = os.path.join(out_dir, "audio.wav")
    video = os.path.join(out_dir, "video.mp4")
    synth_audio(audio)
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}",
           "-r", str(FPS), "-i", "pipe:0",
           "-i", audio,
           "-vf", "scale=1080:1920:flags=lanczos",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-preset", "medium", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "128k", "-shortest", video]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(NFRAMES):
        img = frame_at(i / FPS)
        proc.stdin.write(img.tobytes())
        if i % 240 == 0:
            print(f"frame {i}/{NFRAMES}", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        sys.exit(f"ffmpeg failed with {proc.returncode}")
    print("wrote", video)

if __name__ == "__main__":
    main()
