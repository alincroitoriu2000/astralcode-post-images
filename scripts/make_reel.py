#!/usr/bin/env python3
"""
Render an AstralCode Reel (1080x1920, H.264 + AAC) in the feed's visual style
(navy background, Space Grotesk headlines with a gold accent, gold links),
cut fast and finished with hand-drawn gold marks so it feels made by hand.

Usage: python3 make_reel.py post.json out.mp4

post.json keys (all text in Italian):
  hook         optional [white part, gold part]: the big question on frame 0
               (falls back to "title"). Keep it short: 2-4 words per part.
  highlight    optional word of the hook to circle by hand (default: last
               word of the gold part)
  badge        short label in the gold pill, e.g. "3 segnali"
  title        [white part, gold part] (used by the Story and as fallback)
  subtitle     one short line under the hook
  stat         optional {"value": "6 su 10", "label": "...", "source": "..."}
               a real figure from research, shown as its own beat. Only use
               numbers with a named, checkable source.
  cards        exactly 3 objects {"icon", "title", "text"}
               icon: table | phone | arrows | clock | copy | chat | check | bell
  cta_title    [white part, gold part]
  cta_text     one short line under the CTA
  share        optional short line inviting viewers to send the Reel to a
               specific person, e.g. "Mandalo a chi fa ancora i preventivi a mano"
  footer_left  small text bottom-left, e.g. "Prima richiesta senza impegno"
  caption      the Instagram caption (not drawn)

Timeline, in beats of the soundtrack (92-104 bpm, so ~14-18 s in total):
hook 5 -> stat 4 (if any) -> 3 cards x 4.5 -> CTA 5.5, every cut on the beat.
The CTA whips out on the last beat so the loop back to the hook feels seamless. Frame 0 already shows the whole hook, because Instagram uses
it as the cover. Key content stays inside the central 1080x1350 area.
"""
import hashlib
import json
import math
import random
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
SAFE_TOP = (H - 1350) // 2          # 285: top of the 4:5 grid crop
HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "fonts"

NAVY = (7, 13, 37)
CARD = (19, 25, 47)
BORDER = (46, 50, 68)
GOLD = (217, 180, 90)
WHITE = (255, 255, 255)
SOFT = (203, 210, 238)
FOOT = (223, 229, 253)

B_HOOK, B_STAT, B_CARD, B_CTA = 5, 4, 4.5, 5.5 # scene lengths in beats
T_IN = 0.34                          # whip-in length at the start of a scene
T_OUT = 0.18                         # whip-out length at the end of a scene


def grotesk(size, weight=700):
    f = ImageFont.truetype(str(FONTS / "SpaceGrotesk.ttf"), size)
    f.set_variation_by_axes([weight])
    return f


def inter(size, name="Regular"):
    return ImageFont.truetype(str(FONTS / f"Inter-{name}.otf"), size)


def background():
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    rnd = random.Random(11)
    for _ in range(26):
        x, y = rnd.randrange(W), rnd.randrange(H)
        c = rnd.randrange(120, 230)
        r = rnd.choice([1, 1, 1, 2])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(c, c, min(255, c + 25)))
    return img.convert("RGBA")


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def with_alpha(c, a):
    return c + (int(255 * max(0.0, min(1.0, a))),)


