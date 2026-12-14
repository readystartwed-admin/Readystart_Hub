"""움직이는 앱 그림 (코드로 그려서 가볍게: 영상 파일 없이 QPainter 로 매 프레임 그림).

VectorMesh: 벽에 고정된 외팔보(삼각형 메시) 끝을 흰 화살표가 눌렀다 놓는다.
  · 누르면 보가 휘고, 응력 색이 파랑 → 빨강으로 바뀌고, 벽의 반력(초록 화살표)이 커진다.
  · 놓으면 보가 출렁이다 멈추고(감쇠 진동), 아래 보라색 곡선이 그 끝 움직임을 그래프로 그린다.
  · 한 바퀴(LOOP_SEC 초)가 끝나면 처음과 같은 모양이라 끊김 없이 되풀이된다.

paint_vectormesh(p, rect, t) : rect 에 그림 전체를 꽉 채워(잘라서) 그린다. t = 0~1 (한 바퀴 중 위치)
Hub 추천 배너가 실시간으로 쓰고, VectorMesh 저장소의 tools/make_vectormesh_anim.py 가
같은 함수로 설치 프로그램용 프레임(BMP)을 만든다. 그림을 바꾸면 그 도구도 다시 돌릴 것.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

W, H = 1200.0, 1600.0          # 설계 좌표 (세로 3:4, 정지 그림 art_vectormesh_flow.jpg 와 같은 구도)
LOOP_SEC = 4.0
JET = ["#1e40ff", "#0ea5e9", "#22d3ee", "#34d399", "#a3e635", "#facc15", "#fb923c", "#ef4444"]
_JET = [QColor(c) for c in JET]

# 보 모양
X0, Y0, L, BH = W * .14, H * .44, W * .74, H * .11
NX, NY = 22, 5
DEFL = BH * 1.35               # 힘을 다 줬을 때(정적) 끝 처짐


def jet(v: float) -> QColor:
    v = min(max(v, 0.0), 1.0) * (len(_JET) - 1)
    i = int(v)
    j = min(i + 1, len(_JET) - 1)
    a, b, f = _JET[i], _JET[j], v - int(v)
    return QColor(int(a.red() + (b.red() - a.red()) * f), int(a.green() + (b.green() - a.green()) * f),
                  int(a.blue() + (b.blue() - a.blue()) * f))


def _ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def load(t: float) -> float:
    """누르는 힘 0~1: 서서히 누름(0~0.28) → 유지 → 놓음(0.55~0.6) → 쉼"""
    t %= 1.0
    if t < 0.28:
        return _ease(t / 0.28)
    if t < 0.55:
        return 1.0
    if t < 0.6:
        return 1.0 - _ease((t - 0.55) / 0.05)
    return 0.0


def _simulate(n=720, loops=6):
    """끝 처짐 d(t): 질량-스프링-감쇠 (d'' + 2ζω d' + ω² d = ω² F) 를 몇 바퀴 돌려 되풀이 상태 한 바퀴를 표로"""
    w = 2 * math.pi * 6.5      # 한 바퀴에 약 6.5 번 출렁이는 고유진동수
    z = 0.09
    d = v = 0.0
    sub = 8
    dt = 1.0 / (n * sub)
    out = [0.0] * n
    for k in range(loops):
        for i in range(n):
            for s in range(sub):
                f = load((i + s / sub) / n)
                a = w * w * (f - d) - 2 * z * w * v
                v += a * dt
                d += v * dt
            if k == loops - 1:
                out[i] = d
    return out


_D = _simulate()
_rnd = random.Random(7)
_NOISE = [_rnd.uniform(-.02, .02) for _ in range(NX * NY * 2)]


def deflection(t: float) -> float:
    """끝 처짐 (1 = 정적 처짐, 놓은 뒤에는 + / - 로 출렁임)"""
    x = (t % 1.0) * len(_D)
    i = int(x)
    f = x - i
    return _D[i % len(_D)] * (1 - f) + _D[(i + 1) % len(_D)] * f


def _arrow(p, x0, y0, x1, y1, col, width, head, alpha=255):
    c = QColor(col)
    c.setAlpha(int(alpha))
    p.setPen(QPen(c, width, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
    dx, dy = x1 - x0, y1 - y0
    n = math.hypot(dx, dy) or 1
    hx, hy = dx / n, dy / n
    nx, ny = -hy, hx
    path = QPainterPath(QPointF(x1 + hx * head * .9, y1 + hy * head * .9))
    path.lineTo(x1 - nx * head * .5, y1 - ny * head * .5)
    path.lineTo(x1 + nx * head * .5, y1 + ny * head * .5)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(c)
    p.drawPath(path)


def _background(p: QPainter):
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0, QColor("#030a18"))
    g.setColorAt(1, QColor("#0a1f3d"))
    p.fillRect(QRectF(0, 0, W, H), g)
    for col, fx, fy, r, a in [("#1d4ed8", .25, .3, .7, 110), ("#7c3aed", .9, .75, .6, 80), ("#ef4444", .75, .55, .3, 50)]:
        rg = QRadialGradient(W * fx, H * fy, W * r)
        c = QColor(col)
        c.setAlpha(a)
        rg.setColorAt(0, c)
        c.setAlpha(0)
        rg.setColorAt(1, c)
        p.fillRect(QRectF(0, 0, W, H), rg)
    p.setPen(QPen(QColor(90, 140, 220, 28), 1.2))
    step = 80
    for x in range(0, int(W) + step, step):
        p.drawLine(QPointF(x, 0), QPointF(x, H))
    for y in range(0, int(H) + step, step):
        p.drawLine(QPointF(0, y), QPointF(W, y))
        p.drawLine(QPointF(0, y), QPointF(W, y + W))
    # 벽 (움직이지 않음)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#475569"))
    p.drawRect(QRectF(X0 - 46, Y0 - BH * 1.3, 46, BH * 2.6))
    p.setPen(QPen(QColor("#94a3b8"), 3))
    for k in range(9):
        yy = Y0 - BH * 1.3 + k * BH * 2.6 / 8
        p.drawLine(QPointF(X0 - 46, yy), QPointF(X0 - 80, yy + 34))


def _scene(p: QPainter, t: float):
    """보 · 화살표 · 진동 곡선 (설계 좌표)"""
    d = deflection(t)
    f = load(t)
    amp = DEFL * d

    def pos(i, j):
        u = i / NX
        defl = amp * u * u * (3 - u) / 2                         # 외팔보 처짐 모양 x²(3L - x)
        slope = math.atan(amp * 3 * u * (2 - u) / 2 / L)
        yy = (j / NY - .5) * BH
        return QPointF(X0 + u * L - yy * math.sin(slope), Y0 + defl + yy * math.cos(slope))

    P = [[pos(i, j) for j in range(NY + 1)] for i in range(NX + 1)]
    s_amp = min(abs(d), 1.35)

    def stress(i, j):
        return s_amp * (1 - i / NX) * abs(j / NY - .5) * 2

    pen = QPen(QColor(5, 12, 28, 200), 2)
    k = 0
    for i in range(NX):
        for j in range(NY):
            a, b, c, e = P[i][j], P[i + 1][j], P[i + 1][j + 1], P[i][j + 1]
            for tri, sv in (((a, b, c), (stress(i, j) + stress(i + 1, j) + stress(i + 1, j + 1)) / 3),
                            ((a, c, e), (stress(i, j) + stress(i + 1, j + 1) + stress(i, j + 1)) / 3)):
                path = QPainterPath(tri[0])
                path.lineTo(tri[1])
                path.lineTo(tri[2])
                path.closeSubpath()
                p.setPen(pen)
                p.setBrush(jet(sv * 1.05 + _NOISE[k]))
                p.drawPath(path)
                k += 1
    # 하중 (흰색): 위에서 내려와 끝을 누르고, 놓으면 위로 사라짐
    tip = P[NX][NY // 2]
    top = P[NX][0]
    if f > 0.01:
        gap = BH * .6 + (1 - f) * H * .08
        _arrow(p, top.x(), top.y() - gap - H * .14 * (.6 + .4 * f), top.x(), top.y() - gap,
               "#ffffff", 12, 54, 255 * min(1.0, f * 1.6))
    # 반력 (초록): 벽이 버티는 힘, 보가 휜 만큼 커짐
    r = max(-1.3, min(1.3, d))
    if abs(r) > 0.08:
        al = 255 * min(1.0, abs(r) * 2)
        up = BH * .85 * r
        _arrow(p, X0 - 140, Y0 + BH * .45 + up / 2, X0 - 140, Y0 + BH * .45 - up / 2, "#22c55e", 10, 44 * min(1, abs(r) + .3), al)
        mw = W * .16 * r
        _arrow(p, X0 + 40, Y0 - BH * 1.45, X0 + 40 + mw, Y0 - BH * 1.45, "#22c55e", 7, 34 * min(1, abs(r) + .3), al)
        _arrow(p, X0 + 40 + mw, Y0 + BH * 1.45, X0 + 40, Y0 + BH * 1.45, "#22c55e", 7, 34 * min(1, abs(r) + .3), al)
    # 아래: 보 끝의 움직임 그래프 (오른쪽 끝이 지금, 왼쪽으로 흘러감)
    yb, ga = H * .8, H * .075
    x0g, x1g = W * .08, W * .92
    n = 240
    path = QPainterPath()
    for m in range(n + 1):
        u = m / n
        y = yb + ga * (deflection(t - (1 - u)) - .5)
        x = x0g + (x1g - x0g) * u
        if m == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    glow = QColor("#a855f7")
    glow.setAlpha(60)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(glow, 16, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)
    p.setPen(QPen(QColor("#a855f7"), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f5d0fe"))
    p.drawEllipse(QPointF(x1g, yb + ga * (d - .5)), 11, 11)


_bg_cache: dict = {}


def _bg_pixmap(sw: int, sh: int, dpr: float) -> QPixmap:
    key = (sw, sh, round(dpr, 2))
    pm = _bg_cache.get(key)
    if pm is None:
        if len(_bg_cache) > 6:
            _bg_cache.clear()
        pm = QPixmap(max(1, int(sw * dpr)), max(1, int(sh * dpr)))
        pm.setDevicePixelRatio(dpr)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing)
        q.scale(sw / W, sh / H)
        _background(q)
        q.end()
        _bg_cache[key] = pm
    return pm


def paint_vectormesh(p: QPainter, rect: QRectF, t: float, fx: float = .5, fy: float = .5, dpr: float = 1.0):
    """rect 를 꽉 채우도록(가로 · 세로 중 큰 쪽 기준) 그림을 키우고, 넘치는 부분은 fx · fy 위치 기준으로 잘라 그린다."""
    s = max(rect.width() / W, rect.height() / H)
    sw, sh = W * s, H * s
    ox = rect.left() - (sw - rect.width()) * fx
    oy = rect.top() - (sh - rect.height()) * fy
    p.save()
    p.setClipRect(rect, Qt.IntersectClip)
    p.setRenderHint(QPainter.Antialiasing)
    p.drawPixmap(QPointF(ox, oy), _bg_pixmap(int(round(sw)), int(round(sh)), dpr))
    p.translate(ox, oy)
    p.scale(s, s)
    _scene(p, t)
    p.restore()


MOTIONS = {"art_vectormesh_flow.jpg": paint_vectormesh}   # 정지 그림 이름 → 움직이는 그림
