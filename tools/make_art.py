"""Nexus / Readystart Hub 아트워크(로딩 화면·로그인·설치 프로그램 그림) 생성기.

캐릭터 일러스트는 tools/illustration.py 에서 그린다 (render() 는 예전 선·연결점 그림).
python tools/make_art.py  → assets/art_nexus.png, assets/art_hub.png, installer/*.bmp
같은 seed 로 항상 같은 그림이 나온다.
"""
import math
import os
import random
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PALETTES = {
    # 바탕 위/아래, 띠 색들, 빛 점 색
    "nexus": dict(top="#020b12", bottom="#06202c", ribbons=["#5fd4ff", "#2b7bff", "#18c3b0"],
                  blobs=[("#0d6e9c", .55, .30, .65), ("#1b3fb8", .85, .80, .55), ("#f37021", .15, .95, .35)],
                  node="#9fe8ff", seed=7),
    "hub": dict(top="#08061a", bottom="#1a0f2e", ribbons=["#ff7a45", "#ff3d7f", "#8b5cff"],
                blobs=[("#5b2bd6", .70, .25, .65), ("#d6336c", .20, .85, .55), ("#ff8a3d", .95, .90, .40)],
                node="#ffd0b8", seed=11),
}


def render(name, w=1600, h=1200):
    pal = PALETTES[name]
    rnd = random.Random(pal["seed"])
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, w * .3, h)
    g.setColorAt(0, QColor(pal["top"]))
    g.setColorAt(1, QColor(pal["bottom"]))
    p.fillRect(img.rect(), g)
    # 부드러운 빛 덩어리
    for col, fx, fy, fr in pal["blobs"]:
        rg = QRadialGradient(QPointF(w * fx, h * fy), max(w, h) * fr)
        c0 = QColor(col); c0.setAlpha(150)
        c1 = QColor(col); c1.setAlpha(0)
        rg.setColorAt(0, c0); rg.setColorAt(1, c1)
        p.fillRect(img.rect(), rg)
    # 흐르는 빛의 띠 (비단 물결)
    p.setCompositionMode(QPainter.CompositionMode_Plus)
    for bi, col in enumerate(pal["ribbons"]):
        base_y = h * (0.35 + 0.18 * bi)
        amp = h * (0.16 + 0.05 * bi)
        ph = rnd.random() * math.pi * 2
        for k in range(70):
            t = k / 70
            path = QPainterPath()
            for i in range(0, 61):
                x = -50 + (w + 100) * i / 60
                y = (base_y + amp * math.sin(x / w * math.pi * 1.6 + ph + t * 1.2)
                     + amp * .35 * math.sin(x / w * math.pi * 4.2 + ph * 2 - t * 2.0) + (t - .5) * h * .10)
                path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
            c = QColor(col)
            c.setAlpha(int(10 + 22 * math.sin(math.pi * t)))
            p.setPen(QPen(c, 1.3))
            p.drawPath(path)
    # 연결망 (Nexus = 모든 업무의 연결)
    pts = []
    for _ in range(46):
        x = rnd.uniform(w * .30, w * 1.02)
        y = rnd.uniform(h * .05, h * .95)
        pts.append(QPointF(x, y))
    for i, a in enumerate(pts):
        near = sorted(pts, key=lambda b: (a.x() - b.x()) ** 2 + (a.y() - b.y()) ** 2)[1:4]
        for b in near:
            d = math.hypot(a.x() - b.x(), a.y() - b.y())
            c = QColor(pal["node"]); c.setAlpha(int(max(0, 70 - d / 6)))
            p.setPen(QPen(c, 1.0))
            p.drawLine(a, b)
    for a in pts:
        r = rnd.choice([1.5, 2, 2.5, 3.5, 5])
        rg = QRadialGradient(a, r * 6)
        c0 = QColor(pal["node"]); c0.setAlpha(110)
        c1 = QColor(pal["node"]); c1.setAlpha(0)
        rg.setColorAt(0, c0); rg.setColorAt(1, c1)
        p.setPen(Qt.NoPen)
        p.setBrush(rg)
        p.drawEllipse(a, r * 6, r * 6)
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawEllipse(a, r * .6, r * .6)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    # 아래쪽 살짝 어둡게 (글자 가독성)
    vg = QLinearGradient(0, h * .6, 0, h)
    vg.setColorAt(0, QColor(0, 0, 0, 0)); vg.setColorAt(1, QColor(0, 0, 0, 90))
    p.fillRect(img.rect(), vg)
    p.end()
    return img


def crop(img, w, h, fx=0.5):
    """비율을 맞춰 잘라 낸 뒤 크기 조절."""
    sw, sh = img.width(), img.height()
    scale = max(w / sw, h / sh)
    cw, ch = w / scale, h / scale
    x = (sw - cw) * fx
    y = (sh - ch) / 2
    return img.copy(int(x), int(y), int(cw), int(ch)).scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def hub_icon(size=256):
    """Readystart Hub 아이콘: 노을색 그라데이션 타일 + 가운데 허브와 6개 연결점."""
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(size * .04, size * .04, size * .92, size * .92)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, QColor("#ff9a4d")); g.setColorAt(.5, QColor("#ff3d7f")); g.setColorAt(1, QColor("#7b4dff"))
    path = QPainterPath(); path.addRoundedRect(r, size * .2, size * .2)
    p.fillPath(path, g)
    c = r.center()
    rad = size * .27
    pts = [QPointF(c.x() + rad * math.cos(math.pi / 3 * i - math.pi / 2),
                   c.y() + rad * math.sin(math.pi / 3 * i - math.pi / 2)) for i in range(6)]
    p.setPen(QPen(QColor(255, 255, 255, 235), size * .035, Qt.SolidLine, Qt.RoundCap))
    for i, a in enumerate(pts):
        p.drawLine(c, a)
        p.drawLine(a, pts[(i + 1) % 6])
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    for a in pts:
        p.drawEllipse(a, size * .055, size * .055)
    p.drawEllipse(c, size * .1, size * .1)
    p.setBrush(QColor("#ff3d7f"))
    p.drawEllipse(c, size * .045, size * .045)
    p.end()
    return img