def icon(d, kind, x, y, s, col):
    """Simple gold line icons, drawn in a box of side s at (x, y)."""
    w = max(3, s // 14)
    if kind == "table":
        d.rounded_rectangle([x, y + s * .12, x + s, y + s * .88], s * .12, outline=col, width=w)
        d.line([x, y + s * .38, x + s, y + s * .38], fill=col, width=w)
        d.line([x + s * .38, y + s * .38, x + s * .38, y + s * .88], fill=col, width=w)
    elif kind == "phone":
        d.rounded_rectangle([x + s * .25, y, x + s * .75, y + s], s * .1, outline=col, width=w)
        d.line([x + s * .43, y + s * .85, x + s * .57, y + s * .85], fill=col, width=w)
    elif kind == "arrows":
        d.line([x + s * .1, y + s * .35, x + s * .9, y + s * .35], fill=col, width=w)
        d.line([x + s * .7, y + s * .2, x + s * .9, y + s * .35], fill=col, width=w)
        d.line([x + s * .1, y + s * .65, x + s * .9, y + s * .65], fill=col, width=w)
        d.line([x + s * .1, y + s * .65, x + s * .3, y + s * .8], fill=col, width=w)
    elif kind == "clock":
        d.ellipse([x + s * .08, y + s * .12, x + s * .92, y + s * .96], outline=col, width=w)
        d.line([x + s * .5, y + s * .54, x + s * .5, y + s * .32], fill=col, width=w)
        d.line([x + s * .5, y + s * .54, x + s * .66, y + s * .64], fill=col, width=w)
        d.line([x + s * .38, y, x + s * .62, y], fill=col, width=w)
    elif kind == "copy":
        d.rounded_rectangle([x, y + s * .25, x + s * .7, y + s], s * .1, outline=col, width=w)
        d.rounded_rectangle([x + s * .3, y, x + s, y + s * .75], s * .1, outline=col, width=w)
    elif kind == "chat":
        d.rounded_rectangle([x, y + s * .1, x + s, y + s * .75], s * .18, outline=col, width=w)
        d.line([x + s * .25, y + s * .75, x + s * .2, y + s * .95], fill=col, width=w)
        d.line([x + s * .2, y + s * .95, x + s * .45, y + s * .75], fill=col, width=w)
    elif kind == "bell":
        d.arc([x + s * .15, y + s * .1, x + s * .85, y + s * .9], 180, 360, fill=col, width=w)
        d.line([x + s * .15, y + s * .5, x + s * .15, y + s * .75], fill=col, width=w)
        d.line([x + s * .85, y + s * .5, x + s * .85, y + s * .75], fill=col, width=w)
        d.line([x + s * .05, y + s * .78, x + s * .95, y + s * .78], fill=col, width=w)
        d.line([x + s * .42, y + s * .92, x + s * .58, y + s * .92], fill=col, width=w)
    else:  # check
        d.ellipse([x, y, x + s, y + s], outline=col, width=w)
        d.line([x + s * .28, y + s * .52, x + s * .45, y + s * .68], fill=col, width=w)
        d.line([x + s * .45, y + s * .68, x + s * .74, y + s * .36], fill=col, width=w)


def logo(d, x, y, size, a=1.0, center=False):
    f = grotesk(size, 700)
    wa, wc = d.textlength("Astral", font=f), d.textlength("Code", font=f)
    if center:
        x = (W - wa - wc) / 2
    d.text((x, y), "Astral", font=f, fill=with_alpha(WHITE, a))
    d.text((x + wa, y), "Code", font=f, fill=with_alpha(GOLD, a))


def two_tone(d, parts, f, y, a, dy=0, width_chars=16):
    """Centered headline: white part, then the gold part starting on a new line."""
    lines = [(l, WHITE) for l in textwrap.wrap(parts[0], width_chars)]
    lines += [(l, GOLD) for l in textwrap.wrap(parts[1], width_chars)]
    lh = int(f.size * 1.12)
    for i, (line, col) in enumerate(lines):
        w = d.textlength(line, font=f)
        d.text(((W - w) / 2, y + i * lh + dy), line, font=f, fill=with_alpha(col, a))
    return y + len(lines) * lh


def centered(d, text, f, y, col, a, dy=0, width_chars=42):
    lh = int(f.size * 1.3)
    lines = textwrap.wrap(text, width_chars)
    for i, line in enumerate(lines):
        w = d.textlength(line, font=f)
        d.text(((W - w) / 2, y + i * lh + dy), line, font=f, fill=with_alpha(col, a))
    return y + len(lines) * lh


def badge(d, text, y, a, dy=0):
    f = inter(30, "SemiBold")
    text = text.upper()
    spacing = 3
    tw = sum(d.textlength(ch, font=f) + spacing for ch in text) - spacing
    pw, ph = tw + 64, 66
    x0 = (W - pw) / 2
    d.rounded_rectangle([x0, y + dy, x0 + pw, y + ph + dy], ph / 2, outline=with_alpha(GOLD, a), width=3)
    x = x0 + 32
    for ch in text:
        d.text((x, y + 15 + dy), ch, font=f, fill=with_alpha(GOLD, a))
        x += d.textlength(ch, font=f) + spacing
    return y + ph




def card(d, c, y, a, dy=0):
    """Feed-style card (kept for the Story and older posts)."""
    x0, x1 = 110, W - 110
    ft, fx = grotesk(46, 700), inter(32)
    lines = textwrap.wrap(c["text"], 44)
    h = 64 + 46 + 14 + len(lines) * 42 + 36
    d.rounded_rectangle([x0, y + dy, x1, y + h + dy], 26, fill=with_alpha(CARD, a),
                        outline=with_alpha(BORDER, a), width=3)
    icon(d, c.get("icon", "check"), x0 + 44, y + dy + 52, 60, with_alpha(GOLD, a))
    tx = x0 + 150
    d.text((tx, y + 40 + dy), c["title"], font=ft, fill=with_alpha(WHITE, a))
    for i, line in enumerate(lines):
        d.text((tx, y + 40 + 60 + i * 42 + dy), line, font=fx, fill=with_alpha(SOFT, a))
    return y + h


# --------------------------------------------------------------------------
# Motion helpers
# --------------------------------------------------------------------------

def back_out(t, s=1.9):
    """Ease with a small overshoot, for things that 'land'."""
    t = max(0.0, min(1.0, t)) - 1
    return t * t * ((s + 1) * t + s) + 1


def prog(t, start, dur):
    return max(0.0, min(1.0, (t - start) / dur))


# --------------------------------------------------------------------------
# Hand-drawn marks: wobbly gold strokes that "boil" (redrawn on twos), like
# marker lines drawn over the frame by hand.
# --------------------------------------------------------------------------

def _wobble(points, rnd, amp):
    return [(x + rnd.uniform(-amp, amp), y + rnd.uniform(-amp, amp)) for x, y in points]


def _partial(points, p):
    """First fraction p (0-1) of a polyline, by length."""
    if p >= 1:
        return points
    segs = [math.dist(points[i], points[i + 1]) for i in range(len(points) - 1)]
    total, goal, acc = sum(segs), sum(segs) * p, 0.0
    out = [points[0]]
    for i, s in enumerate(segs):
        if acc + s >= goal:
            k = (goal - acc) / s if s else 0
            x0, y0 = points[i]
            x1, y1 = points[i + 1]
            out.append((x0 + (x1 - x0) * k, y0 + (y1 - y0) * k))
            return out
        acc += s
        out.append(points[i + 1])
    return out


def stroke(d, points, p, frame, seed, width=9, col=GOLD, amp=2.2):
    if p <= 0:
        return
    rnd = random.Random(seed * 1000 + frame // 2)      # new wobble every 2 frames
    pts = _partial(_wobble(points, rnd, amp), p)
    if len(pts) > 1:
        d.line(pts, fill=col + (255,), width=width, joint="curve")
        r = width / 2
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=col + (255,))


def hand_underline(x0, x1, y, seed):
    rnd = random.Random(seed)
    n = 14
    pts = []
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        pts.append((x, y + math.sin(i / n * math.pi) * rnd.uniform(4, 9) - (i / n) * 10))
    return pts


def hand_circle(cx, cy, rx, ry, seed):
    """Loose loop that overshoots its start, as when circling a word by pen."""
    rnd = random.Random(seed)
    start = rnd.uniform(2.6, 3.4)
    pts = []
    n = 48
    for i in range(n + 1):
        a = start + i / n * 2.15 * math.pi
        k = 1 + 0.05 * math.sin(i / n * 5) + (i / n) * 0.07
        pts.append((cx + math.cos(a) * rx * k, cy + math.sin(a) * ry * k))
    return pts


def hand_arrow(x0, y0, x1, y1, seed):
    """Curved arrow shaft and two head strokes, drawn in that order."""
    mx, my = (x0 + x1) / 2 + 60, (y0 + y1) / 2 - 40
    shaft = [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * mx + t * t * x1,
              (1 - t) ** 2 * y0 + 2 * (1 - t) * t * my + t * t * y1) for t in [i / 16 for i in range(17)]]
    ang = math.atan2(y1 - shaft[-3][1], x1 - shaft[-3][0])
    h1 = [(x1, y1), (x1 - 46 * math.cos(ang - 0.5), y1 - 46 * math.sin(ang - 0.5))]
    h2 = [(x1, y1), (x1 - 46 * math.cos(ang + 0.5), y1 - 46 * math.sin(ang + 0.5))]
    return shaft, h1, h2


