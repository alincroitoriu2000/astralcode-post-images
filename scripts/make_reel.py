#!/usr/bin/env python3
"""
Render an AstralCode Reel (1080x1920, H.264 + silent AAC) in the same visual
style as the account's feed posts: navy background, sparse stars, Space
Grotesk headlines with a gold accent, rounded cards, gold footer link.

Usage: python3 make_reel.py post.json out.mp4

post.json keys (all text in Italian):
  badge        short uppercase label in the gold pill, e.g. "3 SEGNALI"
  title        [white part, gold part]   e.g. ["Ancora tutto su", "fogli Excel?"]
  subtitle     one short line under the title
  cards        exactly 3 objects {"icon", "title", "text"}
               icon: table | phone | arrows | clock | copy | chat | check | bell
  cta_title    [white part, gold part]
  cta_text     one short line under the CTA
  footer_left  small text bottom-left, e.g. "Prima richiesta senza impegno"
  caption      the Instagram caption (not drawn)

Key content stays inside the central 1080x1350 area, so the 4:5 grid
preview shows the same thing as the feed posts.
"""
import hashlib
import json
import random
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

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


def render(post, out):
    bg = background()
    f_title, f_cta = grotesk(104, 700), grotesk(96, 700)
    f_sub, f_foot = inter(40), inter(32)
    T1, T2, T3, END = 0.0, 4.2, 10.4, 15.0

    # Original soundtrack (scripts/make_audio.py), different every post, with
    # sound effects on the scene changes and on each card.
    sys.path.insert(0, str(HERE))
    import make_audio
    seed = int(hashlib.sha256(json.dumps(post, sort_keys=True).encode()).hexdigest(), 16) % 10_000
    events = [{"type": "whoosh", "at": T2}, {"type": "whoosh", "at": T3}, {"type": "chime", "at": T3 + 0.1}]
    events += [{"type": "pop", "at": T2 + 0.2 + i * 1.6} for i in range(len(post["cards"][:3]))]
    wav = Path(tempfile.mkdtemp()) / "audio.wav"
    make_audio.write_wav(wav, make_audio.render(seed, END, events))

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(wav), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000",
        "-shortest", "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-preset", "medium", "-crf", "18", "-g", str(FPS * 2),
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(int(END * FPS)):
        t = n / FPS
        f = bg.copy()
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)

        # footer, always on (inside the 4:5 area)
        fy = SAFE_TOP + 1350 - 110
        d.text((110, fy), post.get("footer_left", "Prima richiesta senza impegno"), font=f_foot, fill=with_alpha(FOOT, 1))
        if t < T3:  # the CTA scene shows the link large instead
            w = d.textlength("astralcode.it", font=grotesk(34, 700))
            d.text((W - 110 - w, fy - 2), "astralcode.it", font=grotesk(34, 700), fill=with_alpha(GOLD, 1))

        if t < T2:  # scene 1: badge + headline
            # Fully visible from frame 0: Instagram uses the first frame as the cover.
            a = 1 - ease((t - (T2 - 0.4)) / 0.4)
            dy = 0
            logo(d, 0, SAFE_TOP + 70, 44, a, center=True)
            y = badge(d, post["badge"], SAFE_TOP + 300, a, dy) + 50
            y = two_tone(d, post["title"], f_title, y, a, dy)
            centered(d, post.get("subtitle", ""), f_sub, y + 34, FOOT, a, dy)
        elif t < T3:  # scene 2: logo + three cards
            out_a = 1 - ease((t - (T3 - 0.4)) / 0.4)
            logo(d, 110, SAFE_TOP + 70, 44, out_a)
            y = SAFE_TOP + 260
            for i, c in enumerate(post["cards"][:3]):
                st = T2 + 0.2 + i * 1.6
                a = ease((t - st) / 0.6) * out_a
                dy = int(40 * (1 - ease((t - st) / 0.6)))
                y = card(d, c, y, a, dy) + 34
        else:  # scene 3: CTA
            a = ease((t - T3) / 0.7)
            dy = int(36 * (1 - a))
            logo(d, 0, SAFE_TOP + 70, 44, a, center=True)
            y = two_tone(d, post["cta_title"], f_cta, SAFE_TOP + 380, a, dy, width_chars=18)
            y = centered(d, post.get("cta_text", ""), f_sub, y + 40, FOOT, a, dy)
            gw = d.textlength("astralcode.it", font=grotesk(60, 700))
            d.text(((W - gw) / 2, y + 70 + dy), "astralcode.it", font=grotesk(60, 700), fill=with_alpha(GOLD, a))

        f.alpha_composite(layer)
        proc.stdin.write(f.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg failed")


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[2]))
