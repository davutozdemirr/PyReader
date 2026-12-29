import math
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
import os

os.chdir(root)
sys.path.insert(0, str(root))
from PIL import Image, ImageDraw, ImageFont

import render

lang = sys.argv[1] if len(sys.argv) > 1 else "en"
assert lang in ("en", "tr")
folder = root / "docs/media" / lang
folder.mkdir(exist_ok=True)
w, h = 1120, 328
paper = Image.new("RGB", (w, h), "#111a29")
d = ImageDraw.Draw(paper)


def font(s, f="seguisb"):
    return ImageFont.truetype(f"{os.environ['WINDIR']}/Fonts/{f}.ttf", s)


for col in range(18):
    for row in range(11):
        x, y = 557 + col * 31, 10 + row * 31
        d.ellipse((x - 1, y - 1, x + 1, y + 1), fill="#243953")
for x0, y0, j in [(547, 84, 1), (496, 284, -1), (905, 270, -1), (950, 45, 1)]:
    d.line((x0, y0, x0 + 83, y0, x0 + 114, y0 + 31 * j, x0 + 205, y0 + 31 * j), fill="#274468", width=2)
    d.ellipse((x0 - 3, y0 - 3, x0 + 3, y0 + 3), fill="#4980bd")
d.rounded_rectangle((49, 45, 60, 56), 5, fill="#55e4ce")
d.text((74, 51), "WINDOWS  /  PYTHON  /  v4.2", font=font(20, "consolab"), fill="#84b9f7", anchor="lm")
d.text((44, 144), "PyReader", font=font(90, "segoeuib"), fill="#f3f7ff", anchor="lm")
d.rounded_rectangle((452, 164, 495, 172), 3, fill="#54e3d1")
d.text(
    (49, 221),
    "Python process and bot manager" if lang == "en" else "Python süreç ve bot yöneticisi",
    font=font(31, "seguisb"),
    fill="#b6cef6",
    anchor="lm",
)
d.text(
    (51, 271),
    "Monitor    /    Group    /    Schedule" if lang == "en" else "İzle    /    Grupla    /    Zamanla",
    font=font(21, "segoeui"),
    fill="#85a2c8",
    anchor="lm",
)
for i in range(3):
    icon = render.draw(i + 1, 0.72, (200, 200)).resize((82, 82), Image.Resampling.LANCZOS).convert("RGB")
    paper.paste(icon, [(588, 93), (1005, 142), (571, 192)][i])


def frame(i):
    im = paper.copy()
    t = i / 120 * math.tau
    model = 4 if i < 44 else 0
    a = (i / 44 if i < 44 else (i - 44) / 76) * math.tau
    bot = render.draw(model, a, (864, 656)).convert("RGB").resize((432, 328), Image.Resampling.LANCZOS)
    im.paste(bot.crop((45, 0, 387, 328)), (664, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(
        (451, 163, 497, 173),
        2,
        fill=tuple(
            int(p + (q - p) * (0.5 - 0.5 * math.cos(4 * t)))
            for p, q in zip((41, 84, 118), (92, 240, 225))
        ),
    )
    return im


pic = frame(7)

palette = pic.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
seq = [frame(i).quantize(palette=palette, dither=Image.Dither.NONE) for i in range(120)]
seq[0].save(
    folder / "pyreader.gif",
    save_all=True,
    append_images=seq[1:],
    loop=0,
    duration=50,
    disposal=1,
    optimize=True,
)
print(Path(folder / "pyreader.gif").stat().st_size)