def nexus_icon(size=256):
    """Nexus 실행 파일 아이콘 = 앱 타일 (Adobe 앱 아이콘 구성)."""
    sys.path.insert(0, ROOT)
    from app import theme
    from app.products import NEXUS
    from app.ui.spectrum import paint_tile
    theme.load_fonts()
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    m = size * 0.03
    paint_tile(p, QRectF(m, m, size - 2 * m, size - 2 * m), NEXUS.code, NEXUS.tile_bg, NEXUS.tile_fg)
    p.end()
    png = os.path.join(ROOT, "assets", "app.png")
    img.save(png)
    from PIL import Image
    Image.open(png).save(os.path.join(ROOT, "assets", "app.ico"),
                         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def wizard_image(name: str, w: int, h: int):
    """설치 프로그램 왼쪽 세로 그림. 사용자가 준 그림(assets/art_*.jpg)에서 만든다.

    글자(NEXUS / READY START HUB)가 잘리지 않게 폭에 맞춰 아래에 두고,
    위에 남는 곳은 그림 맨 위 색을 이어 가는 그라데이션으로 채운다.
    """
    from PIL import Image
    src = Image.open(os.path.join(ROOT, "assets", f"art_{name}.jpg")).convert("RGB")
    sw, sh = src.size
    fg = src.resize((w, int(sh * w / sw)), Image.LANCZOS)
    top = h - fg.height
    # 위쪽 빈 곳: 그림 맨 위 색을 하늘처럼 위로 이어 가며 조금씩 짙게
    strip = fg.crop((0, 0, w, max(2, fg.height // 40))).resize((1, 1), Image.BOX)
    r0, g0, b0 = strip.getpixel((0, 0))
    r1, g1, b1 = int(r0 * .55), int(g0 * .55), int(b0 * .62)
    bg = Image.new("RGB", (w, h), (r0, g0, b0))
    for y in range(max(0, top)):
        t = 1 - y / max(1, top)
        bg.paste((int(r0 + (r1 - r0) * t), int(g0 + (g1 - g0) * t), int(b0 + (b1 - b0) * t)), (0, y, w, y + 1))
    mask = Image.new("L", fg.size, 255)
    fade = int(fg.height * 0.10)
    for i in range(fade):          # 그림 위쪽을 부드럽게 녹여서 이어 붙임
        mask.paste(int(255 * (i / fade) ** 1.2), (0, i, fg.width, i + 1))
    bg.paste(fg, (0, max(0, top)), mask)
    return bg


def main():
    """설치 프로그램 그림·아이콘을 만든다.

    로딩·로그인·설치 그림은 사용자가 준 그림(assets/art_nexus.jpg, assets/art_hub.jpg)을 쓴다.
    --illustrate 를 붙이면 예전처럼 코드로 그린 일러스트로 다시 만든다.
    """
    app = QGuiApplication(sys.argv)  # noqa: F841
    os.makedirs(os.path.join(ROOT, "installer"), exist_ok=True)
    if "--illustrate" in sys.argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import illustration
        for name in ("nexus", "hub"):
            getattr(illustration, name)().save(os.path.join(ROOT, "assets", f"art_{name}.jpg"), "JPG", 90)
    for name in ("nexus", "hub"):
        for sw, sh in ((164, 314), (410, 785)):
            wizard_image(name, sw, sh).save(os.path.join(ROOT, "installer", f"{name}_wizard_{sw}.bmp"), "BMP")
    nexus_icon()
    # Readystart Hub 아이콘(assets/hub.png · hub.ico)은 사용자가 준 로고 그림에서 만든 것을 그대로 쓴다.
    png = os.path.join(ROOT, "assets", "hub.png")
    # 설치 프로그램 작은 그림 (오른쪽 위, 투명 PNG) + 전체 배경 그림 (497:360 비율)
    for name, src in (("nexus", os.path.join(ROOT, "assets", "app.png")), ("hub", png)):
        im = QImage(src)
        for sz in (55, 138):
            im.scaled(sz, sz, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(
                os.path.join(ROOT, "installer", f"{name}_small_{sz}.png"))
        back = os.path.join(ROOT, "installer", f"{name}_back.png")
        crop(QImage(os.path.join(ROOT, "assets", f"art_{name}.jpg")), 1491, 1080, fx=.5).save(back)
        from PIL import Image, ImageFilter   # 글자가 잘 읽히게 바탕 그림은 흐리게
        Image.open(back).convert("RGB").filter(ImageFilter.GaussianBlur(28)).save(back)
    print("ok")


if __name__ == "__main__":
    main()
