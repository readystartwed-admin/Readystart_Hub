"""Spectrum 느낌의 선 아이콘 (QPainter 로 직접 그림, 18px 기준 1.5px 선)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _pen(col, w=1.6):
    p = QPen(QColor(col), w)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


def draw(p: QPainter, name: str, r: QRectF, col: str):
    """r 안(정사각형)에 아이콘을 그린다. 좌표는 24 단위 격자로 계산."""
    s = r.width() / 24.0
    p.save()
    p.translate(r.topLeft())
    p.scale(s, s)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(_pen(col, 1.7))
    p.setBrush(Qt.NoBrush)
    f = _ICONS.get(name)
    if f:
        f(p, col)
    p.restore()


def pixmap(name: str, col: str, size=20, dpr=2.0) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw(p, name, QRectF(0, 0, size, size), col)
    p.end()
    return pm


def icon(name: str, col: str, size=20, checked_col: str | None = None) -> QIcon:
    ic = QIcon(pixmap(name, col, size))
    if checked_col:
        ic.addPixmap(pixmap(name, checked_col, size), QIcon.Normal, QIcon.On)
    return ic


def badge_icon(col, name="bell", size=20):
    """아이콘 오른쪽 위에 파란 점(새 소식)을 붙인다."""
    from PySide6.QtGui import QColor, QPainter
    pm = pixmap(name, col, size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#3b63fb"))
    d = size * 0.36
    p.drawEllipse(QRectF(size - d - 0.5, 0.5, d, d))
    p.end()
    return QIcon(pm)


# 아이콘 정의 ----------------------------------------------------------------
def _home(p, c):
    """둥근 모서리 집 (지붕 꼭짓점 · 바닥 모서리 둥글게) + 가운데 작은 문."""
    path = QPainterPath()
    path.moveTo(12, 19.5)
    path.lineTo(7, 19.5)
    path.quadTo(4.8, 19.5, 4.8, 17.3)
    path.lineTo(4.8, 11.2)
    path.quadTo(4.8, 10.2, 5.6, 9.5)
    path.lineTo(10.6, 5.1)
    path.quadTo(12, 3.9, 13.4, 5.1)
    path.lineTo(18.4, 9.5)
    path.quadTo(19.2, 10.2, 19.2, 11.2)
    path.lineTo(19.2, 17.3)
    path.quadTo(19.2, 19.5, 17, 19.5)
    path.closeSubpath()
    p.drawPath(path)
    door = QPainterPath()                     # 문: 위가 둥근 작은 출입구 (바닥선에 붙음)
    door.moveTo(10, 19.5)
    door.lineTo(10, 16.4)
    door.quadTo(10, 14.6, 12, 14.6)
    door.quadTo(14, 14.6, 14, 16.4)
    door.lineTo(14, 19.5)
    p.drawPath(door)


def _apps(p, c):
    """2 x 2: 왼쪽 위 세모, 오른쪽 위 X, 왼쪽 아래 동그라미, 오른쪽 아래 네모."""
    tri = QPainterPath()
    tri.moveTo(7.6, 4.6); tri.lineTo(10.7, 10.2); tri.lineTo(4.5, 10.2); tri.closeSubpath()
    p.drawPath(tri)
    p.drawLine(QPointF(14, 5), QPointF(18.8, 9.8))
    p.drawLine(QPointF(18.8, 5), QPointF(14, 9.8))
    p.drawEllipse(QPointF(7.6, 16.4), 2.9, 2.9)
    p.drawRoundedRect(QRectF(13.4, 13.4, 6.0, 6.0), 0.9, 0.9)


def _update(p, c):
    p.drawArc(QRectF(4.5, 4.5, 15, 15), 30 * 16, 200 * 16)
    p.drawArc(QRectF(4.5, 4.5, 15, 15), 210 * 16, 200 * 16)
    p.drawLine(QPointF(18.5, 4.8), QPointF(18.6, 8.6)); p.drawLine(QPointF(18.6, 8.6), QPointF(14.8, 8.4))
    p.drawLine(QPointF(5.5, 19.2), QPointF(5.4, 15.4)); p.drawLine(QPointF(5.4, 15.4), QPointF(9.2, 15.6))


def _gear(p, c):
    p.drawEllipse(QPointF(12, 12), 3, 3)
    path = QPainterPath()
    for i in range(16):
        a = math.pi * 2 * i / 16
        rr = 8.2 if i % 2 == 0 else 6.4
        pt = QPointF(12 + rr * math.cos(a), 12 + rr * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    p.drawPath(path)


def _bom(p, c):           # 겹친 층(부품 구성)
    for dy in (0, 4.5):
        path = QPainterPath()
        path.moveTo(12, 6 + dy); path.lineTo(20, 10 + dy); path.lineTo(12, 14 + dy); path.lineTo(4, 10 + dy)
        path.closeSubpath()
        if dy == 0:
            p.drawPath(path)
        else:
            q = QPainterPath(); q.moveTo(4, 10 + dy); q.lineTo(12, 14 + dy); q.lineTo(20, 10 + dy)
            p.drawPath(q)
    q = QPainterPath(); q.moveTo(4, 19); q.lineTo(12, 23 - 0.5); q.lineTo(20, 19)


def _chart(p, c):
    p.drawLine(QPointF(4, 20), QPointF(20, 20))
    path = QPainterPath(); path.moveTo(5, 16); path.lineTo(10, 11); path.lineTo(13.5, 14); path.lineTo(19, 6.5)
    p.drawPath(path)
    p.drawLine(QPointF(19, 6.5), QPointF(15.5, 6.5)); p.drawLine(QPointF(19, 6.5), QPointF(19, 10))


def _flask(p, c):
    path = QPainterPath()
    path.moveTo(9.5, 4); path.lineTo(9.5, 10); path.lineTo(5, 18.5)
    path.quadTo(4.5, 20, 6.5, 20); path.lineTo(17.5, 20); path.quadTo(19.5, 20, 19, 18.5)
    path.lineTo(14.5, 10); path.lineTo(14.5, 4)
    p.drawPath(path)
    p.drawLine(QPointF(8, 4), QPointF(16, 4))
    p.drawLine(QPointF(7.2, 15), QPointF(16.8, 15))


def _book(p, c):
    p.drawRoundedRect(QRectF(5.5, 4, 13, 16), 1.5, 1.5)
    p.drawLine(QPointF(8.5, 4), QPointF(8.5, 20))
    p.drawLine(QPointF(11.5, 9), QPointF(15.5, 9))
    p.drawLine(QPointF(11.5, 12), QPointF(15.5, 12))


def _building(p, c):
    p.drawRect(QRectF(5, 6, 9, 14))
    p.drawRect(QRectF(14, 10, 5, 10))
    for y in (9.5, 13, 16.5):
        p.drawLine(QPointF(7.5, y), QPointF(8.5, y)); p.drawLine(QPointF(10.5, y), QPointF(11.5, y))


def _doc(p, c):
    path = QPainterPath()
    path.moveTo(6, 4); path.lineTo(14, 4); path.lineTo(18.5, 8.5); path.lineTo(18.5, 20); path.lineTo(6, 20)
    path.closeSubpath()
    p.drawPath(path)
    q = QPainterPath(); q.moveTo(14, 4); q.lineTo(14, 8.5); q.lineTo(18.5, 8.5); p.drawPath(q)
    p.drawLine(QPointF(9, 12.5), QPointF(15.5, 12.5)); p.drawLine(QPointF(9, 16), QPointF(15.5, 16))


def _calc(p, c):
    p.drawRoundedRect(QRectF(5.5, 3.5, 13, 17), 2, 2)
    p.drawRect(QRectF(8, 6, 8, 3.5))
    p.setPen(Qt.NoPen); p.setBrush(QColor(c))
    for x in (9, 12, 15):
        for y in (12.5, 15.5, 18.2):
            p.drawEllipse(QPointF(x, y), 0.95, 0.95)


def _calendar(p, c):
    p.drawRoundedRect(QRectF(4, 5.5, 16, 14.5), 2, 2)
    p.drawLine(QPointF(4, 10), QPointF(20, 10))
    p.drawLine(QPointF(8.5, 3.5), QPointF(8.5, 7)); p.drawLine(QPointF(15.5, 3.5), QPointF(15.5, 7))
    p.setPen(Qt.NoPen); p.setBrush(QColor(c))
    for x in (8.5, 12, 15.5):
        p.drawEllipse(QPointF(x, 14), 0.95, 0.95)
    p.drawEllipse(QPointF(8.5, 17), 0.95, 0.95)


def _bell(p, c):
    path = QPainterPath()
    path.moveTo(6, 17); path.lineTo(6, 11); path.cubicTo(6, 4.5, 18, 4.5, 18, 11); path.lineTo(18, 17)
    path.moveTo(4.5, 17); path.lineTo(19.5, 17)
    p.drawPath(path)
    p.drawArc(QRectF(10, 17.5, 4, 3.5), 180 * 16, 180 * 16)


def _sparkle(p, c):       # 새로운 기능
    path = QPainterPath()
    path.moveTo(11, 3.5); path.quadTo(11.8, 10.2, 18.5, 11); path.quadTo(11.8, 11.8, 11, 18.5)
    path.quadTo(10.2, 11.8, 3.5, 11); path.quadTo(10.2, 10.2, 11, 3.5)
    p.drawPath(path)
    p.drawLine(QPointF(18, 16), QPointF(18, 20.5)); p.drawLine(QPointF(15.8, 18.2), QPointF(20.2, 18.2))


def _people(p, c):
    p.drawEllipse(QPointF(9.5, 8.5), 3.2, 3.2)
    p.drawArc(QRectF(3.5, 13.5, 12, 10), 0, 180 * 16)
    p.drawArc(QRectF(13.6, 5, 5.4, 6.4), -90 * 16, 270 * 16)
    p.drawArc(QRectF(14.5, 14, 6.5, 9), 0, 90 * 16)


def _search(p, c):
    p.drawEllipse(QPointF(10.5, 10.5), 6, 6)
    p.drawLine(QPointF(15, 15), QPointF(20, 20))


def _help(p, c):
    p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
    path = QPainterPath(); path.moveTo(9.5, 9.8); path.cubicTo(9.5, 6.5, 14.8, 6.5, 14.6, 9.8)
    path.cubicTo(14.5, 11.6, 12, 11.8, 12, 13.8)
    p.drawPath(path)
    p.setPen(Qt.NoPen); p.setBrush(QColor(c)); p.drawEllipse(QPointF(12, 16.8), 1.1, 1.1)


def _menu(p, c):
    for y in (7, 12, 17):
        p.drawLine(QPointF(4.5, y), QPointF(19.5, y))


def _more(p, c):
    p.setPen(Qt.NoPen); p.setBrush(QColor(c))
    for x in (6, 12, 18):
        p.drawEllipse(QPointF(x, 12), 1.7, 1.7)


def _desktop(p, c):
    p.drawRoundedRect(QRectF(3.5, 5, 17, 11.5), 1.5, 1.5)
    p.drawLine(QPointF(12, 16.5), QPointF(12, 19.5)); p.drawLine(QPointF(8, 19.5), QPointF(16, 19.5))


def _logout(p, c):
    path = QPainterPath(); path.moveTo(13, 5); path.lineTo(6, 5); path.lineTo(6, 19); path.lineTo(13, 19)
    p.drawPath(path)
    p.drawLine(QPointF(10, 12), QPointF(20, 12))
    p.drawLine(QPointF(20, 12), QPointF(16.5, 8.5)); p.drawLine(QPointF(20, 12), QPointF(16.5, 15.5))


def _sun(p, c):
    p.drawEllipse(QPointF(12, 12), 4, 4)
    for i in range(8):
        a = math.pi * i / 4
        p.drawLine(QPointF(12 + 6.5 * math.cos(a), 12 + 6.5 * math.sin(a)),
                   QPointF(12 + 8.5 * math.cos(a), 12 + 8.5 * math.sin(a)))


def _moon(p, c):
    path = QPainterPath()
    path.moveTo(15.5, 4.5); path.cubicTo(8, 4.5, 5.5, 14, 11, 18); path.cubicTo(14.5, 20.5, 18.5, 19.5, 20, 16)
    path.cubicTo(14, 17, 11, 10, 15.5, 4.5)
    p.drawPath(path)


def _download(p, c):
    p.drawLine(QPointF(12, 4), QPointF(12, 15))
    p.drawLine(QPointF(12, 15), QPointF(7.5, 10.5)); p.drawLine(QPointF(12, 15), QPointF(16.5, 10.5))
    p.drawLine(QPointF(5, 19.5), QPointF(19, 19.5))


def _check(p, c):
    path = QPainterPath(); path.moveTo(5, 12.5); path.lineTo(10, 17.5); path.lineTo(19.5, 7)
    p.drawPath(path)


def _close(p, c):
    p.drawLine(QPointF(6, 6), QPointF(18, 18)); p.drawLine(QPointF(18, 6), QPointF(6, 18))


def _cloud(p, c):
    path = QPainterPath()
    path.moveTo(7, 18.5); path.cubicTo(2.5, 18.5, 2.5, 12, 7, 12); path.cubicTo(7.5, 5.5, 16, 5, 17, 10.5)
    path.cubicTo(21.5, 10.5, 22, 18.5, 17, 18.5); path.closeSubpath()
    p.drawPath(path)


def _user(p, c):
    p.drawEllipse(QPointF(12, 9), 3.8, 3.8)
    p.drawArc(QRectF(5, 14.5, 14, 12), 0, 180 * 16)


def _folder(p, c):
    path = QPainterPath()
    path.moveTo(3.5, 7); path.lineTo(3.5, 18.5); path.lineTo(20.5, 18.5); path.lineTo(20.5, 8.5)
    path.lineTo(11.5, 8.5); path.lineTo(9.5, 6); path.lineTo(4.5, 6); path.closeSubpath()
    p.drawPath(path)


def _external(p, c):
    path = QPainterPath(); path.moveTo(11, 5.5); path.lineTo(5.5, 5.5); path.lineTo(5.5, 18.5)
    path.lineTo(18.5, 18.5); path.lineTo(18.5, 13)
    p.drawPath(path)
    p.drawLine(QPointF(12, 12), QPointF(19, 5)); p.drawLine(QPointF(14, 5), QPointF(19, 5))
    p.drawLine(QPointF(19, 5), QPointF(19, 10))


def _chevron_r(p, c):
    path = QPainterPath(); path.moveTo(9, 5.5); path.lineTo(15.5, 12); path.lineTo(9, 18.5)
    p.drawPath(path)


_ICONS = {
    "home": _home, "apps": _apps, "update": _update, "gear": _gear, "bom": _bom, "chart": _chart,
    "flask": _flask, "book": _book, "building": _building, "doc": _doc, "calc": _calc, "calendar": _calendar,
    "bell": _bell, "sparkle": _sparkle, "people": _people, "search": _search, "help": _help, "menu": _menu,
    "more": _more, "desktop": _desktop, "logout": _logout, "sun": _sun, "moon": _moon, "download": _download,
    "check": _check, "close": _close, "cloud": _cloud, "user": _user, "folder": _folder, "external": _external, "chevron_r": _chevron_r,
}


# BOM 화면용 (Spectrum 워크플로 아이콘 느낌: 단색 선, 둥근 끝) -------------------------
def _plus(p, c):
    p.drawLine(QPointF(12, 5), QPointF(12, 19)); p.drawLine(QPointF(5, 12), QPointF(19, 12))


def _doc_add(p, c):
    path = QPainterPath()
    path.moveTo(13, 20); path.lineTo(5.5, 20); path.lineTo(5.5, 4); path.lineTo(13, 4); path.lineTo(17.5, 8.5)
    path.lineTo(17.5, 12)
    p.drawPath(path)
    q = QPainterPath(); q.moveTo(13, 4); q.lineTo(13, 8.5); q.lineTo(17.5, 8.5); p.drawPath(q)
    p.drawLine(QPointF(18, 14.5), QPointF(18, 21)); p.drawLine(QPointF(14.75, 17.75), QPointF(21.25, 17.75))


def _import(p, c):          # 상자 안으로 들어오는 화살표
    path = QPainterPath(); path.moveTo(4, 13); path.lineTo(4, 19.5); path.lineTo(20, 19.5); path.lineTo(20, 13)
    p.drawPath(path)
    p.drawLine(QPointF(12, 3.5), QPointF(12, 14))
    p.drawLine(QPointF(12, 14), QPointF(8, 10)); p.drawLine(QPointF(12, 14), QPointF(16, 10))


def _export(p, c):          # 상자 밖으로 나가는 화살표
    path = QPainterPath(); path.moveTo(4, 13); path.lineTo(4, 19.5); path.lineTo(20, 19.5); path.lineTo(20, 13)
    p.drawPath(path)
    p.drawLine(QPointF(12, 15), QPointF(12, 4))
    p.drawLine(QPointF(12, 4), QPointF(8, 8)); p.drawLine(QPointF(12, 4), QPointF(16, 8))


def _duplicate(p, c):
    p.drawRoundedRect(QRectF(8.5, 8.5, 11.5, 11.5), 2, 2)
    path = QPainterPath(); path.moveTo(15.5, 8.5); path.lineTo(15.5, 6); path.quadTo(15.5, 4, 13.5, 4)
    path.lineTo(6, 4); path.quadTo(4, 4, 4, 6); path.lineTo(4, 13.5); path.quadTo(4, 15.5, 6, 15.5); path.lineTo(8.5, 15.5)
    p.drawPath(path)
    p.drawLine(QPointF(14.25, 11.5), QPointF(14.25, 17)); p.drawLine(QPointF(11.5, 14.25), QPointF(17, 14.25))


def _trash(p, c):
    p.drawLine(QPointF(4.5, 6.5), QPointF(19.5, 6.5))
    path = QPainterPath(); path.moveTo(9, 6.5); path.lineTo(9.5, 4); path.lineTo(14.5, 4); path.lineTo(15, 6.5)
    p.drawPath(path)
    q = QPainterPath(); q.moveTo(6.5, 6.5); q.lineTo(7.5, 20); q.lineTo(16.5, 20); q.lineTo(17.5, 6.5)
    p.drawPath(q)
    p.drawLine(QPointF(10, 10), QPointF(10.3, 16.5)); p.drawLine(QPointF(14, 10), QPointF(13.7, 16.5))


def _restore(p, c):         # 휴지통 + 되돌림 화살표
    _trash(p, c)
    p.setPen(_pen(c, 1.5))


def _lock(p, c):
    p.drawRoundedRect(QRectF(5.5, 10.5, 13, 10), 2, 2)
    p.drawArc(QRectF(8, 4, 8, 10), 0, 180 * 16)
    p.drawLine(QPointF(8, 9), QPointF(8, 10.5)); p.drawLine(QPointF(16, 9), QPointF(16, 10.5))
    p.setPen(Qt.NoPen); p.setBrush(QColor(c)); p.drawEllipse(QPointF(12, 15.5), 1.4, 1.4)


def _unlock(p, c):
    p.drawRoundedRect(QRectF(5.5, 10.5, 13, 10), 2, 2)
    p.drawArc(QRectF(12, 3, 8, 10), 0, 180 * 16)
    p.drawLine(QPointF(20, 8), QPointF(20, 9.5))
    p.setPen(Qt.NoPen); p.setBrush(QColor(c)); p.drawEllipse(QPointF(12, 15.5), 1.4, 1.4)


def _undo(p, c):
    path = QPainterPath(); path.moveTo(8, 8.5); path.lineTo(14, 8.5); path.cubicTo(21, 8.5, 21, 19, 14, 19)
    path.lineTo(7, 19)
    p.drawPath(path)
    p.drawLine(QPointF(8, 8.5), QPointF(11.5, 5)); p.drawLine(QPointF(8, 8.5), QPointF(11.5, 12))


def _redo(p, c):
    p.save(); p.translate(24, 0); p.scale(-1, 1); _undo(p, c); p.restore()


def _row_add(p, c):         # 표 행 + 더하기
    p.drawRoundedRect(QRectF(3.5, 5, 17, 5.5), 1.5, 1.5)
    p.drawLine(QPointF(12, 13.5), QPointF(12, 20.5)); p.drawLine(QPointF(8.5, 17), QPointF(15.5, 17))


def _child_add(p, c):       # 아래로 꺾인 연결선 + 더하기 (하위)
    p.drawRoundedRect(QRectF(3.5, 3.5, 9, 5.5), 1.5, 1.5)
    path = QPainterPath(); path.moveTo(7, 9); path.lineTo(7, 16.5); path.lineTo(11, 16.5)
    p.drawPath(path)
    p.drawLine(QPointF(17, 13), QPointF(17, 20)); p.drawLine(QPointF(13.5, 16.5), QPointF(20.5, 16.5))


def _remove_row(p, c):
    p.drawRoundedRect(QRectF(3.5, 5, 17, 5.5), 1.5, 1.5)
    p.drawLine(QPointF(8.5, 17), QPointF(15.5, 17))


def _up(p, c):
    p.drawLine(QPointF(12, 19.5), QPointF(12, 5)); p.drawLine(QPointF(12, 5), QPointF(6.5, 10.5))
    p.drawLine(QPointF(12, 5), QPointF(17.5, 10.5))


def _down(p, c):
    p.save(); p.translate(0, 24); p.scale(1, -1); _up(p, c); p.restore()


def _image(p, c):
    p.drawRoundedRect(QRectF(3.5, 5, 17, 14), 2, 2)
    p.drawEllipse(QPointF(8.5, 9.5), 1.6, 1.6)
    path = QPainterPath(); path.moveTo(4, 17); path.lineTo(9.5, 12.5); path.lineTo(13, 15.5); path.lineTo(15.5, 13)
    path.lineTo(20, 16.5)
    p.drawPath(path)


def _drawing(p, c):         # 도면: 삼각자 + 선
    p.drawRoundedRect(QRectF(3.5, 3.5, 17, 17), 2, 2)
    path = QPainterPath(); path.moveTo(7, 17); path.lineTo(7, 7); path.lineTo(17, 17); path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(9.5, 14.5), QPointF(9.5, 12.5))


def _expand(p, c):
    p.drawLine(QPointF(7, 9.5), QPointF(12, 14.5)); p.drawLine(QPointF(12, 14.5), QPointF(17, 9.5))
    p.drawLine(QPointF(5, 19.5), QPointF(19, 19.5)); p.drawLine(QPointF(5, 4.5), QPointF(19, 4.5))


def _collapse(p, c):
    p.drawLine(QPointF(7, 14.5), QPointF(12, 9.5)); p.drawLine(QPointF(12, 9.5), QPointF(17, 14.5))
    p.drawLine(QPointF(5, 19.5), QPointF(19, 19.5)); p.drawLine(QPointF(5, 4.5), QPointF(19, 4.5))


def _brush(p, c):           # FINISH(표면처리) = 붓
    path = QPainterPath(); path.moveTo(19.5, 4.5); path.lineTo(11, 13)
    p.drawPath(path)
    q = QPainterPath(); q.moveTo(10.5, 12); q.cubicTo(7, 12, 6.5, 15, 6.5, 16.5); q.cubicTo(6.5, 18.5, 5.5, 19.5, 4, 19.5)
    q.cubicTo(8, 20.5, 12.5, 19, 12, 14); q.closeSubpath()
    p.drawPath(q)


def _columns(p, c):
    p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2, 2)
    p.drawLine(QPointF(9.2, 4.5), QPointF(9.2, 19.5)); p.drawLine(QPointF(14.8, 4.5), QPointF(14.8, 19.5))


def _bucket(p, c):          # FINISH(표면처리) = 페인트 통(채우기): 오른쪽으로 기운 통 + 흘러내리는 방울
    from PySide6.QtGui import QTransform
    t = QTransform().translate(10, 12).rotate(62)
    body = QPainterPath()       # 통 몸체 (바닥이 좁은 사다리꼴, 입구가 오른쪽을 향함)
    body.moveTo(-6, -3.4); body.lineTo(-4.6, 6.2); body.lineTo(4.6, 6.2); body.lineTo(6, -3.4)
    body.closeSubpath()
    body = t.map(body)
    paint = QPainterPath(); paint.addRect(QRectF(0, 12.6, 24, 12))   # 아래쪽에 고인 물감
    p.fillPath(paint.intersected(body), QColor(c))
    p.drawPath(body)
    handle = QPainterPath(); handle.arcMoveTo(QRectF(-4.8, -8.8, 9.6, 10), 0); handle.arcTo(QRectF(-4.8, -8.8, 9.6, 10), 0, 180)
    p.drawPath(t.map(handle))
    drop = QPainterPath()       # 물감 방울
    drop.moveTo(19.6, 12.2)
    drop.cubicTo(18.2, 14.8, 17.6, 16, 17.6, 17.2)
    drop.cubicTo(17.6, 18.4, 18.5, 19.3, 19.6, 19.3)
    drop.cubicTo(20.7, 19.3, 21.6, 18.4, 21.6, 17.2)
    drop.cubicTo(21.6, 16, 21, 14.8, 19.6, 12.2)
    p.setBrush(QColor(c))
    p.drawPath(drop)
    p.setBrush(Qt.NoBrush)


def _col_eye(p, c):         # 열 표시 설정 = 표 머리글 + 눈
    p.drawRoundedRect(QRectF(2.5, 3.5, 15, 13), 1.6, 1.6)
    p.drawLine(QPointF(2.5, 7.5), QPointF(17.5, 7.5))
    p.drawLine(QPointF(7.5, 3.5), QPointF(7.5, 16.5)); p.drawLine(QPointF(12.5, 3.5), QPointF(12.5, 11))
    # 오른쪽 아래 눈 (보이기/숨기기)
    eye = QPainterPath()
    eye.moveTo(11, 17.5); eye.quadTo(16.5, 11.5, 22, 17.5); eye.quadTo(16.5, 23.5, 11, 17.5)
    p.drawPath(eye)
    p.setBrush(QColor(c)); p.drawEllipse(QPointF(16.5, 17.5), 1.7, 1.7); p.setBrush(Qt.NoBrush)


def _table(p, c):
    p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2, 2)
    p.drawLine(QPointF(3.5, 9.5), QPointF(20.5, 9.5)); p.drawLine(QPointF(3.5, 14.5), QPointF(20.5, 14.5))
    p.drawLine(QPointF(10, 4.5), QPointF(10, 19.5))


def _filter(p, c):
    path = QPainterPath(); path.moveTo(4, 5); path.lineTo(20, 5); path.lineTo(14, 12.5); path.lineTo(14, 19)
    path.lineTo(10, 17); path.lineTo(10, 12.5); path.closeSubpath()
    p.drawPath(path)


def _rate(p, c):            # 환율 = 양방향 화살표
    p.drawLine(QPointF(4, 8.5), QPointF(19, 8.5)); p.drawLine(QPointF(19, 8.5), QPointF(15.5, 5))
    p.drawLine(QPointF(19, 8.5), QPointF(15.5, 12))
    p.drawLine(QPointF(20, 15.5), QPointF(5, 15.5)); p.drawLine(QPointF(5, 15.5), QPointF(8.5, 12))
    p.drawLine(QPointF(5, 15.5), QPointF(8.5, 19))


_ICONS.update({
    "plus": _plus, "doc_add": _doc_add, "import": _import, "export": _export, "duplicate": _duplicate,
    "trash": _trash, "lock": _lock, "unlock": _unlock, "undo": _undo, "redo": _redo, "row_add": _row_add,
    "child_add": _child_add, "row_remove": _remove_row, "up": _up, "down": _down, "image": _image,
    "drawing": _drawing, "expand": _expand, "collapse": _collapse, "brush": _brush, "columns": _columns, "bucket": _bucket, "col_eye": _col_eye,
    "table": _table, "filter": _filter, "rate": _rate,
})


# 포토샵식 패널·작업 표시줄 아이콘 --------------------------------------------------
def _history(p, c):         # 작업 기록 = 시계 + 되돌리는 화살표
    path = QPainterPath()
    path.arcMoveTo(QRectF(4, 4, 16, 16), 160)
    path.arcTo(QRectF(4, 4, 16, 16), 160, -300)
    p.drawPath(path)
    p.drawLine(QPointF(4.6, 9.2), QPointF(4.4, 13.4)); p.drawLine(QPointF(4.4, 13.4), QPointF(8.2, 11.8))
    p.drawLine(QPointF(12, 8), QPointF(12, 12)); p.drawLine(QPointF(12, 12), QPointF(15, 14))


def _info(p, c):
    p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
    p.drawLine(QPointF(12, 11), QPointF(12, 16.5))
    p.setBrush(QColor(c)); p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(12, 7.8), 1.1, 1.1)


def _layers(p, c):          # 레이어(BOM 목록)
    for dy in (0, 4.5):
        path = QPainterPath(); path.moveTo(12, 4 + dy); path.lineTo(20, 8.5 + dy); path.lineTo(12, 13 + dy)
        path.lineTo(4, 8.5 + dy); path.closeSubpath()
        p.drawPath(path)


def _sliders(p, c):         # 속성
    for y, x in ((7, 9), (12, 15), (17, 7)):
        p.drawLine(QPointF(4, y), QPointF(20, y))
        p.setBrush(QColor(c)); p.drawEllipse(QPointF(x, y), 2, 2); p.setBrush(Qt.NoBrush)


def _grip(p, c):            # 작업 표시줄 손잡이
    p.setBrush(QColor(c)); p.setPen(Qt.NoPen)
    for x in (9.5, 14.5):
        for y in (6, 10, 14, 18):
            p.drawEllipse(QPointF(x, y), 1.2, 1.2)


def _grip_h(p, c):          # 패널 손잡이 (가로 점 두 줄)
    p.setBrush(QColor(c)); p.setPen(Qt.NoPen)
    for x in (5, 9.5, 14, 18.5):
        for y in (9.5, 14.5):
            p.drawEllipse(QPointF(x, y), 1.3, 1.3)


def _fold_r(p, c):          # » 아이콘으로 접기
    for dx in (0, 6):
        path = QPainterPath(); path.moveTo(5 + dx, 6); path.lineTo(11 + dx, 12); path.lineTo(5 + dx, 18)
        p.drawPath(path)


def _fold_l(p, c):          # « 펼치기
    for dx in (0, 6):
        path = QPainterPath(); path.moveTo(13 + dx, 6); path.lineTo(7 + dx, 12); path.lineTo(13 + dx, 18)
        p.drawPath(path)


def _expand_ws(p, c):       # 작업 영역 넓게 (네 모서리 바깥 화살표)
    for (x, y, dx, dy) in ((4, 4, 1, 1), (20, 4, -1, 1), (4, 20, 1, -1), (20, 20, -1, -1)):
        path = QPainterPath(); path.moveTo(x + 5 * dx, y); path.lineTo(x, y); path.lineTo(x, y + 5 * dy)
        p.drawPath(path)
        p.drawLine(QPointF(x, y), QPointF(x + 5 * dx, y + 5 * dy))


def _shrink(p, c):          # 원래대로 (안쪽 화살표)
    for (x, y, dx, dy) in ((10, 10, -1, -1), (14, 10, 1, -1), (10, 14, -1, 1), (14, 14, 1, 1)):
        path = QPainterPath(); path.moveTo(x + 4 * dx, y); path.lineTo(x, y); path.lineTo(x, y + 4 * dy)
        p.drawPath(path)
        p.drawLine(QPointF(x, y), QPointF(x + 6 * dx, y + 6 * dy))


def _panel_right(p, c):     # 패널 보이기/숨기기
    p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2, 2)
    p.drawLine(QPointF(14.5, 4.5), QPointF(14.5, 19.5))


def _close_small(p, c):
    p.drawLine(QPointF(8, 8), QPointF(16, 16)); p.drawLine(QPointF(16, 8), QPointF(8, 16))


_ICONS.update({"history": _history, "info": _info, "layers": _layers, "sliders": _sliders, "grip": _grip,
               "panel": _panel_right, "x": _close_small})
_ICONS.update({"grip_h": _grip_h, "fold_r": _fold_r, "fold_l": _fold_l, "expand_ws": _expand_ws, "shrink": _shrink})


# Readystart Hub 2.0 (Creative Cloud 데스크탑 구성) -----------------------------------
def _chevron_l(p, c):
    path = QPainterPath(); path.moveTo(15, 5.5); path.lineTo(8.5, 12); path.lineTo(15, 18.5)
    p.drawPath(path)


def _chevron_d(p, c):
    path = QPainterPath(); path.moveTo(5.5, 9); path.lineTo(12, 15.5); path.lineTo(18.5, 9)
    p.drawPath(path)


def _globe(p, c):
    p.drawEllipse(QPointF(12, 12), 8, 8)
    p.drawEllipse(QPointF(12, 12), 3.6, 8)
    p.drawLine(QPointF(4, 12), QPointF(20, 12))


def _clock(p, c):
    p.drawEllipse(QPointF(12, 12), 8, 8)
    path = QPainterPath(); path.moveTo(12, 7.5); path.lineTo(12, 12); path.lineTo(15.5, 14)
    p.drawPath(path)


def _grid(p, c):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(c))
    for y in (6, 12, 18):
        for x in (6, 12, 18):
            p.drawEllipse(QPointF(x, y), 1.7, 1.7)


def _list(p, c):
    for y in (7, 12, 17):
        p.drawLine(QPointF(9, y), QPointF(20, y))
        p.drawPoint(QPointF(4.5, y))


def _bookmark(p, c):
    path = QPainterPath(); path.moveTo(7, 4.5); path.lineTo(17, 4.5); path.lineTo(17, 19.5)
    path.lineTo(12, 15.5); path.lineTo(7, 19.5); path.closeSubpath()
    p.drawPath(path)


def _arrow_ne(p, c):
    p.drawLine(QPointF(7, 17), QPointF(17, 7))
    path = QPainterPath(); path.moveTo(9.5, 7); path.lineTo(17, 7); path.lineTo(17, 14.5)
    p.drawPath(path)


def _check_circle(p, c):
    p.drawEllipse(QPointF(12, 12), 8, 8)
    path = QPainterPath(); path.moveTo(8.3, 12.2); path.lineTo(11, 14.8); path.lineTo(15.8, 9.6)
    p.drawPath(path)


def _monitor_ok(p, c):      # 모니터 + 오른쪽 아래 초록 체크 (최근 설치됨)
    p.drawRoundedRect(QRectF(3.5, 5, 15, 11), 1.5, 1.5)
    p.drawLine(QPointF(8, 19.5), QPointF(13.5, 19.5))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#2d9d78"))
    p.drawEllipse(QPointF(18, 17), 4.6, 4.6)
    p.setPen(_pen("#ffffff", 1.6))
    path = QPainterPath(); path.moveTo(15.9, 17.1); path.lineTo(17.4, 18.6); path.lineTo(20.1, 15.6)
    p.drawPath(path)


def _web(p, c):             # 브라우저 창
    p.drawRoundedRect(QRectF(3.5, 5, 17, 14), 2, 2)
    p.drawLine(QPointF(3.5, 9), QPointF(20.5, 9))


def _phone(p, c):
    p.drawRoundedRect(QRectF(7.5, 3.5, 9, 17), 2, 2)
    p.drawLine(QPointF(11, 17.5), QPointF(13, 17.5))


def _play(p, c):
    p.drawEllipse(QPointF(12, 12), 8, 8)
    path = QPainterPath(); path.moveTo(10, 8.5); path.lineTo(15.5, 12); path.lineTo(10, 15.5); path.closeSubpath()
    p.drawPath(path)


def _wand(p, c):            # 빠른 작업
    p.drawLine(QPointF(5, 19), QPointF(15, 9))
    for (x, y) in ((17, 4), (20, 7), (13.5, 5.5), (19, 11)):
        p.drawLine(QPointF(x - 1.2, y), QPointF(x + 1.2, y)); p.drawLine(QPointF(x, y - 1.2), QPointF(x, y + 1.2))


def _chat(p, c):
    path = QPainterPath(); path.addRoundedRect(QRectF(4, 5, 16, 11), 3, 3)
    p.drawPath(path)
    path = QPainterPath(); path.moveTo(8, 16); path.lineTo(7.5, 19.5); path.lineTo(11.5, 16)
    p.drawPath(path)


_ICONS.update({"chevron_l": _chevron_l, "chevron_d": _chevron_d, "globe": _globe, "clock": _clock, "grid": _grid,
               "list": _list, "bookmark": _bookmark, "arrow_ne": _arrow_ne, "check_circle": _check_circle,
               "monitor_ok": _monitor_ok, "web": _web, "phone": _phone, "play": _play, "wand": _wand, "chat": _chat})


def _edit(p, c):            # 연필 (프로필 사진 바꾸기)
    path = QPainterPath()
    path.moveTo(5, 19); path.lineTo(5.8, 15.2); path.lineTo(15.5, 5.5); path.lineTo(18.5, 8.5)
    path.lineTo(8.8, 18.2); path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(13.5, 7.5), QPointF(16.5, 10.5))


_ICONS.update({"edit": _edit})


def _dots9(p, c):           # 9점 격자 (모든 종류)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(c))
    for x in (6, 12, 18):
        for y in (6, 12, 18):
            p.drawEllipse(QPointF(x, y), 1.7, 1.7)
    p.restore()


_ICONS.update({"dots9": _dots9})


def _eye(p, c):             # 보기 (파일 열어 보기)
    eye = QPainterPath()
    eye.moveTo(2.5, 12); eye.quadTo(12, 3, 21.5, 12); eye.quadTo(12, 21, 2.5, 12)
    p.drawPath(eye)
    p.drawEllipse(QPointF(12, 12), 3.2, 3.2)


_ICONS["eye"] = _eye