def marker(d, x0, y0, x1, y1, p, frame, seed):
    """Translucent gold highlighter swipe behind a title, ragged edges."""
    if p <= 0:
        return
    rnd = random.Random(seed * 77 + frame // 2)
    xe = x0 + (x1 - x0) * p
    top = [(x, y0 + rnd.uniform(-4, 4)) for x in range(int(x0), int(xe) + 1, 30)] + [(xe, y0)]
    bot = [(x, y1 + rnd.uniform(-4, 4)) for x in range(int(xe), int(x0) - 1, -30)] + [(x0, y1)]
    d.polygon(top + bot, fill=GOLD + (70,))


# --------------------------------------------------------------------------
# Atmosphere: drifting stars, rising gold dust, glow, grain
# --------------------------------------------------------------------------

class Atmosphere:
    def __init__(self, seed):
        rnd = random.Random(seed)
        self.stars = [(rnd.randrange(W), rnd.randrange(H), rnd.choice([1, 1, 2]),
                       rnd.randrange(110, 230), rnd.uniform(4, 14)) for _ in range(60)]
        self.dust = [(rnd.randrange(W), rnd.randrange(H), rnd.uniform(30, 90),
                      rnd.uniform(1.5, 3.5), rnd.uniform(0, 6.28)) for _ in range(28)]
        # soft glows, rendered once at quarter size
        self.glow = self._glow((W // 2, SAFE_TOP + 560), 520, 70)
        self.grain = [Image.effect_noise((W // 4, H // 4), 40).resize((W, H)).convert("L")
                      for _ in range(4)]

    @staticmethod
    def _glow(center, r, alpha):
        g = Image.new("L", (W // 4, H // 4), 0)
        gd = ImageDraw.Draw(g)
        cx, cy, rr = center[0] // 4, center[1] // 4, r // 4
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=alpha)
        g = g.filter(ImageFilter.GaussianBlur(rr * 0.6)).resize((W, H), Image.BILINEAR)
        layer = Image.new("RGBA", (W, H), GOLD + (0,))
        layer.putalpha(g)
        return layer

    def frame(self, t, n, pulse):
        img = Image.new("RGBA", (W, H), NAVY + (255,))
        d = ImageDraw.Draw(img)
        for x, y, r, c, sp in self.stars:
            yy = (y - t * sp) % H
            tw = 0.75 + 0.25 * math.sin(t * 3 + x)
            cc = int(c * tw)
            d.ellipse([x - r, yy - r, x + r, yy + r], fill=(cc, cc, min(255, cc + 25), 255))
        if pulse > 0.01:
            g = self.glow.copy()
            g.putalpha(g.getchannel("A").point(lambda v: int(v * pulse)))
            img.alpha_composite(g)
        for x, y, sp, r, ph in self.dust:
            yy = (y - t * sp) % H
            xx = x + math.sin(t * 1.3 + ph) * 18
            a = int(120 + 90 * math.sin(t * 2 + ph))
            d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=GOLD + (max(0, a),))
        return img

    def add_grain(self, rgb, n):
        noise = self.grain[(n // 2) % len(self.grain)]
        return Image.blend(rgb, ImageChops.soft_light(rgb, Image.merge("RGB", (noise,) * 3)), 0.2)


# --------------------------------------------------------------------------
# Scenes. Each draws onto a transparent layer; local time lt starts at 0.
# --------------------------------------------------------------------------

def wrap_lines(parts, width_chars):
    lines = [(l, WHITE) for l in textwrap.wrap(parts[0], width_chars)]
    lines += [(l, GOLD) for l in textwrap.wrap(parts[1], width_chars)]
    return lines


def scene_hook(d, post, lt, n, seed, beat):
    parts = post.get("hook") or post["title"]
    f = grotesk(124, 700)
    lines = wrap_lines(parts, 13)
    lh = int(f.size * 1.08)
    y0 = SAFE_TOP + 470 - (len(lines) - 3) * lh // 2
    if post.get("badge"):
        badge(d, post["badge"], y0 - 150, 1.0)
    word_box = None
    target = (post.get("highlight") or parts[1].split()[-1]).strip(" ?!.,").lower()
    last_gold = None
    for i, (line, col) in enumerate(lines):
        w = d.textlength(line, font=f)
        x, y = (W - w) / 2, y0 + i * lh
        d.text((x, y), line, font=f, fill=col + (255,))
        if col == GOLD:
            last_gold = (x, x + w, y)
            cx = x
            for word in line.split(" "):
                ww = d.textlength(word, font=f)
                if word.strip(" ?!.,").lower() == target and word_box is None:
                    word_box = (cx, y, cx + ww, y + f.size)
                cx += ww + d.textlength(" ", font=f)
    end_y = y0 + len(lines) * lh
    # hand-drawn marks: underline the gold line, then circle the key word
    if word_box:
        bx0, by0, bx1, by1 = word_box
        pts = hand_circle((bx0 + bx1) / 2, (by0 + by1) / 2 + 14, (bx1 - bx0) / 2 + 14, (by1 - by0) / 2 + 22, seed)
        stroke(d, pts, prog(lt, 0.4, 0.45), n, seed, width=8)
    elif last_gold:
        x0, x1, y = last_gold
        stroke(d, hand_underline(x0, x1, y + f.size + 18, seed), prog(lt, 0.4, 0.45), n, seed)
    sub = post.get("subtitle", "")
    if sub:
        word_reveal(d, sub, inter(46, "SemiBold"), 0, end_y + 60, 40, 60, 0.8, beat / 6, lt, FOOT, center=True)


def scene_stat(d, post, lt, n, seed):
    st = post["stat"]
    logo(d, 0, SAFE_TOP + 130, 44, 1.0, center=True)
    f = grotesk(220, 700)
    val = st["value"]
    w = d.textlength(val, font=f)
    p = back_out(prog(lt, 0.05, 0.4))
    y = SAFE_TOP + 400 + int(40 * (1 - p))
    d.text(((W - w) / 2, y), val, font=f, fill=GOLD + (int(255 * min(1, p * 1.4)),))
    stroke(d, hand_underline((W - w) / 2 - 10, (W + w) / 2 + 10, y + 250, seed + 3), prog(lt, 0.45, 0.4), n, seed + 3)
    a = prog(lt, 0.35, 0.35)
    yy = centered(d, st["label"], grotesk(66, 700), y + 320, WHITE, a, width_chars=24)
    if st.get("source"):
        centered(d, "Fonte: " + st["source"], inter(30), yy + 40, SOFT, a, width_chars=56)


def word_reveal(d, text, f, x, y, width_chars, lh, t0, step, lt, col, center=False):
    """Draw text word by word: word k pops in at t0 + k*step (on the beat grid)."""
    k = 0
    lines = textwrap.wrap(text, width_chars)
    space = d.textlength(" ", font=f)
    for li, line in enumerate(lines):
        words = line.split(" ")
        lw = d.textlength(line, font=f)
        cx = (W - lw) / 2 if center else x
        for w in words:
            p = prog(lt, t0 + k * step, 0.16)
            if p > 0:
                dy = int(22 * (1 - back_out(p, 2.4)))
                d.text((cx, y + li * lh + dy), w, font=f, fill=col + (int(255 * min(1, p * 1.6)),))
            cx += d.textlength(w, font=f) + space
            k += 1
    return y + len(lines) * lh, k


def _skeleton(d, x, y, w, h, a=1.0, col=BORDER):
    d.rounded_rectangle([x, y, x + w, y + h], h // 2, fill=col + (int(255 * a),))


def mockup(d, c, idx, x0, y0, x1, y1, lt, t0, n, seed):
    """Small animated sketch of the app for this card, drawn in the brand style.
    No real data: grey placeholder bars plus gold accents."""
    h = y1 - y0
    if h < 150:
        return
    p = back_out(prog(lt, t0, 0.35))
    if p <= 0:
        return
    yo = int(50 * (1 - p))
    al = min(1.0, p * 1.4)
    y0, y1 = y0 + yo, y1 + yo
    d.rounded_rectangle([x0, y0, x1, y1], 28, fill=CARD + (int(255 * al),), outline=BORDER + (int(255 * al),), width=3)
    for k, col in enumerate((BORDER, BORDER, GOLD)):           # window dots
        d.ellipse([x0 + 28 + k * 30, y0 + 24, x0 + 44 + k * 30, y0 + 40], fill=col + (int(255 * al),))
    kind = c.get("icon", "check")
    ix0, iy0 = x0 + 36, y0 + 64
    iw, ih = x1 - x0 - 72, y1 - y0 - 90
    if kind in ("table", "copy", "check"):
        rows = max(2, min(4, ih // 62))
        rh = ih / rows
        for r in range(rows):
            rp = prog(lt, t0 + 0.25 + r * 0.18, 0.2)
            if rp <= 0:
                continue
            yy = iy0 + r * rh + rh / 2
            _skeleton(d, ix0 + 70, yy - 9, int((iw * (0.45 + 0.12 * ((r * 37 + seed) % 3))) * rp), 18, al)
            _skeleton(d, ix0 + iw - 120, yy - 9, int(120 * rp), 18, al, GOLD)
            d.ellipse([ix0, yy - 22, ix0 + 44, yy + 22], outline=GOLD + (int(255 * al),), width=4)
            tick = [(ix0 + 10, yy), (ix0 + 20, yy + 11), (ix0 + 36, yy - 12)]
            stroke(d, tick, prog(lt, t0 + 0.4 + r * 0.18, 0.15), n, seed + 40 + r, width=6, amp=1.0)
    elif kind == "arrows":
        bw = iw * 0.3
        for k, bx in enumerate((ix0, ix0 + iw - bw)):
            d.rounded_rectangle([bx, iy0 + 10, bx + bw, iy0 + ih - 10], 20, outline=GOLD + (int(255 * al),), width=4)
            for r in range(3):
                _skeleton(d, bx + 24, iy0 + 40 + r * 34, int(bw - 48 - r * 20), 14, al)
        ya = iy0 + ih / 2
        line = [(ix0 + bw + 20 + i * (iw - 2 * bw - 40) / 10, ya + math.sin(i / 10 * math.pi) * -30) for i in range(11)]
        stroke(d, line, prog(lt, t0 + 0.3, 0.3), n, seed + 50, width=6)
        dot = (lt * 1.6) % 1
        if lt > t0 + 0.6:
            dx, dy = line[int(dot * 10)]
            d.ellipse([dx - 12, dy - 12, dx + 12, dy + 12], fill=GOLD + (255,))
    else:   # phone, bell, clock, chat: a notification sliding in
        for k in range(2):
            tp = back_out(prog(lt, t0 + 0.3 + k * 0.35, 0.35))
            if tp <= 0:
                continue
            th = min(110, ih // 2 - 8)
            ty = iy0 + (1 - k) * (th + 16) if k == 0 else iy0
            ty = iy0 + k * 0 + (th + 16) * (1 - k)
            tx = ix0 + int((1 - tp) * 120)
            a2 = min(1, tp * 1.5) * (0.55 if k == 0 else 1.0)
            d.rounded_rectangle([tx, ty, tx + iw, ty + th], 22, fill=NAVY + (int(255 * a2),), outline=GOLD + (int(200 * a2),), width=3)
            icon(d, kind, tx + 24, ty + (th - 56) // 2, 56, GOLD + (int(255 * a2),))
            if k == 1:
                d.text((tx + 104, ty + th / 2 - 36), c["title"][:28], font=grotesk(38, 700), fill=WHITE + (int(255 * a2),))
                _skeleton(d, tx + 104, ty + th / 2 + 14, int(iw * 0.5), 14, a2)
            else:
                _skeleton(d, tx + 104, ty + th / 2 - 20, int(iw * 0.45), 16, a2)
                _skeleton(d, tx + 104, ty + th / 2 + 10, int(iw * 0.3), 14, a2)


def scene_card(layer, d, c, idx, lt, n, seed, beat):
    # number sticker, slightly rotated like a hand-placed label
    p = back_out(prog(lt, 0.0, 0.3))
    num = f"{idx + 1:02d}"
    sticker = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sticker)
    sd.rounded_rectangle([20, 30, 280, 170], 30, fill=GOLD + (255,))
    fs = grotesk(110, 700)
    tw = sd.textlength(num, font=fs)
    sd.text(((300 - tw) / 2, 34), num, font=fs, fill=NAVY + (255,))
    rot = (-6 if idx % 2 == 0 else 5) * p + math.sin(lt * 2) * 0.8
    s = max(0.05, p) * 0.8
    sticker = sticker.resize((int(300 * s), int(200 * s))).rotate(rot, expand=True, resample=Image.BICUBIC)
    sx, sy = 110 + 120 - sticker.width // 2, SAFE_TOP + 180 + 80 - sticker.height // 2
    layer.alpha_composite(sticker, (int(sx), int(sy)))
    ip = back_out(prog(lt, 0.1, 0.35))
    isz = int(130 * max(0.05, ip))
    icon(d, c.get("icon", "check"), W - 110 - 130 + (130 - isz) // 2, SAFE_TOP + 195 + (130 - isz) // 2, isz, GOLD + (255,))
    # title: words land on sixteenth notes, highlighter swipes behind each line
    ft = grotesk(96, 700)
    lines = textwrap.wrap(c["title"], 15)
    y = SAFE_TOP + 400
    step = beat / 4
    k = 0
    for i, line in enumerate(lines):
        w = d.textlength(line, font=ft)
        nwords = len(line.split(" "))
        marker(d, 96, y + i * 108 + 26, 110 + w + 18, y + i * 108 + 110,
               prog(lt, 0.08 + (k + nwords) * step, 0.22), n, seed + idx * 10 + i)
        word_reveal(d, line, ft, 110, y + i * 108, 99, 108, 0.08 + k * step, step, lt, WHITE)
        k += nwords
    y += len(lines) * 108 + 34
    # body: words on sextuplets right after the title
    t_body = 0.08 + k * step + 0.05
    y_end, nb = word_reveal(d, c["text"], inter(50), 110, y, 32, 66, t_body, beat / 6, lt, SOFT)
    # the app sketch fills the rest of the 4:5 area
    mockup(d, c, idx, 110, y_end + 36, W - 110, SAFE_TOP + 1350 - 150, lt, t_body + 0.1, n, seed + idx)


def scene_cta(d, post, lt, n, seed, beat):
    logo(d, 0, SAFE_TOP + 130, 48, 1.0, center=True)
    p = back_out(prog(lt, 0.0, 0.45))
    f = grotesk(110, 700)
    y = two_tone(d, post["cta_title"], f, SAFE_TOP + 320, min(1, p * 1.5), dy=int(50 * (1 - p)), width_chars=17)
    y, _ = word_reveal(d, post.get("cta_text", ""), inter(46), 0, y + 44, 40, 60, 0.3, beat / 8, lt, FOOT, center=True)
    fu = grotesk(78, 700)
    url = "astralcode.it"
    uw = d.textlength(url, font=fu)
    up = back_out(prog(lt, 0.5, 0.35))
    uy = y + 70
    d.text(((W - uw) / 2, uy + int(30 * (1 - up))), url, font=fu, fill=GOLD + (int(255 * min(1, up * 1.5)),))
    pts = hand_circle(W / 2, uy + 50, uw / 2 + 50, 75, seed + 9)
    stroke(d, pts, prog(lt, 0.8, 0.45), n, seed + 9, width=8)
    share = post.get("share")
    if share:                       # invite to send it to someone: sends weigh a lot in Reels ranking
        word_reveal(d, share, inter(40, "SemiBold"), 0, uy + 250, 28, 54, 1.0, beat / 6, lt, SOFT, center=True)
    shaft, h1, h2 = hand_arrow(150, uy + 300 if not share else uy + 215, (W - uw) / 2 - 30, uy + 120, seed + 5)
    stroke(d, shaft, prog(lt, 1.2, 0.3), n, seed + 5, width=8)
    stroke(d, h1, prog(lt, 1.5, 0.1), n, seed + 6, width=8)
    stroke(d, h2, prog(lt, 1.6, 0.1), n, seed + 7, width=8)


# --------------------------------------------------------------------------

def timeline(post, beat):
    """Scene lengths in beats, so every cut lands on the music."""
    scenes = [("hook", None, B_HOOK * beat)]
    if post.get("stat"):
        scenes.append(("stat", None, B_STAT * beat))
    for i, c in enumerate(post["cards"][:3]):
        scenes.append(("card", i, B_CARD * beat))
    scenes.append(("cta", None, B_CTA * beat))
    out, t = [], 0.0
    for kind, i, dur in scenes:
        out.append((kind, i, t, dur))
        t += dur
    return out, t


def whip(layer, offset):
    """Horizontal slide with a cheap motion blur (3 ghost copies)."""
    if abs(offset) < 1:
        return layer
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    step = max(1, int(abs(offset) * 0.12))
    for k, alpha in ((0, 1.0), (1, 0.45), (2, 0.2)):
        ghost = layer if k == 0 else layer.copy()
        if k:
            ghost.putalpha(ghost.getchannel("A").point(lambda v, al=alpha: int(v * al)))
        dx = int(offset) - (step * k if offset > 0 else -step * k)
        tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        tmp.paste(ghost, (dx, 0), ghost)
        out.alpha_composite(tmp)
    return out


def punch(layer, scale):
    if abs(scale - 1) < 0.004:
        return layer
    w, h = int(W * scale), int(H * scale)
    big = layer.resize((w, h), Image.BILINEAR)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(big, ((W - w) // 2, (H - h) // 2), big)
    return out


def render(post, out):
    seed = int(hashlib.sha256(json.dumps(post, sort_keys=True).encode()).hexdigest(), 16) % 10_000
    sys.path.insert(0, str(HERE))
    import make_audio
    beat = 60 / make_audio.bpm_for(seed, energetic=True)
    scenes, END = timeline(post, beat)
    cuts = [s[2] for s in scenes[1:]]
    events = [{"type": "hit", "at": 0.0}]
    events += [{"type": "whoosh", "at": c} for c in cuts]
    events += [{"type": "pop", "at": s[2] + 0.12} for s in scenes if s[0] in ("card", "stat")]
    events += [{"type": "scribble", "at": 0.4}]
    cta_t = scenes[-1][2]
    events += [{"type": "riser", "at": cta_t - 1.2}, {"type": "hit", "at": cta_t},
               {"type": "chime", "at": cta_t + 0.5}, {"type": "scribble", "at": cta_t + 0.8},
               {"type": "whoosh", "at": END}]
    wav = Path(tempfile.mkdtemp()) / "audio.wav"
    make_audio.write_wav(wav, make_audio.render(seed, END, events, energetic=True))

    atmo = Atmosphere(seed)
    f_foot = inter(32)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(wav), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000",
        "-shortest", "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-preset", "medium", "-crf", "21", "-maxrate", "6M", "-bufsize", "12M", "-g", str(FPS * 2),
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(int(END * FPS)):
        t = n / FPS
        kind, idx, st, dur = next(s for s in reversed(scenes) if t >= s[2])
        lt = t - st

        # glow pulses on every cut and on the beat
        since_cut = min([t - c for c in [0.0] + cuts if t >= c])
        pulse = 0.35 + 0.65 * math.exp(-since_cut * 5)
        frame = atmo.frame(t, n, pulse)

        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        if kind == "hook":
            scene_hook(d, post, lt, n, seed, beat)
        elif kind == "stat":
            scene_stat(d, post, lt, n, seed)
        elif kind == "card":
            scene_card(layer, d, post["cards"][idx], idx, lt, n, seed, beat)
        else:
            scene_cta(d, post, lt, n, seed, beat)

        # camera moves: punch-in on entry, whip in/out between scenes, a tiny shake on hits
        if kind == "hook":
            layer = punch(layer, 1 + 0.07 * math.exp(-lt * 14))
        elif lt < T_IN:
            layer = whip(layer, W * 0.7 * (1 - back_out(lt / T_IN, 1.2)))
        if lt > dur - T_OUT:              # the CTA too: its whip-out leads into the loop
            layer = whip(layer, -W * 0.8 * ((lt - (dur - T_OUT)) / T_OUT) ** 2)
        shake = math.exp(-since_cut * 18) * 6
        ox = int(math.sin(n * 2.7) * shake)
        oy = int(math.cos(n * 3.1) * shake)
        if ox or oy:
            moved = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            moved.paste(layer, (ox, oy), layer)
            layer = moved
        frame.alpha_composite(layer)

        # always-on UI: progress bar and footer
        ui = ImageDraw.Draw(frame)
        bar_y = SAFE_TOP + 40
        ui.rounded_rectangle([110, bar_y, W - 110, bar_y + 8], 4, fill=BORDER + (255,))
        ui.rounded_rectangle([110, bar_y, 110 + int((W - 220) * (t / END)), bar_y + 8], 4, fill=GOLD + (255,))
        fy = SAFE_TOP + 1350 - 110
        ui.text((110, fy), post.get("footer_left", "Prima richiesta senza impegno"), font=f_foot, fill=FOOT + (255,))
        if kind != "cta":
            fw = grotesk(34, 700)
            w = ui.textlength("astralcode.it", font=fw)
            ui.text((W - 110 - w, fy - 2), "astralcode.it", font=fw, fill=GOLD + (255,))

        rgb = frame.convert("RGB")
        rgb = atmo.add_grain(rgb, n)
        proc.stdin.write(rgb.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg failed")


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[2]))
