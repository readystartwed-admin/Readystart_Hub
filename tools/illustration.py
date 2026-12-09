"""Nexus / Nexus Hub 캐릭터 일러스트 (Adobe 앱 시작 화면 같은 '작품' 일러스트).

외부 그림 없이 QPainter 로 직접 그린 뒤 paint_fx 로 빛·안개·원근 흐림·질감을 입힌다.
- nexus: 해 질 녘, 빛나는 부품 블록(BOM 층) 위에서 톱니바퀴를 들어 올린 엔지니어
- hub  : 보랏빛 밤하늘, 초승달에 앉아 노트북을 펼친 사람과 주위를 도는 앱 타일
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker,
                           QPen, QRadialGradient)

import paint_fx as fx

W, H = 1600, 1200


# 기본 도구 -------------------------------------------------------------------
def C(h, a=255):
    c = QColor(h)
    c.setAlpha(a)
    return c


def layer():
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    return img, p


def glow(p, center, r, col, alpha=140):
    g = QRadialGradient(center, r)
    g.setColorAt(0, C(col, alpha))
    g.setColorAt(0.4, C(col, int(alpha * 0.35)))
    g.setColorAt(1, C(col, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(center, r, r)


def stroke_path(pts, width):
    path = QPainterPath(QPointF(*pts[0]))
    if len(pts) == 3:
        path.quadTo(QPointF(*pts[1]), QPointF(*pts[2]))
    else:
        for q in pts[1:]:
            path.lineTo(QPointF(*q))
    st = QPainterPathStroker()
    st.setWidth(width)
    st.setCapStyle(Qt.RoundCap)
    st.setJoinStyle(Qt.RoundJoin)
    return st.createStroke(path).simplified()


def shade(p, path, base, light=(1, -1), hi=70, lo=110, rim=None, rim_w=6, rim_a=230, hi_col="#ffffff",
          lo_col="#0a0820"):
    """도형을 칠하고 빛 방향에 따라 밝은 면/어두운 면, 가장자리 빛(rim light)을 넣는다."""
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(C(base) if isinstance(base, str) else base)
    p.drawPath(path)
    p.setClipPath(path)
    r = path.boundingRect()
    lx, ly = light
    n = math.hypot(lx, ly) or 1
    lx, ly = lx / n, ly / n
    c = r.center()
    rad = max(r.width(), r.height()) / 2
    g = QLinearGradient(QPointF(c.x() + lx * rad, c.y() + ly * rad), QPointF(c.x() - lx * rad, c.y() - ly * rad))
    g.setColorAt(0, C(hi_col, hi))
    g.setColorAt(0.45, C(hi_col, 0))
    g.setColorAt(0.55, C(lo_col, 0))
    g.setColorAt(1, C(lo_col, lo))
    p.setBrush(g)
    p.drawRect(r.adjusted(-2, -2, 2, 2))
    if rim:
        crescent = path.subtracted(path.translated(-lx * rim_w, -ly * rim_w))
        p.setBrush(C(rim, rim_a))
        p.drawPath(crescent)
    p.restore()


def ellipse_path(c, rx, ry):
    path = QPainterPath()
    path.addEllipse(c, rx, ry)
    return path


def poly_path(pts):
    path = QPainterPath(QPointF(*pts[0]) if isinstance(pts[0], tuple) else pts[0])
    for q in pts[1:]:
        path.lineTo(QPointF(*q) if isinstance(q, tuple) else q)
    path.closeSubpath()
    return path


def soft_shadow(p, c, rx, ry, alpha=110):
    g = QRadialGradient(c, rx)
    g.setColorAt(0, C("#000000", alpha))
    g.setColorAt(1, C("#000000", 0))
    p.save()
    p.translate(c)
    p.scale(1, ry / rx)
    p.translate(-c)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(c, rx, rx)
    p.restore()


def stars(p, rnd, n, top, bottom, col="#ffffff"):
    p.setPen(Qt.NoPen)
    for _ in range(n):
        x, y = rnd.uniform(0, W), rnd.uniform(top, bottom)
        r = rnd.choice([0.8, 1.1, 1.4, 1.8, 2.6])
        a = int(rnd.randint(60, 230) * (1 - (y - top) / (bottom - top) * 0.7))
        p.setBrush(C(col, a))
        p.drawEllipse(QPointF(x, y), r, r)
        if r > 2.2:
            glow(p, QPointF(x, y), 12, col, 70)


def ridge(p, base, amp, top_col, bottom_col, phase, freq=1.0, rough=0.0, rnd=None, light_col=None):
    """산맥/언덕: 위→아래 그라데이션, 윗선 빛."""
    path = QPainterPath(QPointF(0, H))
    pts = []
    for i in range(0, 161):
        x = W * i / 160
        y = base - amp * (0.55 * math.sin(x / W * math.pi * 2 * freq + phase)
                          + 0.3 * math.sin(x / W * math.pi * 5.3 * freq + phase * 1.7)
                          + 0.15 * math.sin(x / W * math.pi * 13 * freq + phase * 0.3))
        if rough and rnd:
            y += rnd.uniform(-rough, rough)
        pts.append((x, y))
        path.lineTo(x, y)
    path.lineTo(W, H)
    path.closeSubpath()
    top = min(y for _, y in pts)
    g = QLinearGradient(0, top, 0, base + amp + 160)
    g.setColorAt(0, C(top_col))
    g.setColorAt(1, C(bottom_col))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawPath(path)
    if light_col:
        line = QPainterPath(QPointF(*pts[0]))
        for q in pts[1:]:
            line.lineTo(QPointF(*q))
        p.setPen(QPen(C(light_col, 90), 3))
        p.setBrush(Qt.NoBrush)
        p.drawPath(line)


def gear_path(c, r, teeth, rot=0.0, hole=0.32):
    path = QPainterPath()
    n = teeth * 4
    for i in range(n + 1):
        a = rot + math.pi * 2 * i / n
        rr = r if (i % 4) in (0, 1) else r * 0.80
        pt = QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    return path.subtracted(ellipse_path(c, r * hole, r * hole))


def hex_path(c, r, rot=0.3, hole=0.45):
    path = poly_path([QPointF(c.x() + r * math.cos(rot + math.pi / 3 * i), c.y() + r * math.sin(rot + math.pi / 3 * i))
                      for i in range(6)])
    return path.subtracted(ellipse_path(c, r * hole, r * hole))


def sparkle(p, c, r, col, a=230):
    path = QPainterPath()
    path.moveTo(c.x(), c.y() - r * 2.2)
    path.quadTo(c.x(), c.y(), c.x() + r * 2.2, c.y())
    path.quadTo(c.x(), c.y(), c.x(), c.y() + r * 2.2)
    path.quadTo(c.x(), c.y(), c.x() - r * 2.2, c.y())
    path.quadTo(c.x(), c.y(), c.x(), c.y() - r * 2.2)
    glow(p, c, r * 4, col, 90)
    p.setPen(Qt.NoPen)
    p.setBrush(C(col, a))
    p.drawPath(path)


# 사람 -----------------------------------------------------------------------
SKIN, SKIN_SH, SKIN_HI = "#f2c4a0", "#cf8f6c", "#ffe2c8"
HAIR = "#211833"


def face(p, cx, cy, s, light, rim, facing=1, bun=True, hair=HAIR):
    if bun:
        shade(p, ellipse_path(QPointF(cx - 29 * s * facing, cy - 27 * s), 18 * s, 18 * s), hair, light, 40, 60,
              rim=rim, rim_w=4 * s)
    # 목
    neck = poly_path([(cx - 10 * s, cy + 18 * s), (cx + 10 * s, cy + 18 * s), (cx + 11 * s, cy + 50 * s),
                      (cx - 11 * s, cy + 50 * s)])
    shade(p, neck, SKIN_SH, light, 20, 90)
    # 얼굴
    head = ellipse_path(QPointF(cx, cy), 31 * s, 35 * s)
    shade(p, head, SKIN, light, 70, 80, rim=rim, rim_w=5 * s, rim_a=200, lo_col="#7a3b2a")
    # 머리카락 (앞머리 + 옆)
    path = QPainterPath()
    path.moveTo(cx - 34 * s * facing, cy + 14 * s)
    path.cubicTo(cx - 44 * s * facing, cy - 44 * s, cx + 24 * s * facing, cy - 56 * s, cx + 35 * s * facing, cy - 10 * s)
    path.cubicTo(cx + 12 * s * facing, cy - 24 * s, cx - 4 * s * facing, cy - 18 * s, cx - 13 * s * facing, cy + 4 * s)
    path.cubicTo(cx - 19 * s * facing, cy + 16 * s, cx - 28 * s * facing, cy + 24 * s, cx - 34 * s * facing, cy + 14 * s)
    shade(p, path, hair, light, 50, 60, rim=rim, rim_w=4 * s, rim_a=160)
    # 머리 윤기
    p.setPen(QPen(C("#ffffff", 60), 3 * s, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(cx - 22 * s, cy - 44 * s, 40 * s, 36 * s), 60 * 16, 70 * 16)
    # 얼굴 그림자 (앞머리 아래)
    p.setPen(Qt.NoPen)
    p.setBrush(C("#7a3b2a", 45))
    p.drawEllipse(QPointF(cx + 6 * s * facing, cy - 8 * s), 20 * s, 8 * s)
    # 귀
    shade(p, ellipse_path(QPointF(cx - 17 * s * facing, cy + 5 * s), 6 * s, 8 * s), SKIN_SH, light, 30, 60)
    # 눈(감은 눈, 속눈썹), 눈썹, 볼, 코
    p.setPen(QPen(C("#2b1f33"), 2.6 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(cx + 9 * s * facing - 6 * s, cy - 1 * s, 12 * s, 8 * s), 200 * 16, 140 * 16)
    p.drawLine(QPointF(cx + 15 * s * facing, cy + 3 * s), QPointF(cx + 19 * s * facing, cy + 1 * s))
    p.setPen(QPen(C(hair, 200), 2.4 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(cx + 4 * s * facing - 2 * s, cy - 14 * s, 18 * s, 8 * s), 30 * 16, 120 * 16)
    p.setPen(Qt.NoPen)
    p.setBrush(C("#ff7d6b", 110))
    p.drawEllipse(QPointF(cx + 19 * s * facing, cy + 15 * s), 7 * s, 4.5 * s)
    p.setPen(QPen(C("#b06a50", 160), 2 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(cx + 28 * s * facing, cy + 6 * s), QPointF(cx + 30 * s * facing, cy + 12 * s))


def engineer(p, fx_, fy, s, light=(0.6, -1), rim="#bff4ff"):
    P = lambda x, y: (fx_ + x * s, fy + y * s)  # noqa: E731
    jacket, jacket_dk, pants, pants_dk = "#ff7a3d", "#c2461d", "#1d2f55", "#152341"
    soft_shadow(p, QPointF(fx_ + 10 * s, fy + 2 * s), 90 * s, 16 * s, 150)
    # 다리 + 신발
    shade(p, stroke_path([P(-16, -150), P(-20, -80), P(-24, -10)], 31 * s), pants_dk, light, 30, 80)
    shade(p, stroke_path([P(16, -150), P(24, -80), P(30, -10)], 31 * s), pants, light, 40, 70, rim=rim, rim_w=4 * s,
          rim_a=140)
    for x0, w0 in ((-50, 44), (12, 46)):
        sh = QPainterPath()
        sh.addRoundedRect(QRectF(*P(x0, -16), w0 * s, 20 * s), 10 * s, 10 * s)
        shade(p, sh, "#f4efe6", light, 40, 70)
        p.setPen(Qt.NoPen)
        p.setBrush(C("#3a3a4a"))
        p.drawRect(QRectF(*P(x0 + 3, 0), (w0 - 6) * s, 4 * s))
    # 뒤팔 (태블릿)
    shade(p, stroke_path([P(-42, -268), P(-68, -205), P(-26, -186)], 25 * s), jacket_dk, light, 20, 90)
    # 몸통
    body = QPainterPath()
    body.moveTo(*P(-52, -284))
    body.cubicTo(*P(-30, -302), *P(32, -302), *P(52, -284))
    body.lineTo(*P(46, -150))
    body.cubicTo(*P(20, -136), *P(-20, -136), *P(-46, -150))
    body.closeSubpath()
    shade(p, body, jacket, light, 80, 120, rim=rim, rim_w=6 * s, rim_a=220, lo_col="#3a0f10")
    # 옷 주름, 지퍼, 깃, 허리 밴드
    p.setPen(QPen(C("#8a2e12", 120), 3 * s, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(*P(4, -292)), QPointF(*P(2, -150)))
    p.drawArc(QRectF(*P(-40, -230), 30 * s, 40 * s), 200 * 16, 80 * 16)
    p.drawArc(QRectF(*P(14, -210), 26 * s, 36 * s), 260 * 16, 70 * 16)
    collar = poly_path([P(-24, -296), P(4, -266), P(-6, -300)])
    shade(p, collar, "#ffa070", light, 50, 40)
    collar2 = poly_path([P(28, -296), P(6, -266), P(16, -300)])
    shade(p, collar2, "#ff8a52", light, 50, 40)
    band = QPainterPath()
    band.addRoundedRect(QRectF(*P(-46, -164), 92 * s, 16 * s), 6 * s, 6 * s)
    shade(p, band.intersected(body), "#d9542a", light, 30, 70)
    # 태블릿
    p.save()
    p.translate(*P(-30, -198))
    p.rotate(-12)
    tab = QPainterPath()
    tab.addRoundedRect(QRectF(-48 * s, -33 * s, 96 * s, 64 * s), 9 * s, 9 * s)
    shade(p, tab, "#1b2540", (0.6, -1), 40, 60)
    scr = QLinearGradient(-40 * s, -26 * s, 40 * s, 26 * s)
    scr.setColorAt(0, C("#c8f6ff"))
    scr.setColorAt(1, C("#3fb7e6"))
    p.setBrush(scr)
    p.drawRoundedRect(QRectF(-41 * s, -26 * s, 82 * s, 51 * s), 5 * s, 5 * s)
    p.setPen(QPen(C("#0b3a52", 170), 3 * s, Qt.SolidLine, Qt.RoundCap))
    for i in range(3):
        p.drawLine(QPointF(-32 * s, (-13 + i * 12) * s), QPointF((14 - i * 9) * s, (-13 + i * 12) * s))
    p.setPen(Qt.NoPen)
    p.setBrush(C("#ff7a3d"))
    p.drawRoundedRect(QRectF(20 * s, -16 * s, 14 * s, 26 * s), 3 * s, 3 * s)
    p.restore()
    glow(p, QPointF(*P(-30, -198)), 70 * s, "#7fe3ff", 70)
    shade(p, ellipse_path(QPointF(*P(-20, -186)), 12 * s, 12 * s), SKIN, light, 40, 60)
    # 머리
    face(p, fx_ + 4 * s, fy - 340 * s, s, light, rim)
    # 앞팔 (위로)
    shade(p, stroke_path([P(40, -268), P(92, -330), P(104, -412)], 27 * s), jacket, light, 70, 110, rim=rim,
          rim_w=6 * s, lo_col="#3a0f10")
    p.setPen(QPen(C("#8a2e12", 110), 3 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(*P(96, -386)), QPointF(*P(112, -392)))
    shade(p, ellipse_path(QPointF(*P(104, -424)), 15 * s, 15 * s), SKIN, light, 60, 50, rim=rim, rim_w=4 * s)


# 장면: Nexus -----------------------------------------------------------------
def nexus():
    rnd = random.Random(7)
    gear_c = QPointF(1042, 310)       # 빛나는 톱니바퀴 위치 (빛의 중심)

    # L0 하늘
    sky, p = layer()
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0.00, C("#050b1f"))
    g.setColorAt(0.30, C("#102a4c"))
    g.setColorAt(0.55, C("#1f5a74"))
    g.setColorAt(0.72, C("#c46f5a"))
    g.setColorAt(0.85, C("#f6a868"))
    g.setColorAt(1.00, C("#ffd29a"))
    p.fillRect(QRectF(0, 0, W, H), g)
    stars(p, rnd, 220, 0, 560)
    sun = QPointF(820, 830)
    glow(p, sun, 700, "#ffb36b", 150)
    glow(p, sun, 300, "#fff0c8", 230)
    p.setBrush(C("#fff4dc"))
    p.drawEllipse(sun, 120, 120)
    p.end()

    # L1 먼 산 (안개 낀 원근)
    far, p = layer()
    ridge(p, 820, 120, "#7a6f9a", "#c98f86", 0.4, 0.8, 4, rnd, light_col="#ffd9b0")
    ridge(p, 880, 90, "#4d5f86", "#a77d84", 2.2, 1.1, 3, rnd, light_col="#ffcf9e")
    p.end()

    # L2 가까운 언덕
    mid, p = layer()
    ridge(p, 960, 70, "#25405f", "#1a2c46", 1.3, 1.2, 2, rnd, light_col="#ffb47a")
    ridge(p, 1060, 50, "#152640", "#0c1628", 3.9, 0.9, 2, rnd, light_col="#ff9a5c")
    p.end()

    # L3 앞쪽: 블록, 사람, 부품
    fg, p = layer()
    cx = 930
    soft_shadow(p, QPointF(cx, 1150), 360, 70, 170)
    blocks = [(1050, 560, 280, 80, "#5fd4ff"), (935, 410, 205, 66, "#8ee6ff"), (836, 280, 140, 56, "#d6f6ff")]
    for ty, bw, bd, bh, col in blocks:
        hw, hd = bw / 2, bd / 2
        t = [QPointF(cx, ty - hd), QPointF(cx + hw, ty), QPointF(cx, ty + hd), QPointF(cx - hw, ty)]
        left = poly_path([t[3], t[2], QPointF(t[2].x(), t[2].y() + bh), QPointF(t[3].x(), t[3].y() + bh)])
        right = poly_path([t[2], t[1], QPointF(t[1].x(), t[1].y() + bh), QPointF(t[2].x(), t[2].y() + bh)])
        top = poly_path(t)
        shade(p, left, QColor(col).darker(150), (1, -1), 40, 120, hi_col="#ffd3a0")
        shade(p, right, QColor(col).darker(210), (1, -1), 30, 120)
        shade(p, top, col, (0.4, -1), 120, 40)
        # 윗면 홈(부품 자리) + 가장자리 빛
        p.setPen(QPen(C("#ffffff", 150), 2))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline([t[3], t[0], t[1]])
        p.setPen(QPen(C("#0b3a52", 70), 2))
        inner = [QPointF(cx + (q.x() - cx) * 0.7, ty + (q.y() - ty) * 0.7) for q in t]
        p.drawPolygon(inner)
        # 옆면 무늬 (부품 번호판 느낌)
        p.setPen(QPen(C("#ffffff", 60), 2))
        for k in range(3):
            x = cx - hw * (0.75 - k * 0.22)
            y0 = ty + (x - (cx - hw)) / hw * hd
            p.drawLine(QPointF(x, y0 + bh * 0.3), QPointF(x, y0 + bh * 0.7))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#ffffff", 220))
        for k in range(4):
            x = cx + hw * (0.15 + k * 0.2)
            y0 = ty + hd - (x - cx) / hw * hd
            p.drawEllipse(QPointF(x, y0 + bh * 0.5), 2.6, 2.6)
    # 블록 위 소품
    shade(p, hex_path(QPointF(cx - 190, 1035), 28), "#ffcf7a", (0.6, -1), 90, 90, rim="#fff3d0")
    tag = QPainterPath()
    tag.addRoundedRect(QRectF(cx + 120, 1010, 74, 28), 7, 7)
    shade(p, tag, "#ff7a3d", (0.6, -1), 80, 90)
    shade(p, gear_path(QPointF(cx + 70, 925), 22, 8, 0.2), "#ffd28a", (0.6, -1), 80, 80)
    # 사람
    engineer(p, cx + 6, 838, 1.0, light=(0.5, -1))
    # 빛나는 톱니바퀴
    glow(p, gear_c, 260, "#7fe3ff", 120)
    glow(p, gear_c, 110, "#e8fbff", 200)
    shade(p, gear_path(gear_c, 66, 9, 0.2), "#f4fdff", (-0.5, 1), 0, 60, lo_col="#2aa7d6")
    p.setPen(Qt.NoPen)
    p.setBrush(C("#5fd4ff"))
    p.drawEllipse(gear_c, 13, 13)
    # 떠다니는 금속 부품
    for c, r, teeth, col in ((QPointF(1290, 560), 46, 8, "#ffcf7a"), (QPointF(1345, 650), 27, 7, "#ff7a3d")):
        soft_shadow(p, QPointF(c.x(), c.y() + r * 2.2), r * 1.1, r * 0.25, 60)
        shade(p, gear_path(c, r, teeth, 0.3), col, (-0.6, -1), 110, 120, rim="#fff3d0", rim_w=4)
    shade(p, hex_path(QPointF(600, 540), 32), "#e8f6fb", (0.8, -1), 90, 120, rim="#ffffff", rim_w=4)
    p.save()
    p.translate(660, 735)
    p.rotate(-18)
    plate = QPainterPath()
    plate.addRoundedRect(QRectF(-66, -22, 132, 44), 9, 9)
    for x in (-40, 0, 40):
        plate = plate.subtracted(ellipse_path(QPointF(x, 0), 7.5, 7.5))
    shade(p, plate, "#ffc76a", (0.7, -1), 110, 110, rim="#fff3d0", rim_w=4)
    p.restore()
    p.save()
    p.translate(1235, 850)
    p.rotate(28)
    shaft = QPainterPath()
    shaft.addRoundedRect(QRectF(-11, -6, 22, 76), 5, 5)
    shade(p, shaft, "#d7e7ee", (1, 0), 80, 110)
    p.setPen(QPen(C("#7f9fae", 160), 2.5))
    for y in range(4, 68, 8):
        p.drawLine(QPointF(-11, y), QPointF(11, y + 4))
    shade(p, hex_path(QPointF(0, -18), 24, 0, 0.0), "#eef7fb", (1, -1), 90, 110, rim="#ffffff", rim_w=3)
    p.restore()
    for x, y, r in ((520, 380, 8), (1440, 470, 7), (770, 300, 6), (1160, 200, 9), (1250, 330, 5)):
        sparkle(p, QPointF(x, y), r, "#ffffff")
    p.end()

    # 마무리 효과
    W2H = (W, H)
    clouds = fx.noise_clouds(W2H, (255, 196, 160), scale=260, threshold=0.55, alpha=150, seed=4, y_range=(0.18, 0.62))
    clouds2 = fx.noise_clouds(W2H, (120, 170, 210), scale=200, threshold=0.6, alpha=90, seed=9, y_range=(0.05, 0.45))
    fog = fx.noise_clouds(W2H, (255, 214, 180), scale=320, threshold=0.42, alpha=120, seed=12, y_range=(0.66, 0.86))
    img = fx.composite([(fx.to_pil(sky), 0.6), (clouds2, 2), (clouds, 1.5), (fx.to_pil(far), 2.5), (fog, 3),
                        (fx.to_pil(mid), 1.2)])
    img = fx.screen(img, fx.light_rays(W2H, (sun.x(), sun.y()), (255, 200, 150), n=44, length=900, spread=0.022, alpha=14))
    img = fx.composite([(img, 0), (fx.to_pil(fg), 0)])
    img = fx.screen(img, fx.light_rays(W2H, (gear_c.x(), gear_c.y()), (170, 235, 255), n=16, length=300,
                                       spread=0.03, alpha=22, seed=8))
    img = fx.bloom(img, threshold=190, radius=22, strength=0.55)
    bok = fx.bokeh(W2H, [(150, 1080, 60, (255, 190, 130), 70), (300, 1150, 38, (255, 220, 170), 60),
                         (1480, 1100, 70, (120, 220, 255), 60), (1380, 180, 30, (255, 255, 255), 40),
                         (90, 640, 26, (255, 200, 160), 50)], blur_r=14)
    img = fx.composite([(img, 0), (bok, 0)])
    img = fx.grade(img, vignette=0.5, grain=6, warm=(1.03, 1.0, 0.97))
    return fx.to_qimage(img)


# 장면: Hub -------------------------------------------------------------------
def sitter(p, hx, hy, s, light=(0.4, 1), rim="#ffd7a0"):
    P = lambda x, y: (hx + x * s, hy + y * s)  # noqa: E731
    top, top_dk, pants, pants_dk = "#ff5c8a", "#b8325f", "#2a1f4d", "#1c1538"
    shade(p, stroke_path([P(0, 0), P(70, -18), P(96, -24)], 33 * s), pants, light, 50, 70, rim=rim, rim_w=4 * s)
    shade(p, stroke_path([P(96, -24), P(100, 30), P(104, 78)], 31 * s), pants_dk, light, 40, 80)
    shoe = QPainterPath()
    shoe.addRoundedRect(QRectF(*P(88, 70), 48 * s, 19 * s), 9 * s, 9 * s)
    shade(p, shoe, "#f4efe6", light, 30, 70)
    shade(p, stroke_path([P(-24, -120), P(10, -70), P(58, -64)], 23 * s), top_dk, light, 20, 90)
    body = QPainterPath()
    body.moveTo(*P(-42, -136))
    body.cubicTo(*P(-24, -154), *P(24, -152), *P(35, -132))
    body.lineTo(*P(31, -8))
    body.cubicTo(*P(10, 6), *P(-24, 6), *P(-40, -6))
    body.closeSubpath()
    shade(p, body, top, light, 90, 110, rim=rim, rim_w=6 * s, lo_col="#2a0820")
    p.setPen(QPen(C("#8a1f45", 110), 3 * s, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(*P(-30, -110), 30 * s, 50 * s), 200 * 16, 90 * 16)
    # 노트북
    p.save()
    p.translate(*P(84, -46))
    p.rotate(-8)
    base = QPainterPath()
    base.addRoundedRect(QRectF(-60 * s, 8 * s, 124 * s, 11 * s), 4 * s, 4 * s)
    shade(p, base, "#ece6f7", (0, -1), 60, 60)
    p.translate(48 * s, 11 * s)
    p.rotate(-68)
    lid = QPainterPath()
    lid.addRoundedRect(QRectF(0, -5 * s, 96 * s, 10 * s), 4 * s, 4 * s)
    shade(p, lid, "#d9d1ec", (0, -1), 50, 70)
    p.restore()
    glow(p, QPointF(*P(116, -84)), 110 * s, "#ffcf8a", 150)
    shade(p, stroke_path([P(24, -118), P(46, -70), P(78, -58)], 23 * s), top, light, 80, 90, rim=rim, rim_w=5 * s)
    shade(p, ellipse_path(QPointF(*P(80, -56)), 11 * s, 11 * s), SKIN, light, 60, 50)
    # 머리 + 단발
    back = QPainterPath()
    back.moveTo(*P(-32, -210))
    back.cubicTo(*P(-50, -170), *P(-44, -146), *P(-20, -144))
    back.lineTo(*P(-10, -178))
    back.closeSubpath()
    shade(p, back, HAIR, light, 40, 60, rim=rim, rim_w=4 * s)
    face(p, hx + 2 * s, hy - 186 * s, s * 0.95, (0.6, 0.8), rim, bun=False)


def app_tile(p, c, size, bg, fg, code, rot=0.0):
    p.save()
    p.translate(c)
    p.rotate(rot)
    glow(p, QPointF(0, 0), size * 1.3, fg, 110)
    t = QPainterPath()
    t.addRoundedRect(QRectF(-size / 2, -size / 2, size, size), size * 0.22, size * 0.22)
    shade(p, t, bg, (-0.6, -1), 50, 80, rim=fg, rim_w=3)
    p.setPen(QPen(C(fg), max(2, size * 0.04)))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(-size / 2 + 5, -size / 2 + 5, size - 10, size - 10), size * 0.18, size * 0.18)
    f = QFont("DejaVu Sans")
    f.setPixelSize(int(size * 0.42))
    f.setBold(True)
    p.setFont(f)
    p.setPen(C(fg))
    p.drawText(QRectF(-size / 2, -size / 2, size, size), Qt.AlignCenter, code)
    p.restore()


def hub():
    rnd = random.Random(11)
    sky, p = layer()
    g = QLinearGradient(0, 0, W * 0.15, H)
    g.setColorAt(0.0, C("#070417"))
    g.setColorAt(0.35, C("#26124f"))
    g.setColorAt(0.62, C("#6b2477"))
    g.setColorAt(0.82, C("#d4487a"))
    g.setColorAt(1.0, C("#ffa36b"))
    p.fillRect(QRectF(0, 0, W, H), g)
    stars(p, rnd, 320, 0, 880)
    # 은하수 띠
    p.save()
    p.translate(800, 300)
    p.rotate(-24)
    mw = QLinearGradient(0, -120, 0, 120)
    mw.setColorAt(0, C("#b48cff", 0))
    mw.setColorAt(0.5, C("#e9c8ff", 60))
    mw.setColorAt(1, C("#b48cff", 0))
    p.setPen(Qt.NoPen)
    p.setBrush(mw)
    p.drawRect(QRectF(-1100, -120, 2200, 240))
    p.restore()
    planet = QPointF(1330, 250)
    glow(p, planet, 300, "#ff8a5c", 110)
    shade(p, ellipse_path(planet, 120, 120), "#ff9a7a", (-0.7, -0.6), 120, 170, rim="#ffe0c0", rim_w=6,
          hi_col="#ffe7c4", lo_col="#3a0f4a")
    p.setPen(QPen(C("#ffd7b5", 190), 9))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(planet.x() - 230, planet.y() - 52, 460, 104), 195 * 16, 150 * 16)
    shade(p, ellipse_path(QPointF(470, 210), 38, 38), "#9b6bff", (0.8, 0.4), 90, 150, rim="#e1d2ff", rim_w=4)
    p.end()

    far, p = layer()
    ridge(p, 1000, 60, "#7d3a8e", "#b0507e", 1.0, 1.1, 3, rnd, light_col="#ffb88a")
    p.end()
    mid, p = layer()
    ridge(p, 1080, 45, "#4c2172", "#2e1450", 2.5, 0.9, 2, rnd, light_col="#ff9a7a")
    ridge(p, 1150, 30, "#24103f", "#140828", 3.7, 1.4, 2, rnd, light_col="#ff8a6a")
    p.end()

    fg, p = layer()
    oc = QPointF(930, 640)
    p.setPen(QPen(C("#ffffff", 60), 3, Qt.DashLine))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(oc, 420, 170)
    moon = QPointF(930, 760)
    glow(p, moon, 420, "#ffd59a", 120)
    crescent = ellipse_path(moon, 210, 210).subtracted(ellipse_path(QPointF(moon.x() + 60, moon.y() - 110), 210, 210))
    shade(p, crescent, "#ffe6b0", (-0.7, 0.6), 120, 130, rim="#fff8e6", rim_w=8, hi_col="#fffaf0", lo_col="#c0603a")
    # 달 표면 무늬
    p.save()
    p.setClipPath(crescent)
    p.setPen(Qt.NoPen)
    for x, y, r in ((820, 880, 22), (900, 930, 14), (760, 800, 12), (980, 900, 10)):
        p.setBrush(C("#d9905a", 70))
        p.drawEllipse(QPointF(x, y), r, r)
    p.restore()
    sitter(p, 860, 712, 1.05)
    tiles = [("Nx", "#00202c", "#5fd4ff", 0), ("+", "#1d0b2e", "#ff8a5c", 1), ("+", "#0f1d3a", "#8b9cff", 2),
             ("+", "#2a0b1e", "#ff5c8a", 3)]
    for code, bg, fgc, k in tiles:
        a = math.radians(205 + k * 48)
        c = QPointF(oc.x() + 420 * math.cos(a), oc.y() + 170 * math.sin(a))
        app_tile(p, c, 100 if code == "Nx" else 72, bg, fgc, code, rot=-8 + k * 6)
    for x, y, r in ((620, 420, 8), (1210, 520, 7), (1480, 640, 9), (380, 600, 6), (1060, 380, 5)):
        sparkle(p, QPointF(x, y), r, "#ffffff")
    p.end()

    W2H = (W, H)
    neb = fx.noise_clouds(W2H, (200, 120, 255), scale=240, threshold=0.55, alpha=110, seed=21, y_range=(0.0, 0.6))
    neb2 = fx.noise_clouds(W2H, (255, 130, 170), scale=200, threshold=0.6, alpha=90, seed=22, y_range=(0.3, 0.8))
    fog = fx.noise_clouds(W2H, (255, 190, 200), scale=300, threshold=0.45, alpha=120, seed=23, y_range=(0.78, 0.95))
    img = fx.composite([(fx.to_pil(sky), 0.6), (neb, 2), (neb2, 2), (fx.to_pil(far), 2.5), (fog, 3),
                        (fx.to_pil(mid), 1.2)])
    img = fx.screen(img, fx.light_rays(W2H, (moon.x() - 80, moon.y() - 20), (255, 220, 170), n=40, length=700,
                                       spread=0.022, alpha=12, seed=6))
    img = fx.composite([(img, 0), (fx.to_pil(fg), 0)])
    img = fx.bloom(img, threshold=185, radius=22, strength=0.55)
    bok = fx.bokeh(W2H, [(130, 1100, 64, (255, 150, 190), 70), (1500, 1080, 70, (160, 140, 255), 60),
                         (260, 160, 30, (255, 255, 255), 40), (1460, 820, 34, (255, 190, 140), 50)], blur_r=14)
    img = fx.composite([(img, 0), (bok, 0)])
    img = fx.grade(img, vignette=0.5, grain=6, warm=(1.02, 0.99, 1.02))
    return fx.to_qimage(img)
