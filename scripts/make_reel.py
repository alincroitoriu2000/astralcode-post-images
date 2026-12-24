#!/usr/bin/env python3
"""
Render a branded AstralCode Reel (1080x1920, H.264 + silent AAC, ~12 s).

Usage: python3 make_reel.py post.json out.mp4

post.json:
{
  "hook":   "Il tuo gestionale ti fa perdere tempo?",
  "points": ["Ordini e clienti in un'unica app", "Su misura per la tua impresa", "Assistenza inclusa"],
  "cta":    "Raccontami la tua idea"
}
"""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "fonts"
NAVY, NAVY2 = (8, 12, 38), (30, 18, 72)
ACCENT, ACCENT2 = (124, 92, 255), (56, 189, 248)
WHITE, MUTED = (255, 255, 255), (186, 192, 224)


def font(name, size):
    return ImageFont.truetype(str(FONTS / f"Inter-{name}.otf"), size)


BG_EXTRA = 240  # taller canvas so the sky can drift slowly upwards


def star(d, cx, cy, r, fill):
    """Four-pointed sparkle (Inter has no glyph for it)."""
    k = r * 0.28
    d.polygon([(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k),
               (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)], fill=fill)


def background():
    """Gradient + glow + star field, drawn once."""
    H_ = H + BG_EXTRA
    img = Image.new("RGB", (W, H_))
    px = ImageDraw.Draw(img)
    for y in range(H_):
        t = y / H_
        px.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(NAVY, NAVY2)))
    glow = Image.new("RGB", (W // 4, H_ // 4), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([W // 4 - 200, 40, W // 4 + 60, 300], fill=(70, 50, 160))
    g.ellipse([-60, H // 4 - 260, 160, H // 4 - 40], fill=(20, 90, 140))
    glow = glow.filter(ImageFilter.GaussianBlur(40)).resize((W, H_))
    img = Image.blend(img, Image.composite(glow, img, glow.convert("L")), 0.6)
    import random
    rnd = random.Random(7)
    d = ImageDraw.Draw(img)
    for _ in range(160):
        x, y, r = rnd.randrange(W), rnd.randrange(H_), rnd.choice([1, 1, 2, 2, 3])
        c = rnd.randrange(150, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(c, c, 255))
    for _ in range(6):
        star(d, rnd.randrange(W), rnd.randrange(H_), rnd.randrange(10, 18), (220, 214, 255))
    return img


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def draw_block(base, lines, fnt, color, y, alpha, dy=0, align="center", x0=90):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lh = int(fnt.size * 1.22)
    for i, line in enumerate(lines):
        w = d.textlength(line, font=fnt)
        x = (W - w) / 2 if align == "center" else x0
        d.text((x, y + i * lh + dy), line, font=fnt, fill=color + (int(255 * alpha),))
    base.alpha_composite(layer)
    return y + len(lines) * lh


def render(post, out):
    hook = textwrap.wrap(post["hook"], 15)
    points = post["points"][:3]
    cta = textwrap.wrap(post.get("cta", "Raccontami la tua idea"), 18)
    bg = background().convert("RGBA")
    f_hook, f_pt, f_cta = font("ExtraBold", 112), font("SemiBold", 70), font("ExtraBold", 100)
    f_brand, f_small = font("ExtraBold", 54), font("Regular", 42)

    # timeline (seconds)
    T_HOOK_OUT, T_PTS, T_CTA, END = 3.6, 4.0, 9.4, 13.0
    frames = int(END * FPS)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-shortest", "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-preset", "medium", "-crf", "20", "-g", str(FPS * 2), "-bf", "2",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(frames):
        t = n / FPS
        off = int(BG_EXTRA * t / END)
        f = bg.crop((0, BG_EXTRA - off, W, BG_EXTRA - off + H))
        # brand bar, always on
        d = ImageDraw.Draw(f)
        star(d, 112, 152, 22, ACCENT2 + (255,))
        d.text((150, 120), "AstralCode", font=f_brand, fill=WHITE + (255,))
        d.rounded_rectangle([90, 200, 90 + int(260 * ease(t / 1.0)), 208], 4, fill=ACCENT + (255,))

        if t < T_PTS:
            a = ease(t / 0.6) * (1 - ease((t - T_HOOK_OUT) / 0.4))
            total = len(hook) * int(f_hook.size * 1.22)
            draw_block(f, hook, f_hook, WHITE, (H - total) // 2 - 60, a, dy=int(40 * (1 - ease(t / 0.6))))
        elif t < T_CTA:
            y = 600
            out_a = 1 - ease((t - (T_CTA - 0.4)) / 0.4)
            for i, p in enumerate(points):
                st = T_PTS + i * 1.5
                a = ease((t - st) / 0.5) * out_a
                if a <= 0:
                    continue
                lines = textwrap.wrap(p, 21)
                dy = int(30 * (1 - ease((t - st) / 0.5)))
                d.ellipse([90, y + 18 + dy, 126, y + 54 + dy], fill=(ACCENT if i % 2 == 0 else ACCENT2) + (int(255 * a),))
                y = draw_block(f, lines, f_pt, WHITE, y, a, dy=dy, align="left", x0=160) + 70
        else:
            a = ease((t - T_CTA) / 0.6)
            total = len(cta) * int(f_cta.size * 1.22)
            y = draw_block(f, cta, f_cta, WHITE, (H - total) // 2 - 120, a, dy=int(40 * (1 - a)))
            draw_block(f, ["Scrivimi in DM"], f_pt, MUTED, y + 60, a)
            draw_block(f, ["astralcode.it  ·  Perugia"], f_small, MUTED, H - 260, a)
        proc.stdin.write(f.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg failed")


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[2]))
