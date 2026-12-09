"""일러스트 마무리 효과 (numpy + Pillow): 원근 흐림, 빛 번짐(bloom), 빛줄기, 안개, 질감, 비네트.

QPainter 로 그린 평면 그림을 '그린 그림(일러스트)' 느낌으로 만든다.
"""
import math

import numpy as np
from PIL import Image, ImageChops, ImageFilter
from PySide6.QtGui import QImage


def to_pil(img: QImage) -> Image.Image:
    img = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    arr = np.frombuffer(img.constBits(), np.uint8, count=img.sizeInBytes()).reshape(h, img.bytesPerLine())
    arr = arr[:, : w * 4].reshape(h, w, 4).copy()
    return Image.fromarray(arr, "RGBA")


def to_qimage(im: Image.Image) -> QImage:
    im = im.convert("RGBA")
    data = im.tobytes()
    q = QImage(data, im.width, im.height, im.width * 4, QImage.Format_RGBA8888)
    return q.copy()


def blur(im: Image.Image, r: float) -> Image.Image:
    return im.filter(ImageFilter.GaussianBlur(r)) if r > 0 else im


def composite(layers):
    """[(PIL RGBA, 흐림 반경)] 를 아래에서 위로 겹친다."""
    base = None
    for im, r in layers:
        im = blur(im, r)
        base = im if base is None else Image.alpha_composite(base, im)
    return base


def bloom(im: Image.Image, threshold=200, radius=28, strength=0.75) -> Image.Image:
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    lum = a.mean(axis=2, keepdims=True)
    mask = np.clip((lum - threshold) / (255 - threshold), 0, 1)
    bright = Image.fromarray((a * mask).astype(np.uint8))
    glow = np.asarray(bright.filter(ImageFilter.GaussianBlur(radius))).astype(np.float32)
    glow2 = np.asarray(bright.filter(ImageFilter.GaussianBlur(radius * 3))).astype(np.float32)
    out = 255 - (255 - a) * (255 - (glow + glow2 * 0.6) * strength).clip(0, 255) / 255   # screen
    return Image.fromarray(out.clip(0, 255).astype(np.uint8)).convert("RGBA")


def light_rays(size, center, color, n=26, length=900, spread=0.05, alpha=38, seed=3):
    """광원에서 퍼지는 부드러운 빛줄기 레이어 (RGBA)."""
    from PIL import ImageDraw
    rnd = np.random.default_rng(seed)
    w, h = size
    lay = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    cx, cy = center
    for i in range(n):
        a = rnd.uniform(0, math.pi * 2)
        wdt = rnd.uniform(spread * 0.4, spread)
        ln = length * rnd.uniform(0.5, 1.0)
        pts = [(cx, cy), (cx + ln * math.cos(a - wdt), cy + ln * math.sin(a - wdt)),
               (cx + ln * math.cos(a + wdt), cy + ln * math.sin(a + wdt))]
        d.polygon(pts, fill=color + (int(alpha * rnd.uniform(0.4, 1.0)),))
    lay = lay.filter(ImageFilter.GaussianBlur(28))
    # 광원에서 멀어질수록 흐려지게
    yy, xx = np.mgrid[0:h, 0:w]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    fall = np.clip(1 - dist / length, 0, 1) ** 2.2
    arr = np.asarray(lay).astype(np.float32)
    arr[..., 3] *= fall
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def noise_clouds(size, color, scale=180, octaves=5, threshold=0.52, alpha=150, seed=1, y_range=(0.0, 1.0)):
    """값 노이즈(fractal)로 만든 부드러운 구름/안개 레이어."""
    w, h = size
    rnd = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        s = max(2, int(scale / (2 ** o)))
        gw, gh = w // s + 2, h // s + 2
        grid = rnd.random((gh, gw)).astype(np.float32)
        im = Image.fromarray((grid * 255).astype(np.uint8)).resize((gw * s, gh * s), Image.BICUBIC)
        acc += np.asarray(im, np.float32)[:h, :w] / 255 * amp
        tot += amp
        amp *= 0.5
    acc /= tot
    yy = np.linspace(0, 1, h)[:, None]
    band = np.clip((yy - y_range[0]) / 0.08, 0, 1) * np.clip((y_range[1] - yy) / 0.08, 0, 1)
    a = np.clip((acc - threshold) / (1 - threshold), 0, 1) ** 1.2 * band
    out = np.zeros((h, w, 4), np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = color
    out[..., 3] = (a * alpha).astype(np.uint8)
    return Image.fromarray(out, "RGBA").filter(ImageFilter.GaussianBlur(4))


def grade(im: Image.Image, vignette=0.45, grain=7, warm=(1.0, 1.0, 1.0), seed=5) -> Image.Image:
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    v = 1 - vignette * np.clip(d - 0.55, 0, 1) ** 1.5
    a *= v[..., None]
    a *= np.array(warm, np.float32)
    rnd = np.random.default_rng(seed)
    n = rnd.normal(0, grain, (h, w, 1)).astype(np.float32)
    a += n
    # 종이 결 (아주 약하게)
    tex = rnd.random((h // 3 + 1, w // 3 + 1)).astype(np.float32)
    tex = np.asarray(Image.fromarray((tex * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)
                     .filter(ImageFilter.GaussianBlur(1.2)), np.float32)[..., None] / 255 - 0.5
    a += tex * 10
    return Image.fromarray(a.clip(0, 255).astype(np.uint8)).convert("RGBA")


def bokeh(size, items, blur_r=9):
    """앞쪽에 흐릿하게 떠 있는 빛 방울 레이어."""
    from PIL import ImageDraw
    lay = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for x, y, r, col, a in items:
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))
    return lay.filter(ImageFilter.GaussianBlur(blur_r))


def screen(base: Image.Image, top: Image.Image) -> Image.Image:
    return ImageChops.screen(base.convert("RGB"), top.convert("RGB")).convert("RGBA")
