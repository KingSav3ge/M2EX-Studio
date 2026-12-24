"""Draws TWIT's icon (TWIT over EMT in gold on blue, a sister to TWEX's brown one) at every size Windows asks for, and writes twit.ico.

  python make_icon.py CINZEL.ttf ANTON.ttf OUT_FOLDER

Large sizes use Cinzel, small ones Anton (both SIL Open Font License, from Google Fonts), and the
smallest are placed pixel by pixel, since a shrunken picture of seven letters turns to mush.
The fonts aren't in this repository: get them from Google Fonts. The result goes to src/twit/gui/twit.ico.
"""
import io
from pathlib import Path
import struct
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

SIZES = (16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 96, 128, 256)
LINES = ("TWIT", "EMT")
GROUND = ((28, 58, 92), (10, 22, 42))
GOLD = ((255, 240, 178), (240, 196, 92), (190, 130, 38))
RIM = (201, 150, 60)
PIXELS = {
    16: {"T": ("###", ".#.", ".#.", ".#.", ".#.", ".#.", ".#."), "E": ("##", "#.", "#.", "##", "#.", "#.", "##"),
         "W": ("#.#.#", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "#####", ".#.#."),
         "M": ("#...#", "##.##", "#####", "#.#.#", "#.#.#", "#...#", "#...#"),
         "I": ("#",) * 7},
    20: {"T": ("####", ".##.", ".##.", ".##.", ".##.", ".##.", ".##.", ".##."),
         "E": ("###", "#..", "#..", "###", "#..", "#..", "#..", "###"),
         "W": ("#.#.#", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "#####", ".#.#."),
         "M": ("#...#", "##.##", "#####", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
         "I": ("##",) * 8},
}


def ramp(size, stops):
    w, h = size
    col = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1) * (len(stops) - 1)
        i = min(int(t), len(stops) - 2)
        col.putpixel((0, y), tuple(round(a + (b - a) * (t - i)) for a, b in zip(stops[i], stops[i + 1])))
    return col.resize(size)


def word(path, text, size, gap):
    """The word as a mask, letters `gap` (of the letter height) apart, stretched to exactly fill size."""
    font = ImageFont.truetype(str(path), 800)
    if "Cinzel" in Path(path).name:
        font.set_variation_by_axes([900])
    im = Image.new("L", (5000, 1400))
    d, x = ImageDraw.Draw(im), 50
    for c in text:
        left, top, right, bottom = d.textbbox((0, 0), c, font=font)
        glyph = Image.new("L", (right - left, bottom - top))
        ImageDraw.Draw(glyph).text((-left, -top), c, font=font, fill=255)
        im.paste(glyph.resize((glyph.width, 600)), (x, 50))      # every letter the same height
        x += glyph.width + round(gap * 600)
    return im.crop(im.getbbox()).resize(size, Image.LANCZOS)


def pixel_icon(n):
    out = Image.new("RGBA", (n, n), GROUND[1] + (255,))
    for c in ((0, 0), (n - 1, 0), (0, n - 1), (n - 1, n - 1)):
        out.putpixel(c, (0, 0, 0, 0))
    glyphs = PIXELS[n]
    high = len(glyphs["T"])
    top = (n - 2 * high - (2 if n > 16 else 1)) // 2
    for row, text in enumerate(LINES):
        wide = sum(len(glyphs[c][0]) for c in text) + len(text) - 1
        x, y0 = (n - wide) // 2, top + row * (high + (2 if n > 16 else 1))
        for c in text:
            for y, bits in enumerate(glyphs[c]):
                for i, b in enumerate(bits):
                    if b == "#":
                        shade = ramp((1, high), ((255, 226, 140), (224, 168, 66))).getpixel((0, y))
                        out.putpixel((x + i, y0 + y), shade + (255,))
            x += len(glyphs[c][0]) + 1
    return out


def icon(n, cinzel, anton):
    if n in PIXELS:
        return pixel_icon(n)
    small = n < 48
    k = 8 if n < 100 else 4                                      # drawn larger, then shrunk
    s = n * k
    shape = Image.new("L", (s, s))
    ImageDraw.Draw(shape).rounded_rectangle((0, 0, s - 1, s - 1), round(s * (.12 if small else .15)), fill=255)
    out = ramp((s, s), GROUND).convert("RGBA")
    if small:
        edge, gap = k, k                                         # whole pixels, so edges stay sharp
    else:
        rim = max(k, round(s * .022))
        ImageDraw.Draw(out).rounded_rectangle((0, 0, s - 1, s - 1), round(s * .15), outline=RIM + (255,), width=rim)
        edge, gap = round(n * (.085 if n >= 72 else .07)) * k, max(1, round(n * .03)) * k
    if (n - 2 * edge // k - gap // k) % 2:
        gap += k                                                 # so the two lines sit dead centre
    high = ((n - 2 * edge // k - gap // k) // 2) * k
    top = (s - 2 * high - gap) // 2 // k * k
    for row, text in enumerate(LINES):
        size = (s - 2 * edge, high)
        mask = word(anton if small else cinzel, text, size, .07 if small else .025)
        if not small:
            mask = mask.filter(ImageFilter.MaxFilter(max(3, round(s * .006) | 1)))     # a little heavier
        at = (edge, top + row * (high + gap))
        face = ramp(size, GOLD if not small else ((255, 230, 150), (224, 168, 66)))
        if n >= 64:
            d = max(1, round(s * .006))
            dark = Image.new("L", (s, s))
            dark.paste(mask, (at[0] + d, at[1] + 2 * d))
            out.paste((3, 7, 14, 255), (0, 0), dark.filter(ImageFilter.GaussianBlur(d)))
            lit = ImageChops.subtract(mask, ImageChops.offset(mask, d, d))
            shaded = ImageChops.subtract(mask, ImageChops.offset(mask, -d, -d))
            face.paste((255, 250, 215), (0, 0), lit.point(lambda v: v * 7 // 10))
            face.paste((128, 80, 20), (0, 0), shaded.point(lambda v: v * 6 // 10))
        out.paste(face, at, mask)
    out.putalpha(shape)
    return out.resize((n, n), Image.BOX if small else Image.LANCZOS)


def save_ico(pictures, path):
    """Each size as its own picture (Pillow's writer may rescale one), PNG inside, as Windows Vista and later read."""
    blobs = []
    for p in pictures:
        b = io.BytesIO()
        p.save(b, "PNG")
        blobs.append(b.getvalue())
    head, at = struct.pack("<HHH", 0, 1, len(blobs)), 6 + 16 * len(blobs)
    for p, b in zip(pictures, blobs):
        head += struct.pack("<BBBBHHII", p.width % 256, p.height % 256, 0, 0, 1, 32, len(b), at)
        at += len(b)
    Path(path).write_bytes(head + b"".join(blobs))


if __name__ == "__main__":
    cinzel, anton, folder = sys.argv[1:4]
    pictures = [icon(n, cinzel, anton) for n in SIZES]
    save_ico(pictures, Path(folder) / "twit.ico")
    pictures[-1].save(Path(folder) / "twit-256.png")
