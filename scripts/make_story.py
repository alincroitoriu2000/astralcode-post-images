#!/usr/bin/env python3
"""
Render the daily Instagram Story as a 1080x1920 JPEG, same style as the Reels.

Usage: python3 make_story.py post.json out.jpg

Uses the optional "story" object of the post JSON:
  {"badge": "NUOVO REEL", "title": ["white part", "gold part"], "text": "one or two short lines"}
If missing, it is built from the post's badge/title/subtitle.
Instagram's own UI covers roughly the top 250 px and bottom 300 px, so the
content stays in between.
"""
import json
import sys
from pathlib import Path

from PIL import ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_reel as R  # noqa: E402


def render(post, out):
    st = post.get("story") or {
        "badge": "Nuovo reel",
        "title": post["title"],
        "text": post.get("subtitle", ""),
    }
    img = R.background()
    d = ImageDraw.Draw(img)
    R.logo(d, 0, 330, 48, 1.0, center=True)
    y = R.badge(d, st["badge"], 560, 1.0) + 60
    y = R.two_tone(d, st["title"], R.grotesk(110, 700), y, 1.0)
    y = R.centered(d, st.get("text", ""), R.inter(44), y + 40, R.FOOT, 1.0, width_chars=34)
    f = R.grotesk(58, 700)
    w = d.textlength("astralcode.it", font=f)
    d.text(((R.W - w) / 2, 1500), "astralcode.it", font=f, fill=R.GOLD + (255,))
    img.convert("RGB").save(out, "JPEG", quality=92)


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), sys.argv[2])
