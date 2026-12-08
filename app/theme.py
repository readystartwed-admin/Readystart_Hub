"""라이트/다크 모드 색상."""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

LIGHT = {
    "header_bg": "#FFFFFF", "header_line": "#B8C2D0", "header_text": "#1F2D3D",
    "assy_bg": "#FFF2CC", "calc_bg": "#EEF3FB", "select_bg": "#FFE3C2", "select_text": "#000000",
    "placeholder": "#A0A7B0", "grid": "#D3D9E2", "totals_bg": "#F3F6FA", "totals_line": "#D0D7E2",
}
DARK = {
    "header_bg": "#2B2F36", "header_line": "#4A515C", "header_text": "#E8EAED",
    "assy_bg": "#4A3F22", "calc_bg": "#25303D", "select_bg": "#8A5A2B", "select_text": "#FFFFFF",
    "placeholder": "#7D848D", "grid": "#3E4550", "totals_bg": "#262A30", "totals_line": "#3B424C",
}
_current = LIGHT
dark_mode = False


def c(name: str) -> QColor:
    return QColor(_current[name])


def apply(app: QApplication, dark: bool):
    global _current, dark_mode
    dark_mode = dark
    _current = DARK if dark else LIGHT
    app.setStyle("Fusion")
    if not dark:
        app.setPalette(app.style().standardPalette())
        return
    p = QPalette()
    base, alt, text = QColor("#1E2125"), QColor("#24282D"), QColor("#E8EAED")
    for role, col in [
        (QPalette.Window, QColor("#2A2E33")), (QPalette.WindowText, text), (QPalette.Base, base),
        (QPalette.AlternateBase, alt), (QPalette.ToolTipBase, QColor("#33383F")), (QPalette.ToolTipText, text),
        (QPalette.Text, text), (QPalette.Button, QColor("#33383F")), (QPalette.ButtonText, text),
        (QPalette.BrightText, QColor("#FF6B6B")), (QPalette.Link, QColor("#8AB4F8")),
        (QPalette.Highlight, QColor("#8A5A2B")), (QPalette.HighlightedText, QColor("#FFFFFF")),
        (QPalette.PlaceholderText, QColor("#7D848D")),
    ]:
        p.setColor(role, col)
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        p.setColor(QPalette.Disabled, role, QColor("#6B7178"))
    app.setPalette(p)
