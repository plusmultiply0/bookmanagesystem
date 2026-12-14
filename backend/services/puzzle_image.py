"""从书院图集中取景，在服务端合成登录拼图。"""

from base64 import b64encode
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import secrets

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


ATLAS = Path(__file__).with_name("academy.png")
WIDTH, HEIGHT, SIZE = 800, 360, 128


@lru_cache(maxsize=3)
def _landscape(scene):
    with Image.open(ATLAS) as atlas:
        top, bottom = atlas.height * scene // 3, atlas.height * (scene + 1) // 3
        strip = atlas.crop((0, top + 12, atlas.width, bottom - 12))
        return ImageOps.fit(strip.convert("RGB"), (WIDTH, HEIGHT), Image.Resampling.LANCZOS)


@lru_cache(maxsize=1)
def _stencil():
    # 上、右凸榫，左侧凹槽。描边保留在透明图块内部。
    mask = Image.new("L", (SIZE, SIZE))
    pen = ImageDraw.Draw(mask)
    pen.rounded_rectangle((5, 26, 101, 122), radius=8, fill=255)
    pen.ellipse((37, 4, 69, 36), fill=255)
    pen.ellipse((91, 58, 123, 90), fill=255)
    pen.ellipse((-5, 58, 27, 90), fill=0)
    edge = ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(7)))
    return mask, edge


def _url(image, fmt):
    buffer = BytesIO()
    image.save(buffer, format=fmt, quality=90)
    return f"data:image/{fmt.lower()};base64," + b64encode(buffer.getvalue()).decode("ascii")


def draw_puzzle(previous=None):
    scene = secrets.choice([i for i in range(3) if i != previous])
    background = _landscape(scene).copy()
    x = secrets.randbelow(WIDTH - SIZE - 210) + 190
    y = secrets.randbelow(HEIGHT - SIZE - 32) + 16
    mask, edge = _stencil()
    piece = background.crop((x, y, x + SIZE, y + SIZE))
    piece.paste("#fff9e7", (0, 0, SIZE, SIZE), edge)
    piece.putalpha(mask)
    box = (x, y, x + SIZE, y + SIZE)
    background.paste("#092d25", box, mask.point(lambda p: p * .68))
    background.paste("#fff9e7", box, edge)
    return x, {
        "scene": scene, "width": WIDTH, "height": HEIGHT, "size": SIZE, "y": y,
        "background": _url(background, "JPEG"), "piece": _url(piece, "PNG"),
    }
