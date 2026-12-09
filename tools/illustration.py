"""Nexus / Nexus Hub 캐릭터 일러스트 (Adobe 앱 시작 화면처럼 '작품' 느낌의 평면 일러스트).

모두 QPainter 도형으로 직접 그린다 (외부 그림 없음 → 저작권 걱정 없음).
- nexus: 노을 지는 하늘, 쌓인 부품 블록(BOM 층) 위에서 빛나는 톱니바퀴를 들어 올린 엔지니어
- hub  : 보랏빛 밤하늘, 초승달에 앉아 노트북을 펼친 사람과 주위를 도는 앱 타일
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

W, H = 1600, 1200


def C(h, a=255):
    c = QColor(h)
    c.setAlpha(a)
    return c


def glow(p, center, r, col, alpha=140):
    g = QRadialGradient(center, r)
    g.setColorAt(0, C(col, alpha))
    g.setColorAt(1, C(col, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(center, r, r)


def limb(p, pts, width, col):
    """둥근 끝의 굵은 선(팔·다리)."""
    path = QPainterPath(QPointF(*pts[0]))
    if len(pts) == 3:
        path.quadTo(QPointF(*pts[1]), QPointF(*pts[2]))
    else:
        for q in pts[1:]:
            path.lineTo(QPointF(*q))
    pen = QPen(C(col), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


def hills(p, base, amp, col, phase, freq=1.0, alpha=255):
    path = QPainterPath(QPointF(0, H))
    for i in range(0, 81):
        x = W * i / 80
        y = base - amp * (0.6 * math.sin(x / W * math.pi * 2 * freq + phase)
                          + 0.4 * math.sin(x / W * math.pi * 5.3 * freq + phase * 1.7))
        path.lineTo(x, y)
    path.lineTo(W, H)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(C(col, alpha))
    p.drawPath(path)


def stars(p, rnd, n, top, bottom, col="#ffffff"):
    p.setPen(Qt.NoPen)
    for _ in range(n):
        x, y = rnd.uniform(0, W), rnd.uniform(top, bottom)
        r = rnd.choice([1.2, 1.6, 2.2, 3.0])
        p.setBrush(C(col, rnd.randint(90, 230)))
        p.drawEllipse(QPointF(x, y), r, r)
        if r >= 3:
            glow(p, QPointF(x, y), 14, col, 90)


def gear(p, c, r, teeth, col, hole_col, rot=0.0):
    path = QPainterPath()
    n = teeth * 4
    for i in range(n + 1):
        a = rot + math.pi * 2 * i / n
        rr = r if (i % 4) in (0, 1) else r * 0.80
        pt = QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(C(col))
    p.drawPath(path)
    p.setBrush(C(hole_col))
    p.drawEllipse(c, r * 0.32, r * 0.32)


def hexnut(p, c, r, col, hole_col, rot=0.3):
    path = QPainterPath()
    for i in range(7):
        a = rot + math.pi / 3 * i
        pt = QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    p.setPen(Qt.NoPen)
    p.setBrush(C(col))
    p.drawPath(path)
    p.setBrush(C(hole_col))
    p.drawEllipse(c, r * 0.45, r * 0.45)


def iso_block(p, cx, top_y, w, d, h, top, left, right):
    """아이소메트릭 판(블록): 윗면 중심 (cx, top_y), 폭 w, 깊이 d, 두께 h."""
    hw, hd = w / 2, d / 2
    t = [QPointF(cx, top_y - hd), QPointF(cx + hw, top_y), QPointF(cx, top_y + hd), QPointF(cx - hw, top_y)]

    def poly(pts, col):
        path = QPainterPath(pts[0])
        for q in pts[1:]:
            path.lineTo(q)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(C(col))
        p.drawPath(path)
    poly([t[3], t[2], QPointF(t[2].x(), t[2].y() + h), QPointF(t[3].x(), t[3].y() + h)], left)
    poly([t[2], t[1], QPointF(t[1].x(), t[1].y() + h), QPointF(t[2].x(), t[2].y() + h)], right)
    poly(t, top)


def rounded(p, r, rad, col):
    p.setPen(Qt.NoPen)
    p.setBrush(C(col) if isinstance(col, str) else col)
    p.drawRoundedRect(r, rad, rad)


# 사람 -----------------------------------------------------------------------
SKIN, SKIN_SH = "#f4c7a1", "#e0a982"
HAIR = "#241a33"


def head(p, cx, cy, s, facing=1, hair=HAIR, bun=True):
    # 목
    rounded(p, QRectF(cx - 9 * s, cy + 22 * s, 18 * s, 26 * s), 6 * s, SKIN_SH)
    # 머리 뒤 + 묶은 머리
    if bun:
        p.setBrush(C(hair))
        p.drawEllipse(QPointF(cx - 28 * s * facing, cy - 26 * s), 17 * s, 17 * s)
    p.setBrush(C(SKIN))
    p.drawEllipse(QPointF(cx, cy), 31 * s, 35 * s)
    # 앞머리
    path = QPainterPath()
    path.moveTo(cx - 33 * s * facing, cy + 8 * s)
    path.cubicTo(cx - 40 * s * facing, cy - 40 * s, cx + 20 * s * facing, cy - 52 * s, cx + 34 * s * facing, cy - 12 * s)
    path.cubicTo(cx + 10 * s * facing, cy - 22 * s, cx - 6 * s * facing, cy - 14 * s, cx - 14 * s * facing, cy + 6 * s)
    path.cubicTo(cx - 20 * s * facing, cy + 14 * s, cx - 28 * s * facing, cy + 18 * s, cx - 33 * s * facing, cy + 8 * s)
    p.setBrush(C(hair))
    p.drawPath(path)
    # 귀, 눈, 볼
    p.setBrush(C(SKIN_SH))
    p.drawEllipse(QPointF(cx - 18 * s * facing, cy + 4 * s), 6 * s, 8 * s)
    p.setPen(QPen(C("#2b2238"), 3 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(cx + 10 * s * facing - 5 * s, cy - 1 * s, 10 * s, 7 * s), 200 * 16, 140 * 16)
    p.setPen(Qt.NoPen)
    p.setBrush(C("#ff8f7a", 120))
    p.drawEllipse(QPointF(cx + 18 * s * facing, cy + 14 * s), 6 * s, 4 * s)


def engineer(p, fx, fy, s, jacket="#ff7a3d", jacket_sh="#e0582a", pants="#1c2d4f", accent="#5fd4ff"):
    """서서 한 손으로 빛나는 톱니바퀴를 들어 올린 엔지니어 (발 위치 fx, fy)."""
    P = lambda x, y: (fx + x * s, fy + y * s)  # noqa: E731
    # 그림자
    p.setPen(Qt.NoPen)
    p.setBrush(C("#000000", 60))
    p.drawEllipse(QPointF(fx, fy + 4 * s), 70 * s, 12 * s)
    # 다리
    limb(p, [P(-16, -150), P(-20, -80), P(-24, -8)], 30 * s, pants)
    limb(p, [P(16, -150), P(24, -80), P(30, -8)], 30 * s, "#24375e")
    # 신발
    rounded(p, QRectF(*P(-48, -14), 42 * s, 18 * s), 9 * s, "#f5f1ea")
    rounded(p, QRectF(*P(14, -14), 44 * s, 18 * s), 9 * s, "#f5f1ea")
    # 왼팔(뒤) - 태블릿
    limb(p, [P(-40, -270), P(-66, -205), P(-24, -186)], 24 * s, jacket_sh)
    # 몸통 (재킷)
    path = QPainterPath()
    path.moveTo(*P(-50, -285))
    path.cubicTo(*P(-30, -300), *P(30, -300), *P(50, -285))
    path.lineTo(*P(44, -150))
    path.cubicTo(*P(20, -138), *P(-20, -138), *P(-44, -150))
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(C(jacket))
    p.drawPath(path)
    # 재킷 지퍼 선, 주머니
    p.setPen(QPen(C(jacket_sh), 4 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(*P(4, -292)), QPointF(*P(2, -146)))
    p.drawLine(QPointF(*P(-32, -190)), QPointF(*P(-14, -190)))
    # 태블릿 (빛나는 화면)
    p.save()
    p.translate(*P(-30, -196))
    p.rotate(-12)
    rounded(p, QRectF(-46 * s, -32 * s, 92 * s, 62 * s), 8 * s, "#18243d")
    rounded(p, QRectF(-40 * s, -26 * s, 80 * s, 50 * s), 5 * s, accent)
    p.setPen(QPen(C("#0b3a52"), 3 * s))
    for i in range(3):
        p.drawLine(QPointF(-32 * s, (-14 + i * 12) * s), QPointF((10 - i * 8) * s, (-14 + i * 12) * s))
    p.restore()
    # 손 (태블릿 잡은 손)
    p.setPen(Qt.NoPen)
    p.setBrush(C(SKIN))
    p.drawEllipse(QPointF(*P(-20, -186)), 12 * s, 12 * s)
    # 머리
    head(p, fx + 4 * s, fy - 340 * s, s)
    # 오른팔(앞) - 위로
    limb(p, [P(40, -270), P(92, -330), P(104, -415)], 26 * s, jacket)
    p.setPen(Qt.NoPen)
    p.setBrush(C(SKIN))
    p.drawEllipse(QPointF(*P(104, -422)), 14 * s, 14 * s)
    # 빛나는 톱니바퀴
    c = QPointF(*P(112, -500))
    glow(p, c, 150 * s, accent, 170)
    gear(p, c, 64 * s, 9, "#e9fbff", "#5fd4ff", rot=0.2)
    p.setBrush(C(accent))
    p.drawEllipse(c, 12 * s, 12 * s)


def nexus(rnd=None):
    rnd = rnd or random.Random(7)
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    # 하늘: 깊은 청록 → 노을
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0.0, C("#04182a"))
    g.setColorAt(0.45, C("#0b4a66"))
    g.setColorAt(0.75, C("#2f8a9a"))
    g.setColorAt(1.0, C("#f0a06a"))
    p.fillRect(img.rect(), g)
    stars(p, rnd, 90, 0, 520)
    # 큰 해
    sun = QPointF(980, 610)
    glow(p, sun, 520, "#ffb56b", 120)
    sg = QLinearGradient(0, sun.y() - 300, 0, sun.y() + 300)
    sg.setColorAt(0, C("#ffd59a"))
    sg.setColorAt(1, C("#ff7a45"))
    p.setPen(Qt.NoPen)
    p.setBrush(sg)
    p.drawEllipse(sun, 300, 300)
    # 해 위 띠 (레트로 일러스트 느낌)
    for i, y in enumerate((690, 745, 795, 840)):
        p.setBrush(C("#2f8a9a", 140 + i * 25))
        p.drawRect(QRectF(sun.x() - 320, y, 640, 8 + i * 5))
    # 산 / 언덕
    hills(p, 880, 70, "#1c5b73", 0.7, 1.0)
    hills(p, 960, 60, "#123f55", 2.1, 1.3)
    hills(p, 1060, 40, "#0a2a3c", 4.0, 0.8)
    # 떠다니는 구름
    for cx, cy, sc in ((300, 420, 1.0), (1380, 300, 0.8), (620, 250, 0.6)):
        p.setBrush(C("#ffffff", 40))
        for dx, dy, r in ((0, 0, 50), (55, -18, 62), (120, 0, 46), (60, 16, 56)):
            p.drawEllipse(QPointF(cx + dx * sc, cy + dy * sc), r * sc, r * sc * 0.75)
    # 부품 블록 (BOM 층)
    cx = 930
    iso_block(p, cx, 1010, 520, 260, 70, "#5fd4ff", "#2a9fc9", "#1b7097")
    iso_block(p, cx, 900, 380, 190, 60, "#9ff0ff", "#3cb6dc", "#2386ad")
    iso_block(p, cx, 805, 250, 125, 52, "#e9fbff", "#5fd4ff", "#2fa0c8")
    # 블록 위 작은 부품들
    hexnut(p, QPointF(cx - 175, 990), 26, "#ffcf7a", "#1b7097")
    rounded(p, QRectF(cx + 120, 975, 70, 26), 6, "#ff7a3d")
    # 사람
    engineer(p, cx + 6, 810, 1.0)
    # 주위를 떠다니는 부품
    gear(p, QPointF(1250, 560), 44, 8, "#ffcf7a", "#0b4a66", 0.4)
    gear(p, QPointF(1305, 640), 26, 7, "#ff7a3d", "#0b4a66", 0.1)
    hexnut(p, QPointF(640, 520), 30, "#e9fbff", "#0b4a66")
    p.save()
    p.translate(690, 700)
    p.rotate(-18)
    rounded(p, QRectF(-60, -20, 120, 40), 8, "#ffcf7a")
    p.setBrush(C("#0b4a66"))
    for x in (-38, 0, 38):
        p.drawEllipse(QPointF(x, 0), 7, 7)
    p.restore()
    # 볼트
    p.save()
    p.translate(1210, 820)
    p.rotate(28)
    rounded(p, QRectF(-10, -10, 20, 70), 4, "#cfe9f2")
    p.setPen(QPen(C("#8fb6c4"), 3))
    for y in range(0, 60, 9):
        p.drawLine(QPointF(-10, y), QPointF(10, y + 4))
    p.setPen(Qt.NoPen)
    hexnut(p, QPointF(0, -18), 22, "#e9fbff", "#8fb6c4", 0)
    p.restore()
    # 반짝이
    for x, y, r in ((560, 380, 10), (1420, 480, 8), (800, 300, 7), (1120, 380, 9)):
        sparkle(p, QPointF(x, y), r, "#ffffff")
    p.end()
    return img


def sparkle(p, c, r, col):
    path = QPainterPath()
    path.moveTo(c.x(), c.y() - r * 2)
    path.quadTo(c.x(), c.y(), c.x() + r * 2, c.y())
    path.quadTo(c.x(), c.y(), c.x(), c.y() + r * 2)
    path.quadTo(c.x(), c.y(), c.x() - r * 2, c.y())
    path.quadTo(c.x(), c.y(), c.x(), c.y() - r * 2)
    p.setPen(Qt.NoPen)
    p.setBrush(C(col, 220))
    p.drawPath(path)
    glow(p, c, r * 3, col, 80)


def app_tile(p, c, size, bg, fg, code, rot=0.0):
    p.save()
    p.translate(c)
    p.rotate(rot)
    glow(p, QPointF(0, 0), size * 1.1, fg, 90)
    rounded(p, QRectF(-size / 2, -size / 2, size, size), size * 0.22, bg)
    p.setPen(QPen(C(fg), max(2, size * 0.04)))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(-size / 2 + 4, -size / 2 + 4, size - 8, size - 8), size * 0.19, size * 0.19)
    f = QFont("DejaVu Sans")
    f.setPixelSize(int(size * 0.42))
    f.setBold(True)
    p.setFont(f)
    p.setPen(C(fg))
    p.drawText(QRectF(-size / 2, -size / 2, size, size), Qt.AlignCenter, code)
    p.restore()


def sitter(p, hx, hy, s, top="#ff5c8a", top_sh="#d63d6e", pants="#2a1f4d", laptop="#ffb36b"):
    """초승달 위에 앉아 노트북을 펼친 사람 (엉덩이 위치 hx, hy)."""
    P = lambda x, y: (hx + x * s, hy + y * s)  # noqa: E731
    # 다리 (무릎 세워 앉기)
    limb(p, [P(0, 0), P(70, -18), P(96, -24)], 32 * s, pants)
    limb(p, [P(96, -24), P(100, 30), P(104, 78)], 30 * s, pants)
    rounded(p, QRectF(*P(88, 70), 46 * s, 18 * s), 9 * s, "#f5f1ea")
    # 뒤팔
    limb(p, [P(-24, -120), P(10, -70), P(58, -64)], 22 * s, top_sh)
    # 몸통
    path = QPainterPath()
    path.moveTo(*P(-40, -135))
    path.cubicTo(*P(-24, -152), *P(24, -150), *P(34, -132))
    path.lineTo(*P(30, -8))
    path.cubicTo(*P(10, 6), *P(-24, 6), *P(-38, -6))
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(C(top))
    p.drawPath(path)
    # 노트북 (무릎 위)
    p.save()
    p.translate(*P(84, -46))
    p.rotate(-8)
    rounded(p, QRectF(-58 * s, 8 * s, 120 * s, 10 * s), 4 * s, "#e9e3f5")       # 바닥
    p.translate(46 * s, 10 * s)
    p.rotate(-68)
    rounded(p, QRectF(0, -4 * s, 92 * s, 8 * s), 4 * s, "#d9d1ec")             # 화면 뒷면
    p.restore()
    glow(p, QPointF(*P(120, -80)), 90 * s, laptop, 120)
    # 앞팔
    limb(p, [P(24, -118), P(46, -70), P(78, -58)], 22 * s, top)
    p.setPen(Qt.NoPen)
    p.setBrush(C(SKIN))
    p.drawEllipse(QPointF(*P(80, -56)), 11 * s, 11 * s)
    # 머리
    head(p, hx + 2 * s, hy - 186 * s, s * 0.95, facing=1, bun=False)
    # 단발 머리 뒤쪽
    p.setBrush(C(HAIR))
    path = QPainterPath()
    path.moveTo(*P(-30, -205))
    path.cubicTo(*P(-44, -170), *P(-40, -150), *P(-22, -148))
    path.lineTo(*P(-14, -176))
    path.closeSubpath()
    p.drawPath(path)


def hub(rnd=None):
    rnd = rnd or random.Random(11)
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, W * 0.2, H)
    g.setColorAt(0.0, C("#0c0824"))
    g.setColorAt(0.5, C("#3a1c6e"))
    g.setColorAt(0.85, C("#b33a7a"))
    g.setColorAt(1.0, C("#ff8a5c"))
    p.fillRect(img.rect(), g)
    stars(p, rnd, 140, 0, 900)
    # 큰 행성 + 고리
    planet = QPointF(1330, 260)
    glow(p, planet, 260, "#ff8a5c", 90)
    pg = QLinearGradient(planet.x() - 120, planet.y() - 120, planet.x() + 120, planet.y() + 120)
    pg.setColorAt(0, C("#ffc08a"))
    pg.setColorAt(1, C("#ff5c8a"))
    p.setPen(Qt.NoPen)
    p.setBrush(pg)
    p.drawEllipse(planet, 120, 120)
    p.setPen(QPen(C("#ffd7b5", 200), 10))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(planet.x() - 220, planet.y() - 50, 440, 100), 200 * 16, 140 * 16)
    p.setPen(Qt.NoPen)
    p.setBrush(C("#8b5cff"))
    p.drawEllipse(QPointF(470, 220), 38, 38)
    # 구름 바다
    hills(p, 1010, 50, "#6b2f86", 1.0, 1.1, 200)
    hills(p, 1080, 40, "#4a2170", 2.5, 0.9, 230)
    hills(p, 1150, 30, "#2a1347", 3.7, 1.4)
    # 앱 타일이 도는 궤도
    oc = QPointF(930, 640)
    p.setPen(QPen(C("#ffffff", 70), 3, Qt.DashLine))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(oc, 420, 170)
    # 초승달
    moon = QPointF(930, 760)
    glow(p, moon, 360, "#ffd59a", 110)
    path = QPainterPath()
    path.addEllipse(moon, 210, 210)
    cut = QPainterPath()
    cut.addEllipse(QPointF(moon.x() + 60, moon.y() - 110), 210, 210)
    crescent = path.subtracted(cut)
    mg = QLinearGradient(moon.x() - 200, moon.y(), moon.x() + 200, moon.y() + 200)
    mg.setColorAt(0, C("#fff1c9"))
    mg.setColorAt(1, C("#ffb36b"))
    p.setPen(Qt.NoPen)
    p.setBrush(mg)
    p.drawPath(crescent)
    # 사람 (초승달 위쪽 끝에 앉음)
    sitter(p, 860, 712, 1.05)
    # 궤도 위 앱 타일
    tiles = [("Nx", "#00202c", "#5fd4ff", 0), ("+", "#1d0b2e", "#ff8a5c", 1), ("+", "#0f1d3a", "#8b9cff", 2),
             ("+", "#2a0b1e", "#ff5c8a", 3)]
    for i, (code, bg, fg, k) in enumerate(tiles):
        a = math.radians(205 + k * 48)
        c = QPointF(oc.x() + 420 * math.cos(a), oc.y() + 170 * math.sin(a))
        app_tile(p, c, 96 if code == "Nx" else 70, bg, fg, code, rot=-8 + k * 6)
    for x, y, r in ((620, 420, 9), (1210, 520, 8), (1480, 640, 10), (380, 600, 7)):
        sparkle(p, QPointF(x, y), r, "#ffffff")
    p.end()
    return img
