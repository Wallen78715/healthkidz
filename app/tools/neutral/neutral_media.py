#!/usr/bin/env python3
"""X-229 Track C: neutral placeholder media for the neutral-asset demonstration builds. Deterministic: the same size and
type always give the same bytes. A placeholder is a plain slate panel with a thin frame and a short centred label. It shows
no character, no lion and no studio material, so it cannot be mistaken for the Captain Commander artwork, and it does not
redraw or alter that artwork (which stays, unchanged, in the original builds)."""
import io, os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
BG, FRAME, INK, SUB = (44, 52, 64), (110, 122, 138), (236, 240, 245), (176, 186, 200)


def jpeg(w, h, title="CHARACTER ARTWORK NOT INCLUDED", sub="neutral demonstration build · rights not on file"):
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    m = max(2, min(w, h) // 60)
    d.rectangle([m, m, w - 1 - m, h - 1 - m], outline=FRAME, width=max(1, m // 2))
    size = max(9, min(w // 22, h // 9))
    f1, f2 = ImageFont.truetype(FONT_B, size), ImageFont.truetype(FONT, max(8, int(size * 0.62)))
    lines = [(title, f1, INK), (sub, f2, SUB)]
    if w < 400:   # small slots (avatar): two short lines
        lines = [("ARTWORK", f1, INK), ("NOT INCLUDED", f1, INK)]
    hs = [d.textbbox((0, 0), s, font=f)[3] - d.textbbox((0, 0), s, font=f)[1] for s, f, _ in lines]
    y = (h - (sum(hs) + size * 0.6 * (len(lines) - 1))) / 2
    for (s, f, c), hh in zip(lines, hs):
        tw = d.textbbox((0, 0), s, font=f)[2] - d.textbbox((0, 0), s, font=f)[0]
        while tw > w - 4 * m and f.size > 8:
            f = ImageFont.truetype(f.path, f.size - 1); tw = d.textbbox((0, 0), s, font=f)[2] - d.textbbox((0, 0), s, font=f)[0]
        d.text(((w - tw) / 2, y), s, font=f, fill=c)
        y += hh + size * 0.6
    b = io.BytesIO()
    im.save(b, "JPEG", quality=82, optimize=False, progressive=False)
    return b.getvalue()


def mp4(w, h, seconds=8):
    """A still placeholder as H.264 video, muted, 10 frames a second."""
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "f.jpg"); open(p, "wb").write(jpeg(w, h, sub="placeholder clip · neutral demonstration build · rights not on file"))
        out = os.path.join(td, "v.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", p, "-t", str(seconds), "-r", "10", "-c:v", "libx264", "-preset", "veryfast",
                        "-tune", "stillimage", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", "-fflags", "+bitexact", "-flags:v", "+bitexact",
                        "-map_metadata", "-1", out], check=True)
        return open(out, "rb").read()


def mp3_silence(seconds=1):
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "a.mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", str(seconds), "-c:a", "libmp3lame",
                        "-b:a", "32k", "-fflags", "+bitexact", "-flags:a", "+bitexact", "-map_metadata", "-1", "-write_xing", "0", out], check=True)
        return open(out, "rb").read()
