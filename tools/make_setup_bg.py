"""Readystart Hub 설치 프로그램 배경 그림 (Creative Cloud 설치 화면 구성).

창 전체 그라데이션(Readystart Hub 보라 · 분홍 · 주황) + 오른쪽 흰 카드 + 오른쪽 위 도움말 아이콘.
  installer/hub_setup_start.bmp    왼쪽 로고 · 파란 버튼 있음 (시작 · 완료 화면)
  installer/hub_setup_progress.bmp 왼쪽 진행 막대 자리 (설치 중 화면)
좌표는 960 x 600 (설치 창 안쪽 크기, 100% 배율) 기준이고 그림은 1.5배로 만든다.
installer/setup_ui.iss 의 좌표와 같아야 한다.

python tools/make_setup_bg.py
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, S = 960, 600, 1.5

# setup_ui.iss 와 같은 값
CARD = QRectF(450, 96, 440, 432)
BTN = QRectF(CARD.right() - 32 - 112, CARD.bottom() - 32 - 34, 112, 34)
BRAND = QPointF(150, 286)           # 로고 왼쪽 위
BAR = QRectF(150, 318, 220, 5)      # 진행 막대 자리
HELP = QPointF(842, 34)             # 도움말 ? 원 가운데
BRAND_FONT = "DejaVu Sans"


def background(p: QPainter):
    r = QRectF(0, 0, W, H)
    g = QLinearGradient(0, 0, W, H)
    g.setColorAt(0.0, QColor("#8a2bd6"))
    g.setColorAt(0.45, QColor("#c2245e"))
    g.setColorAt(1.0, QColor("#e2732f"))
    p.fillRect(r, g)
    for col, x, y, rad, a in (("#5b2bd6", 0.05, 0.95, 0.75, 210), ("#ff3d7f", 0.55, 0.05, 0.55, 150),
                              ("#ffb03d", 1.0, 0.9, 0.6, 170), ("#3b2bd6", 0.0, 0.2, 0.45, 140),
                              ("#d6336c", 0.35, 0.55, 0.5, 90)):
        rg = QRadialGradient(QPointF(W * x, H * y), max(W, H) * rad)
        c0 = QColor(col); c0.setAlpha(a)
        c1 = QColor(col); c1.setAlpha(0)
        rg.setColorAt(0, c0)
        rg.setColorAt(1, c1)
        p.fillRect(r, rg)


def card(p: QPainter):
    for i in range(14, 0, -1):          # 부드러운 그림자
        sh = QPainterPath()
        sh.addRoundedRect(CARD.adjusted(-i, -i + 6, i, i + 6), 6 + i, 6 + i)
        p.fillPath(sh, QColor(40, 0, 30, 4))
    path = QPainterPath()
    path.addRoundedRect(CARD, 6, 6)
    p.fillPath(path, QColor("#ffffff"))
    p.setPen(QPen(QColor("#d9d9d9"), 1))
    p.drawLine(QPointF(CARD.left() + 32, CARD.top() + 64), QPointF(CARD.right() - 32, CARD.top() + 64))


def help_icon(p: QPainter):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(HELP, 9, 9)
    f = QFont("DejaVu Sans")
    f.setPixelSize(13)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#b0245a"))
    p.drawText(QRectF(HELP.x() - 9, HELP.y() - 9.5, 18, 18), Qt.AlignCenter, "?")


def brand(p: QPainter):
    from PySide6.QtGui import QImage as _I
    ico = _I(os.path.join(ROOT, "assets", "hub.png"))
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if not ico.isNull():
        p.drawImage(QRectF(BRAND.x(), BRAND.y() - 2, 30, 30), ico)
    f = QFont(BRAND_FONT)
    f.setPixelSize(27)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(QPointF(BRAND.x() + 40, BRAND.y() + 22), "Readystart")


def button(p: QPainter):
    path = QPainterPath()
    path.addRoundedRect(BTN, BTN.height() / 2, BTN.height() / 2)
    p.fillPath(path, QColor("#1473e6"))


def bar_track(p: QPainter):
    path = QPainterPath()
    path.addRoundedRect(BAR, 2.5, 2.5)
    p.fillPath(path, QColor(255, 255, 255, 90))


def render(kind: str) -> QImage:
    img = QImage(int(W * S), int(H * S), QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(S, S)
    background(p)
    card(p)
    help_icon(p)
    if kind == "start":
        brand(p)
        button(p)
    else:
        bar_track(p)
    p.end()
    return img


def main():
    global BRAND_FONT
    QGuiApplication.instance() or QGuiApplication(sys.argv)
    from PySide6.QtGui import QFontDatabase
    d = os.path.join(ROOT, "assets", "fonts")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        fams = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(os.path.join(d, f)))
        if "Source Sans 3" in fams:
            BRAND_FONT = "Source Sans 3"
    for kind in ("start", "progress"):
        out = os.path.join(ROOT, "installer", f"hub_setup_{kind}.bmp")
        render(kind).convertToFormat(QImage.Format_RGB888).save(out, "BMP")
        print(out)


if __name__ == "__main__":
    main()
