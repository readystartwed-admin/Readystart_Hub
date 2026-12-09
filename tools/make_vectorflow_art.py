"""VectorFlow 아이콘 · 로딩 그림 · 설치 프로그램 그림을 코드로 그린다. (같은 seed → 항상 같은 그림)

python tools/make_vectorflow_art.py
 → assets/vectorflow.png · vectorflow.ico · art_vectorflow.jpg
 → installer/vectorflow_wizard_314.bmp · _785.bmp · vectorflow_small_55/138.png · vectorflow_back.png
그림 내용: 물체 주위를 도는 유선(흐름) + 힘 벡터 화살표 + 응력 등고선 색(파랑 → 빨강)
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
JET = ["#1e40ff", "#0ea5e9", "#22d3ee", "#34d399", "#a3e635", "#facc15", "#fb923c", "#ef4444"]


def jet(t):
    t = min(max(t, 0), 1) * (len(JET) - 1)
    i = int(t)
    j = min(i + 1, len(JET) - 1)
    a, b = QColor(JET[i]), QColor(JET[j])
    f = t - i
    return QColor(int(a.red() + (b.red() - a.red()) * f), int(a.green() + (b.green() - a.green()) * f),
                  int(a.blue() + (b.blue() - a.blue()) * f))


def flow(x, y, cx, cy, R):
    """원기둥 주위 포텐셜 흐름 속도 (U=1)"""
    dx, dy = x - cx, y - cy
    r2 = dx * dx + dy * dy
    if r2 < R * R:
        return 0.0, 0.0
    k = R * R / (r2 * r2)
    return 1 - k * (dx * dx - dy * dy), -k * 2 * dx * dy


def art(w=1200, h=1600, seed=5):
    rnd = random.Random(seed)
    img = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, QColor("#030b14"))
    g.setColorAt(1, QColor("#08243a"))
    p.fillRect(0, 0, w, h, g)
    for col, fx, fy, r, a in [("#0e7490", .3, .35, .7, 110), ("#1d4ed8", .85, .8, .6, 90), ("#f97316", .2, .95, .35, 60)]:
        rg = QRadialGradient(w * fx, h * fy, w * r)
        c = QColor(col)
        c.setAlpha(a)
        rg.setColorAt(0, c)
        c2 = QColor(col)
        c2.setAlpha(0)
        rg.setColorAt(1, c2)
        p.fillRect(0, 0, w, h, rg)
    cx, cy, R = w * .52, h * .5, w * .17
    # 유선
    for k in range(46):
        y0 = h * (0.08 + 0.84 * k / 45) + rnd.uniform(-4, 4)
        x, y = -20.0, y0
        path = QPainterPath(QPointF(x, y))
        speeds = []
        for _ in range(700):
            u, v = flow(x, y, cx, cy, R)
            s = math.hypot(u, v) or 1e-9
            x += u / s * 4
            y += v / s * 4
            path.lineTo(x, y)
            speeds.append(s)
            if x > w + 20:
                break
        sp = max(speeds)
        col = jet((sp - 0.6) / 1.4)
        col.setAlpha(150)
        p.setPen(QPen(col, 2.2 if k % 3 else 3.4))
        p.drawPath(path)
    # 물체 (응력 등고선처럼 칠한 원판)
    for i in range(24, 0, -1):
        t = i / 24
        rg = QRadialGradient(cx - R * .25, cy - R * .25, R * 1.3)
        c = jet(1 - t)
        rg.setColorAt(0, c.lighter(115))
        rg.setColorAt(1, c.darker(140))
        p.setPen(Qt.NoPen)
        p.setBrush(rg)
        p.drawEllipse(QPointF(cx, cy), R * t, R * t)
    p.setBrush(QColor("#030b14"))
    p.drawEllipse(QPointF(cx, cy), R * .28, R * .28)
    # 힘 벡터
    for ang in (-60, 25, 150, 230):
        a = math.radians(ang)
        sx, sy = cx + math.cos(a) * R * 1.95, cy + math.sin(a) * R * 1.95
        ex, ey = cx + math.cos(a) * R * 1.08, cy + math.sin(a) * R * 1.08
        p.setPen(QPen(QColor("#ffffff"), 7, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(sx, sy), QPointF(ex, ey))
        hx, hy = math.cos(a), math.sin(a)
        nx, ny = -hy, hx
        head = QPainterPath(QPointF(ex, ey))
        head.lineTo(ex + hx * 46 + nx * 22, ey + hy * 46 + ny * 22)
        head.lineTo(ex + hx * 46 - nx * 22, ey + hy * 46 - ny * 22)
        head.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawPath(head)
    p.end()
    return img


def icon(size=512):
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(size * .02, size * .02, size * .96, size * .96)
    path = QPainterPath()
    path.addRoundedRect(r, size * .2, size * .2)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#0b2a44"))
    g.setColorAt(1, QColor("#041019"))
    p.fillPath(path, g)
    p.setClipPath(path)
    # 흐름선 3줄 (파랑 → 청록 → 주황)
    for i, col in enumerate(["#38bdf8", "#38e1c6", "#fb923c"]):
        y = size * (0.36 + i * 0.14)
        fp = QPainterPath(QPointF(size * .08, y))
        fp.cubicTo(size * .35, y - size * .22, size * .6, y + size * .2, size * .92, y - size * .06)
        p.setPen(QPen(QColor(col), size * .055, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(fp)
    # 힘 화살표 (위에서 아래로)
    p.setPen(QPen(QColor("#ffffff"), size * .07, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(size * .5, size * .1), QPointF(size * .5, size * .32))
    head = QPainterPath(QPointF(size * .5, size * .44))
    head.lineTo(size * .39, size * .28)
    head.lineTo(size * .61, size * .28)
    head.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawPath(head)
    p.end()
    return img


def main():
    app = QGuiApplication(sys.argv)  # noqa: F841
    a = art()
    a.save(os.path.join(ROOT, "assets", "art_vectorflow.jpg"), "JPG", 90)
    ic = icon()
    png = os.path.join(ROOT, "assets", "vectorflow.png")
    ic.save(png)
    from PIL import Image, ImageFilter
    sizes = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)]
    Image.open(png).resize((256, 256), Image.LANCZOS).save(os.path.join(ROOT, "assets", "vectorflow.ico"), sizes=sizes,
                                                           bitmap_format="bmp")
    src = Image.open(os.path.join(ROOT, "assets", "art_vectorflow.jpg")).convert("RGB")
    for w, h in ((236, 314), (589, 785)):
        sw, sh = src.size
        s = max(w / sw, h / sh)
        cw, ch = w / s, h / s
        x, y = (sw - cw) * .5, (sh - ch) * .5
        src.resize((w, h), Image.LANCZOS, box=(x, y, x + cw, y + ch)).save(
            os.path.join(ROOT, "installer", f"vectorflow_wizard_{h}.bmp"), "BMP")
    for sz in (55, 138):
        Image.open(png).resize((sz, sz), Image.LANCZOS).save(os.path.join(ROOT, "installer", f"vectorflow_small_{sz}.png"))
    sw, sh = src.size
    th = sw * 1080 / 1491
    back = src.crop((0, int((sh - th) / 2), sw, int((sh + th) / 2))).resize((1491, 1080), Image.LANCZOS)
    back.filter(ImageFilter.GaussianBlur(28)).save(os.path.join(ROOT, "installer", "vectorflow_back.png"))
    print("ok")


if __name__ == "__main__":
    main()
