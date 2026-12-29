import math
import sys
import time
import zipfile
from pathlib import Path

import lz4.block
import moderngl as gl
from PIL import Image

ctx = gl.create_standalone_context(require=330)
program = ctx.program(
    vertex_shader="""#version 330
void main() {
vec2 a=vec2(gl_VertexID==1?3.:-1., gl_VertexID==2?3.:-1.);
gl_Position=vec4(a,0.,1.);
}""",
    fragment_shader=Path("model.frag").read_text(),
)
vao = ctx.vertex_array(program, [])
art = Path("client/art")
buffers = {}


def draw(model, t, sz):
    if sz not in buffers:
        buffers[sz] = ctx.simple_framebuffer(sz, components=4)
    f = buffers[sz]
    f.use()
    program["res"].value = sz
    program["model"].value = model
    program["t"].value = t
    vao.render(vertices=3)
    return Image.frombytes("RGBA", sz, f.read(components=4)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def quick():
    sheet = Image.new("RGB", (1280, 790), "#111a29")
    for i, m in enumerate([0, 4, 0, 0]):
        sheet.paste(
            draw(m, [0, 3.1, 2.06, 4.56][i], (960, 740)).resize((480, 370), Image.Resampling.LANCZOS),
            ((i % 2) * 480, (i // 2) * 370),
        )
    for m in range(1, 4):
        sheet.paste(
            draw(m, 0.0, (750, 750)).resize((244, 244), Image.Resampling.LANCZOS), (973, 240 * (m - 1))
        )
        sheet.paste(
            draw(m, 0.0, (520, 520)).resize((88, 88), Image.Resampling.LANCZOS), (1210, 240 * (m - 1))
        )
    sheet.save("models.png")


def export():
    tic = time.perf_counter()
    logo = draw(5, 0.0, (1024, 1024))
    logo = logo.crop((0, 0, 1024, 857))
    cover = Image.new("RGBA", (1024, 1024))
    cover.paste(logo, (0, 47))
    cover.save(art / "PyReader.ico", sizes=[(s, s) for s in [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]])
    cover.resize((112, 112), Image.Resampling.LANCZOS).save(art / "logo.png")
    # Interleave each time slot on disk so a cold playback reads sequentially.
    # Each frame stays independently decodable for skipping stale slots.
    temp = art / "models.tmp"
    with zipfile.ZipFile(temp, "w") as pack:
        for j in range(450):
            slots = (0, 1, 2, 3) if j < 360 else (4,)
            for m in slots:
                n = 90 if m == 4 else 360
                idx = j if m != 4 else j - 360
                size = (360, 272) if m in (0, 4) else (110, 110)
                ray = draw(m, idx * math.tau / n, (size[0] * 2, size[1] * 2))
                image = ray.convert("RGB").resize(size, Image.Resampling.LANCZOS)
                pixels = image.tobytes("raw", "BGRX")
                compressed = min(
                    (
                        lz4.block.compress(
                            pixels, mode="high_compression", compression=k, store_size=False
                        )
                        for k in (6, 12)
                    ),
                    key=len,
                )
                pack.writestr(zipfile.ZipInfo(f"{m}/{idx}"), compressed)
            if j % 30 == 0:
                print(j, round(time.perf_counter() - tic, 1), flush=True)
    temp.replace(art / "models.zip")
    print("elapsed", time.perf_counter() - tic)


if __name__ == "__main__":
    if "export" in sys.argv:
        export()
    else:
        quick()
