"""Tema oscuro con QSS nativo de PyQt6 (sin dependencias externas)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QApplication

PALETTE = {
    "bg": "#14161b",
    "surface": "#1d2027",
    "surface_alt": "#272b34",
    "border": "#343945",
    "text": "#e6e8ee",
    "text_dim": "#8d94a5",
    "accent": "#3d8bfd",
    "accent_hover": "#5c9dfd",
    "mute": "#e5484d",
    "solo": "#f5a524",
    "ok": "#30a46c",
    "warn": "#f5a524",
    "error": "#e5484d",
    "meter_low": "#30a46c",
    "meter_mid": "#f5d90a",
    "meter_high": "#e5484d",
}

STATUS_COLORS = {
    "stopped": PALETTE["text_dim"],
    "starting": PALETTE["accent"],
    "running": PALETTE["ok"],
    "warning": PALETTE["warn"],
    "error": PALETTE["error"],
}


def build_stylesheet(p: dict[str, str] = PALETTE) -> str:
    return f"""
    QWidget {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: "Segoe UI";
        font-size: 10pt;
    }}
    QFrame#TopBar {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 10px;
    }}
    QFrame#TopBar QLabel, QFrame#ChannelStrip QLabel, QFrame#MasterStrip QLabel {{
        background: transparent;
    }}
    QFrame#ChannelStrip, QFrame#MasterStrip {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 10px;
    }}
    QFrame#MasterStrip {{ border-color: {p['accent']}; }}
    QFrame#ChannelStrip[audible="false"] {{ background-color: #191b20; }}
    QLabel#StripTitle {{ font-size: 15pt; font-weight: 600; }}
    QLabel#Dim, QLabel#StripSubtitle {{ color: {p['text_dim']}; font-size: 8.5pt; }}
    QLabel#SectionTitle {{ color: {p['text_dim']}; font-weight: 600; }}
    QLabel#StatusDot {{ border-radius: 6px; min-width: 12px; max-width: 12px;
                        min-height: 12px; max-height: 12px; }}

    QPushButton {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 6px 14px;
    }}
    QPushButton:hover {{ border-color: {p['accent']}; }}
    QPushButton:pressed {{ background-color: {p['accent']}; }}
    QPushButton:disabled {{ color: {p['text_dim']}; border-color: {p['surface_alt']}; }}
    QPushButton#StartButton {{
        background-color: {p['ok']}; border-color: {p['ok']}; font-weight: 600; min-width: 130px;
    }}
    QPushButton#StartButton[running="true"] {{ background-color: {p['mute']}; border-color: {p['mute']}; }}
    QPushButton#MuteButton, QPushButton#SoloButton {{
        padding: 4px 0; min-width: 30px; font-weight: 700;
    }}
    QPushButton#MuteButton:checked {{ background-color: {p['mute']}; border-color: {p['mute']}; }}
    QPushButton#SoloButton:checked {{ background-color: {p['solo']}; border-color: {p['solo']}; color: #111; }}

    QComboBox, QDoubleSpinBox, QLineEdit {{
        background-color: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 4px 6px;
    }}
    QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{ border-color: {p['accent']}; }}
    QComboBox QAbstractItemView {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        selection-background-color: {p['accent']};
    }}
    QDoubleSpinBox#MatrixCell {{ min-width: 72px; qproperty-alignment: AlignCenter; }}
    QDoubleSpinBox#MatrixCell[active="true"] {{
        background-color: #1e3a66; border-color: {p['accent']}; font-weight: 600;
    }}
    QDoubleSpinBox#DbReadout {{ qproperty-alignment: AlignCenter; }}

    QSlider::groove:vertical {{ background: {p['surface_alt']}; width: 6px; border-radius: 3px; }}
    QSlider::sub-page:vertical {{ background: {p['surface_alt']}; border-radius: 3px; }}
    QSlider::add-page:vertical {{ background: {p['accent']}; border-radius: 3px; }}
    QSlider::handle:vertical {{
        background: {p['text']}; height: 14px; margin: 0 -9px; border-radius: 4px;
    }}
    QSlider::handle:vertical:hover {{ background: {p['accent_hover']}; }}

    QTabWidget::pane {{ border: 1px solid {p['border']}; border-radius: 10px; top: -1px; }}
    QTabBar::tab {{
        background: {p['surface']}; color: {p['text_dim']};
        padding: 8px 18px; border: 1px solid {p['border']};
        border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 2px;
    }}
    QTabBar::tab:selected {{ color: {p['text']}; border-bottom: 2px solid {p['accent']}; }}

    QStatusBar {{ background: {p['surface']}; color: {p['text_dim']}; }}
    QMenu {{ background-color: {p['surface']}; border: 1px solid {p['border']}; }}
    QMenu::item {{ padding: 6px 22px; }}
    QMenu::item:selected {{ background-color: {p['accent']}; }}
    QToolTip {{
        background-color: {p['surface_alt']}; color: {p['text']}; border: 1px solid {p['border']};
    }}
    """


def apply_theme(app: "QApplication") -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(build_stylesheet())


def repolish(widget) -> None:
    """Reaplica el QSS tras cambiar una propiedad dinámica (p. ej. running/active)."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
