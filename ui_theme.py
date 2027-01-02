"""
المُطَرِّس — Unified Studio Dark Design System & SVG Icon Library.

Zero external dependencies beyond PyQt5 (including PyQt5.QtSvg) and stdlib.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import types

from PyQt5.QtCore import QByteArray, QEvent, QLocale, QObject, QPoint, QPointF, QRect, QRectF, QSize, QStorageInfo, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import (
    QBrush, QColor, QCursor, QDesktopServices, QFont, QFontDatabase, QFontMetrics, QIcon, QImage, QImageReader, QLinearGradient,
    QPainter, QPalette, QPen, QPixmap, QPolygonF, QRadialGradient,
)
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAction, QApplication, QColorDialog, QDialog, QDialogButtonBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QPushButton, QSizePolicy, QSlider, QSpinBox, QSplitter, QStackedWidget, QStyle, QStyleOptionButton,
    QStylePainter, QToolTip, QVBoxLayout, QWidget, QWidgetAction,
)

PRIMARY_FONT_FAMILY = "Noto Sans Arabic UI"
FONT_STACK = "'Noto Sans Arabic UI', 'Segoe UI', 'Cairo', 'Tajawal', 'Tahoma', 'DejaVu Sans', sans-serif"

_CACHED_JP_FONT_FAMILY = None


def get_japanese_font_family() -> str:
    """Return the best installed Japanese UI font family for the current OS."""
    global _CACHED_JP_FONT_FAMILY
    if _CACHED_JP_FONT_FAMILY is not None:
        return _CACHED_JP_FONT_FAMILY
    if os.name == "nt":
        candidates = (
            "Yu Gothic UI",
            "Meiryo UI",
            "Meiryo",
            "Yu Gothic",
            "BIZ UDPGothic",
            "MS PGothic",
            "MS Gothic",
            "Noto Sans CJK JP",
        )
    else:
        candidates = (
            "Noto Sans CJK JP",
            "Noto Sans JP",
            "Hiragino Sans",
            "IPAGothic",
            "VL Gothic",
            "TakaoPGothic",
            "Meiryo",
            "Yu Gothic",
            "DejaVu Sans",
        )
    try:
        installed = {f.lower().strip(): f for f in QFontDatabase().families()}
        for cand in candidates:
            if cand.lower() in installed:
                _CACHED_JP_FONT_FAMILY = installed[cand.lower()]
                return _CACHED_JP_FONT_FAMILY
    except Exception:
        pass
    _CACHED_JP_FONT_FAMILY = candidates[0]
    return _CACHED_JP_FONT_FAMILY


def make_japanese_font(pixel_size: int = 16, bold: bool = False) -> QFont:
    """Create a crisp QFont with the best installed Japanese font family and integer pixel size."""
    f = QFont(get_japanese_font_family())
    f.setPixelSize(max(8, int(round(pixel_size))))
    if bold:
        f.setBold(True)
    return f

# Studio Dark palette tokens
C_BG_WINDOW = "#16171d"
C_BG_CANVAS = "#111217"
C_BG_CARD = "#1e2029"
C_BG_INPUT = "#14161c"
C_BG_CONTROL = "#252836"
C_BG_CONTROL_HOVER = "#2f3345"
C_BORDER_CARD = "#2c2f3e"
C_BORDER_INPUT = "#32374a"
C_BORDER_CONTROL = "#363b4f"

C_TEXT_PRIMARY = "#edf1f7"
C_TEXT_SECONDARY = "#9aa4b8"
C_TEXT_MUTED = "#6c758a"

C_ACCENT_BLUE = "#2563eb"
C_ACCENT_BLUE_HOVER = "#3b82f6"
C_ACCENT_BLUE_PRESSED = "#1d4ed8"

C_ACCENT_GREEN = "#15803d"
C_ACCENT_GREEN_HOVER = "#16a34a"
C_ACCENT_GREEN_PRESSED = "#166534"

C_ACCENT_RED = "#b91c1c"
C_ACCENT_RED_HOVER = "#dc2626"
C_ACCENT_RED_PRESSED = "#991b1b"

C_ACCENT_TEAL = "#0f766e"
C_ACCENT_TEAL_HOVER = "#0d9488"
C_ACCENT_TEAL_PRESSED = "#115e59"

C_ACCENT_AMBER = "#c2410c"
C_ACCENT_AMBER_HOVER = "#ea580c"
C_ACCENT_AMBER_PRESSED = "#9a3412"
C_ACCENT_AMBER_DARK = "#9a3412"
C_ACCENT_AMBER_DARK_HOVER = "#c2410c"
C_ACCENT_AMBER_DARK_PRESSED = "#7c2d12"

C_ACCENT_PURPLE = "#6d28d9"
C_ACCENT_PURPLE_HOVER = "#7c3aed"
C_ACCENT_PURPLE_PRESSED = "#5b21b6"
C_ACCENT_PURPLE_DARK = "#5b21b6"
C_ACCENT_PURPLE_DARK_HOVER = "#6d28d9"
C_ACCENT_PURPLE_DARK_PRESSED = "#4c1d95"

# Clean 24x24 Lucide-style stroke SVG icon bodies
_SVG_PATHS = {
    "save": (
        '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/>'
        '<polyline points="17 21 17 13 7 13 7 21"/>'
        '<polyline points="7 3 7 8 15 8"/>'
    ),
    "export": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="17 8 12 3 7 8"/>'
        '<line x1="12" y1="3" x2="12" y2="15"/>'
    ),
    "layers": (
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 17 12 22 22 17"/>'
        '<polyline points="2 12 12 17 22 12"/>'
    ),
    "folder": (
        '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>'
    ),
    "image-plus": (
        '<rect x="3" y="3" width="18" height="18" rx="2" ry="2"/>'
        '<circle cx="8.5" cy="8.5" r="1.5"/>'
        '<polyline points="21 15 16 10 5 21"/>'
    ),
    "trash": (
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
        '<path d="M10 11v6"/>'
        '<path d="M14 11v6"/>'
        '<path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>'
    ),
    "x": (
        '<line x1="18" y1="6" x2="6" y2="18"/>'
        '<line x1="6" y1="6" x2="18" y2="18"/>'
    ),
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "refresh": (
        '<polyline points="23 4 23 10 17 10"/>'
        '<path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>'
    ),
    "chevron-left": '<polyline points="15 18 9 12 15 6"/>',
    "chevron-right": '<polyline points="9 18 15 12 9 6"/>',
    "chevron-down": '<polyline points="6 9 12 15 18 9"/>',
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06'
        'a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09'
        'A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83'
        'l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09'
        'A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83'
        'l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09'
        'a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83'
        'l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09'
        'a1.65 1.65 0 0 0-1.51 1z"/>'
    ),
    "plus": (
        '<line x1="12" y1="5" x2="12" y2="19"/>'
        '<line x1="5" y1="12" x2="19" y2="12"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="8"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
    ),
    "sparkles": (
        '<path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21'
        'l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3L12 3z"/>'
    ),
    "clipboard": (
        '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>'
        '<rect x="8" y="2" width="8" height="4" rx="1" ry="1"/>'
    ),
    "file-text": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<line x1="16" y1="13" x2="8" y2="13"/>'
        '<line x1="16" y1="17" x2="8" y2="17"/>'
        '<line x1="10" y1="9" x2="8" y2="9"/>'
    ),
    "palette": (
        '<circle cx="13.5" cy="6.5" r="0.8"/>'
        '<circle cx="17.5" cy="10.5" r="0.8"/>'
        '<circle cx="8.5" cy="7.5" r="0.8"/>'
        '<circle cx="6.5" cy="12.5" r="0.8"/>'
        '<path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.93 0 1.5-.67 1.5-1.5 0-.39-.15-.74-.39-1.01'
        '-.23-.26-.38-.61-.38-.99 0-.83.67-1.5 1.5-1.5H16c3.31 0 6-2.69 6-6 0-4.96-4.49-9-10-9z"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="13" height="13" rx="2" ry="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "paste": (
        '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>'
        '<rect x="8" y="2" width="8" height="4" rx="1" ry="1"/>'
        '<path d="M9 14l2 2 4-4"/>'
    ),
    "wand": (
        '<path d="M15 4V2"/>'
        '<path d="M15 16v-2"/>'
        '<path d="M8 9h2"/>'
        '<path d="M20 9h2"/>'
        '<path d="M17.8 11.8L19 13"/>'
        '<path d="M17.8 6.2L19 5"/>'
        '<path d="M3 21l9-9"/>'
        '<path d="M12.2 6.2L11 5"/>'
    ),
    "rotate-ccw": (
        '<polyline points="1 4 1 10 7 10"/>'
        '<path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/>'
    ),
    "rotate-cw": (
        '<polyline points="23 4 23 10 17 10"/>'
        '<path d="M20.49 15a9 9 0 1 1-2.13-9.36L23 10"/>'
    ),
    "flip-h": (
        '<line x1="12" y1="3" x2="12" y2="21" stroke-dasharray="2 2"/>'
        '<polygon points="16 7 21 12 16 17 16 7"/>'
        '<polygon points="8 7 3 12 8 17 8 7"/>'
    ),
    "flip-v": (
        '<line x1="3" y1="12" x2="21" y2="12" stroke-dasharray="2 2"/>'
        '<polygon points="7 8 12 3 17 8 7 8"/>'
        '<polygon points="7 16 12 21 17 16 7 16"/>'
    ),
    "shapes": (
        '<circle cx="17" cy="17" r="4"/>'
        '<rect x="3" y="13" width="8" height="8" rx="1"/>'
        '<polygon points="12 3 17 10 7 10 12 3"/>'
    ),
    "tag": (
        '<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/>'
        '<line x1="7" y1="7" x2="7.01" y2="7"/>'
    ),
    "sliders": (
        '<line x1="4" y1="21" x2="4" y2="14"/>'
        '<line x1="4" y1="10" x2="4" y2="3"/>'
        '<line x1="12" y1="21" x2="12" y2="12"/>'
        '<line x1="12" y1="8" x2="12" y2="3"/>'
        '<line x1="20" y1="21" x2="20" y2="16"/>'
        '<line x1="20" y1="12" x2="20" y2="3"/>'
        '<line x1="1" y1="14" x2="7" y2="14"/>'
        '<line x1="9" y1="8" x2="15" y2="8"/>'
        '<line x1="17" y1="16" x2="23" y2="16"/>'
    ),
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none"/>',
    "bolt": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "info": (
        '<circle cx="12" cy="12" r="10"/>'
        '<line x1="12" y1="16" x2="12" y2="12"/>'
        '<line x1="12" y1="8" x2="12.01" y2="8"/>'
    ),
    "eraser": (
        '<path d="M20 20H7L3 16c-.8-.8-.8-2 0-2.8L13.4 2.8c.8-.8 2-.8 2.8 0L21.2 7.8c.8.8.8 2 0 2.8L12 20"/>'
        '<path d="M7.5 8.5l8 8"/>'
    ),
    "brush": (
        '<path d="M9.06 11.9l8.07-8.06a2.85 2.85 0 1 1 4.03 4.03l-8.06 8.08"/>'
        '<path d="M7.07 14.94c-1.66 0-3 1.35-3 3.02 0 1.33-2.5 1.52-2 2.02 1.08 1.1 2.49 2.02 4 2.02'
        ' 2.2 0 4-1.8 4-4.04a3.01 3.01 0 0 0-3-3.02z"/>'
    ),
    "panel-bottom": (
        '<rect x="3" y="3" width="18" height="18" rx="2"/>'
        '<line x1="3" y1="15" x2="21" y2="15"/>'
    ),
    "external-link": (
        '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'
        '<polyline points="15 3 21 3 21 9"/>'
        '<line x1="10" y1="14" x2="21" y2="3"/>'
    ),
    "download": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="7 10 12 15 17 10"/>'
        '<line x1="12" y1="15" x2="12" y2="3"/>'
    ),
    "map-pin": (
        '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>'
        '<circle cx="12" cy="10" r="3"/>'
    ),
    "eye": (
        '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>'
        '<circle cx="12" cy="12" r="3"/>'
    ),
    "eye-off": (
        '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/>'
        '<path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/>'
        '<line x1="1" y1="1" x2="23" y2="23"/>'
    ),
    "scan-text": (
        '<path d="M3 7V5a2 2 0 0 1 2-2h2"/>'
        '<path d="M17 3h2a2 2 0 0 1 2 2v2"/>'
        '<path d="M21 17v2a2 2 0 0 1-2 2h-2"/>'
        '<path d="M7 21H5a2 2 0 0 1-2-2v-2"/>'
        '<line x1="7" y1="8" x2="17" y2="8"/>'
        '<line x1="7" y1="12" x2="17" y2="12"/>'
        '<line x1="7" y1="16" x2="13" y2="16"/>'
    ),
    "scissors": (
        '<circle cx="6" cy="6" r="3"/>'
        '<circle cx="6" cy="18" r="3"/>'
        '<line x1="20" y1="4" x2="8.12" y2="15.88"/>'
        '<line x1="14.47" y1="14.48" x2="20" y2="20"/>'
        '<line x1="8.12" y1="8.12" x2="12" y2="12"/>'
    ),
    "check-check": (
        '<path d="M18 6L7 17l-5-5"/>'
        '<path d="M22 10l-7.5 7.5L13 16"/>'
    ),
    "file-check": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<path d="M9 15l2 2 4-4"/>'
    ),
    "book-open": (
        '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>'
        '<path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'
    ),
    "help-circle": (
        '<circle cx="12" cy="12" r="10"/>'
        '<path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/>'
        '<line x1="12" y1="17" x2="12.01" y2="17"/>'
    ),
    "coffee": (
        '<path d="M18 8h1a4 4 0 0 1 0 8h-1"/>'
        '<path d="M2 8h16v9a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8z"/>'
        '<line x1="6" y1="1" x2="6" y2="4"/>'
        '<line x1="10" y1="1" x2="10" y2="4"/>'
        '<line x1="14" y1="1" x2="14" y2="4"/>'
    ),
    "stamp": (
        '<path d="M5 20h14"/>'
        '<path d="M6 16h12a2 2 0 0 0 2-2v-1a2 2 0 0 0-2-2h-3l.8-4.5A3.5 3.5 0 0 0 12.35 2h-.7'
        'A3.5 3.5 0 0 0 8.2 6.5L9 11H6a2 2 0 0 0-2 2v1a2 2 0 0 0 2 2z"/>'
    ),
    "check-square": (
        '<polyline points="9 11 12 14 22 4"/>'
        '<path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>'
    ),
    "pipette": (
        '<path d="M2 22l1-1h3l9-9"/>'
        '<path d="M3 21v-3l9-9"/>'
        '<path d="M15 6l3.4-3.4a2.1 2.1 0 1 1 3 3L18 9l.4.4a2.1 2.1 0 1 1-3 3l-3.8-3.8a2.1 2.1 0 1 1 3-3l.4.4z"/>'
    ),
    "lock": (
        '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>'
        '<path d="M7 11V7a5 5 0 0 1 10 0v4"/>'
    ),
    "shield": (
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'
    ),
    "paint-bucket": (
        '<path d="M19 11l-8-8-8.6 8.6a2 2 0 0 0 0 2.8l5.2 5.2c.8.8 2 .8 2.8 0L19 11z"/>'
        '<path d="M5 2l5 5"/>'
        '<path d="M2 13h15"/>'
        '<path d="M22 20a2 2 0 1 1-4 0c0-1.6 1.7-2.4 2-4 .3 1.6 2 2.4 2 4z"/>'
    ),
    "package": (
        '<path d="M16.5 9.4l-9-5.19"/>'
        '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8'
        'a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>'
        '<polyline points="3.27 6.96 12 12.01 20.73 6.96"/>'
        '<line x1="12" y1="22.08" x2="12" y2="12"/>'
    ),
    "type": (
        '<polyline points="4 7 4 4 20 4 20 7"/>'
        '<line x1="9" y1="20" x2="15" y2="20"/>'
        '<line x1="12" y1="4" x2="12" y2="20"/>'
    ),
    "crosshair": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="21" y1="12" x2="17" y2="12"/>'
        '<line x1="7" y1="12" x2="3" y2="12"/>'
        '<line x1="12" y1="7" x2="12" y2="3"/>'
        '<line x1="12" y1="21" x2="12" y2="17"/>'
    ),
    "arrow-up": (
        '<line x1="12" y1="19" x2="12" y2="5"/>'
        '<polyline points="5 12 12 5 19 12"/>'
    ),
    "arrow-down": (
        '<line x1="12" y1="5" x2="12" y2="19"/>'
        '<polyline points="19 12 12 19 5 12"/>'
    ),
    "grid": (
        '<rect x="3" y="3" width="7" height="7" rx="1"/>'
        '<rect x="14" y="3" width="7" height="7" rx="1"/>'
        '<rect x="3" y="14" width="7" height="7" rx="1"/>'
        '<rect x="14" y="14" width="7" height="7" rx="1"/>'
    ),
    "list": (
        '<line x1="8" y1="6" x2="21" y2="6"/>'
        '<line x1="8" y1="12" x2="21" y2="12"/>'
        '<line x1="8" y1="18" x2="21" y2="18"/>'
        '<circle cx="4" cy="6" r="1"/>'
        '<circle cx="4" cy="12" r="1"/>'
        '<circle cx="4" cy="18" r="1"/>'
    ),
    "hard-drive": (
        '<line x1="22" y1="12" x2="2" y2="12"/>'
        '<path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>'
        '<line x1="6" y1="16" x2="6.01" y2="16"/>'
        '<line x1="10" y1="16" x2="10.01" y2="16"/>'
    ),
    "unlock": (
        '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>'
        '<path d="M7 11V7a5 5 0 0 1 9.9-1"/>'
    ),
    "link": (
        '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
        '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>'
    ),
}

APP_CONFIG_DIR = os.path.expanduser("~/.config/Mutarris")
_LEGACY_CONFIG_DIR = os.path.expanduser("~/.config/CleanManga")


def ensure_mutarris_config_dir():
    """Ensure ~/.config/Mutarris exists, migrating active JSON configs once from legacy path."""
    os.makedirs(APP_CONFIG_DIR, exist_ok=True)
    if os.path.isdir(_LEGACY_CONFIG_DIR):
        for fname in os.listdir(_LEGACY_CONFIG_DIR):
            if not fname.endswith(".json") or ".backup" in fname or ".bak" in fname:
                continue
            src = os.path.join(_LEGACY_CONFIG_DIR, fname)
            dst = os.path.join(APP_CONFIG_DIR, fname)
            if os.path.isfile(src) and not os.path.exists(dst):
                try:
                    shutil.copy2(src, dst)
                except Exception:
                    pass
    return APP_CONFIG_DIR


ensure_mutarris_config_dir()

_ICON_CACHE = {}
_QSS_ASSET_DIR = os.path.join(tempfile.gettempdir(), "mutarris_ui_icons")
_QSS_ASSETS_READY = False


def svg_icon(name: str, color: str = "#d8dee9", size: int = 16) -> QIcon:
    """Render a crisp 2x HiDPI QIcon from an embedded Lucide-style SVG definition."""
    key = (name, color, size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached

    body = _SVG_PATHS.get(name, "")
    if not body:
        return QIcon()

    body = body.replace("currentColor", color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="{size}" height="{size}" fill="none" stroke="{color}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    dpr = 2.0
    px_size = int(round(size * dpr))
    pixmap = QPixmap(px_size, px_size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)

    icon = QIcon(pixmap)
    _ICON_CACHE[key] = icon
    return icon


def _ensure_qss_svg_assets() -> str:
    """Write tiny SVG indicator files once so QSS url(...) draws crisp arrows & checkmarks."""
    global _QSS_ASSETS_READY
    if not _QSS_ASSETS_READY or not os.path.isdir(_QSS_ASSET_DIR):
        os.makedirs(_QSS_ASSET_DIR, exist_ok=True)
        assets = {
            "spin_up.svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 8">'
                '<polyline points="2,6 6,2 10,6" fill="none" stroke="#b8c2d4" '
                'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
            "spin_down.svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 8">'
                '<polyline points="2,2 6,6 10,2" fill="none" stroke="#b8c2d4" '
                'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
            "spin_up_disabled.svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 8">'
                '<polyline points="2,6 6,2 10,6" fill="none" stroke="#4f566b" '
                'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
            "spin_down_disabled.svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 8">'
                '<polyline points="2,2 6,6 10,2" fill="none" stroke="#4f566b" '
                'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
            "combo_down.svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 8">'
                '<polyline points="2,2 6,6 10,2" fill="none" stroke="#9aa4b8" '
                'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
            "check_white.svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 14 14">'
                '<polyline points="2.5,7.2 5.7,10.5 11.5,3.5" fill="none" stroke="#ffffff" '
                'stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
        }
        for fname, content in assets.items():
            fpath = os.path.join(_QSS_ASSET_DIR, fname)
            if not os.path.exists(fpath):
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(content)
        _QSS_ASSETS_READY = True
    return _QSS_ASSET_DIR.replace("\\", "/")


def set_widget_variant(widget, variant: str):
    """Apply a semantic QSS variant dynamic property and refresh widget polish."""
    if widget is None:
        return
    widget.setProperty("variant", variant)
    st = widget.style()
    if st is not None:
        st.unpolish(widget)
        st.polish(widget)
    widget.update()


def style_color_swatch(btn, qcolor: QColor, text_mode: bool = False):
    """Style color swatch buttons cleanly with accessible contrast and crisp borders."""
    if btn is None or qcolor is None or not qcolor.isValid():
        return
    fg = "#ffffff" if qcolor.lightness() < 140 else "#111217"
    if text_mode:
        btn.setStyleSheet(
            f"QPushButton {{ background-color: {qcolor.name()}; color: {fg}; "
            f"border: 1px solid #58607a; border-radius: 5px; padding: 3px 8px; "
            f"font-size: 11px; font-weight: 600; }}"
            f"QPushButton:hover {{ border-color: #93c5fd; }}"
        )
    else:
        btn.setStyleSheet(
            f"QPushButton {{ background-color: {qcolor.name()}; color: {fg}; "
            f"border: 1px solid #58607a; border-radius: 5px; padding: 0; }}"
            f"QPushButton:hover {{ border-color: #93c5fd; }}"
        )


def normalize_fill_gradient(grad):
    """تطبيع بيانات التدرّج اللوني (خطي أو دائري متعدد الألوان) وإرجاع قاموس قياسي أو None."""
    if not isinstance(grad, dict):
        return None
    g_type = str(grad.get("type", "") or "").strip().lower()
    if g_type not in ("linear", "radial"):
        return None
    raw_stops = grad.get("stops")
    stops = []
    if isinstance(raw_stops, (list, tuple)):
        for st in raw_stops:
            if not isinstance(st, dict):
                continue
            qc = QColor(str(st.get("color", "") or ""))
            if not qc.isValid():
                continue
            try:
                pos = max(0.0, min(1.0, float(st.get("pos", 0.0))))
            except Exception:
                pos = 0.0
            stops.append({"pos": round(pos, 3), "color": qc.name().lower()})
    if len(stops) < 2:
        c1 = QColor(str(grad.get("color1", "#ef4444") or "#ef4444"))
        c2 = QColor(str(grad.get("color2", "#facc15") or "#facc15"))
        if not c1.isValid():
            c1 = QColor("#ef4444")
        if not c2.isValid():
            c2 = QColor("#facc15")
        stops = [
            {"pos": 0.0, "color": c1.name().lower()},
            {"pos": 1.0, "color": c2.name().lower()},
        ]
    else:
        stops.sort(key=lambda s: s["pos"])
        stops = stops[:10]
    try:
        ang = float(grad.get("angle", 90.0)) % 360.0
    except Exception:
        ang = 90.0
    try:
        radius = max(15.0, min(150.0, float(grad.get("radius", 55.0))))
    except Exception:
        radius = 55.0
    return {
        "type": g_type,
        "stops": stops,
        "color1": stops[0]["color"],
        "color2": stops[-1]["color"],
        "angle": ang,
        "radius": round(radius, 1),
    }


def style_gradient_swatch(btn, grad, text_mode: bool = True):
    """تلوين زر اختيار اللون بالتدرّج اللوني النشط (خطي أو دائري متعدد الألوان)."""
    g = normalize_fill_gradient(grad)
    if btn is None or g is None:
        return
    stops = g.get("stops", [])
    if stops:
        avg_l = sum(QColor(s["color"]).lightness() for s in stops) // len(stops)
        stops_css = ", ".join(f"stop:{s['pos']:.3f} {s['color']}" for s in stops)
    else:
        avg_l = 128
        stops_css = f"stop:0 {g['color1']}, stop:1 {g['color2']}"
    fg = "#ffffff" if avg_l < 145 else "#111217"
    if g["type"] == "radial":
        rad_f = max(0.15, min(1.5, float(g.get("radius", 55.0)) / 100.0))
        bg_css = (
            f"qradialgradient(cx:0.5, cy:0.5, radius:{rad_f:.2f}, fx:0.5, fy:0.5, "
            f"{stops_css})"
        )
    else:
        rad = math.radians(g["angle"])
        dx = math.cos(rad) * 0.5
        dy = math.sin(rad) * 0.5
        bg_css = (
            f"qlineargradient(x1:{0.5 - dx:.3f}, y1:{0.5 - dy:.3f}, "
            f"x2:{0.5 + dx:.3f}, y2:{0.5 + dy:.3f}, "
            f"{stops_css})"
        )
    if text_mode:
        btn.setStyleSheet(
            f"QPushButton {{ background: {bg_css}; color: {fg}; "
            f"border: 1px solid #93c5fd; border-radius: 5px; padding: 3px 8px; "
            f"font-size: 11px; font-weight: 700; }}"
            f"QPushButton:hover {{ border-color: #fde047; }}"
        )
    else:
        btn.setStyleSheet(
            f"QPushButton {{ background: {bg_css}; color: {fg}; "
            f"border: 1px solid #93c5fd; border-radius: 5px; padding: 0; }}"
            f"QPushButton:hover {{ border-color: #fde047; }}"
        )


def configure_spinbox(spin, min_w: int = 64, height: int = 25):
    """Force LTR Western digits (123), left alignment, and comfortable minimum width on a QSpinBox."""
    spin.setLayoutDirection(Qt.LeftToRight)
    spin.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
    spin.setMinimumWidth(min_w)
    spin.setFixedHeight(height)
    spin.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    le = spin.lineEdit()
    if le is not None:
        le.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        le.setTextMargins(1, 0, 0, 0)


def configure_rtl_plain_text_edit(edit):
    """Force RTL direction and physical right alignment on a QPlainTextEdit/QTextEdit."""
    if edit is None:
        return
    edit.setLayoutDirection(Qt.RightToLeft)
    doc = edit.document()
    if doc is not None:
        opt = doc.defaultTextOption()
        opt.setTextDirection(Qt.RightToLeft)
        opt.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        doc.setDefaultTextOption(opt)


def open_folder_in_file_manager(folder_path: str) -> bool:
    """Open a local folder in the OS file manager reliably across Linux/Windows/macOS."""
    raw = str(folder_path or "").strip()
    if not raw:
        return False
    p = os.path.abspath(os.path.expanduser(raw))
    if os.path.isfile(p):
        p = os.path.dirname(p)
    if not os.path.isdir(p):
        return False

    try:
        if sys.platform == "win32":
            os.startfile(p)
            return True
        if sys.platform == "darwin":
            subprocess.Popen(
                ["open", p],
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True

        file_uri = QUrl.fromLocalFile(p).toString()
        clean_env = os.environ.copy()
        for k in (
            "LD_LIBRARY_PATH",
            "LD_PRELOAD",
            "QT_PLUGIN_PATH",
            "QT_QPA_PLATFORM_PLUGIN_PATH",
            "QML2_IMPORT_PATH",
            "PYTHONHOME",
            "PYTHONPATH",
        ):
            clean_env.pop(k, None)

        # 1. Freedesktop FileManager1 DBus (opens & raises active desktop file manager cleanly)
        gdbus = shutil.which("gdbus")
        if gdbus:
            try:
                res = subprocess.run(
                    [
                        gdbus, "call", "--session",
                        "--dest", "org.freedesktop.FileManager1",
                        "--object-path", "/org/freedesktop/FileManager1",
                        "--method", "org.freedesktop.FileManager1.ShowFolders",
                        f"['{file_uri}']", "",
                    ],
                    env=clean_env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
                if res.returncode == 0:
                    return True
            except Exception:
                pass

        # 2. Direct desktop file manager binary
        for fm in ("nemo", "nautilus", "dolphin", "thunar", "pcmanfm", "caja"):
            exe = shutil.which(fm)
            if exe:
                try:
                    subprocess.Popen(
                        [exe, p],
                        env=clean_env,
                        start_new_session=True,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return True
                except Exception:
                    pass

        # 3. gio open fallback
        gio = shutil.which("gio")
        if gio:
            try:
                res = subprocess.run(
                    [gio, "open", file_uri],
                    env=clean_env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
                if res.returncode == 0:
                    return True
            except Exception:
                pass

        # 4. xdg-open fallback
        xdg = shutil.which("xdg-open")
        if xdg:
            try:
                proc = subprocess.Popen(
                    [xdg, p],
                    env=clean_env,
                    start_new_session=True,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if proc.poll() in (None, 0):
                    return True
            except Exception:
                pass

        return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
    except Exception:
        return False


_QT_STD_BTN_AR = {
    "ok": "حسنًا",
    "yes": "نعم",
    "no": "لا",
    "cancel": "إلغاء",
    "close": "إغلاق",
    "save": "حفظ",
    "discard": "تجاهل",
    "apply": "تطبيق",
    "yes to all": "نعم للكل",
    "no to all": "لا للكل",
    "retry": "إعادة المحاولة",
    "ignore": "تجاهل",
    "abort": "إيقاف",
    "reset": "إعادة ضبط",
    "open": "فتح",
    "help": "مساعدة",
}


def _localize_qt_button(btn):
    """ترجمة أزرار نوافذ Qt القياسية تلقائيًّا من الإنجليزية إلى العربية الفصيحة."""
    try:
        raw = btn.text() or ""
        if not raw:
            return
        key = raw.replace("&", "").strip().lower()
        ar = _QT_STD_BTN_AR.get(key)
        if ar and raw != ar:
            btn.setText(ar)
    except Exception:
        pass


class _GlobalRTLFixFilter(QObject):
    """Automatically patch QPushButton icon+text painting, horizontal QHeaderView RTL alignment, and Arabic RTL QMessageBox/QDialogButtonBox localization."""

    def eventFilter(self, obj, event):
        et = event.type()
        if et in (QEvent.Polish, QEvent.Show):
            if isinstance(obj, QMessageBox):
                obj.setLayoutDirection(Qt.RightToLeft)
                for lbl in obj.findChildren(QLabel):
                    if lbl.pixmap() is None:
                        lbl.setLayoutDirection(Qt.RightToLeft)
                        lbl.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
                for btn in obj.findChildren(QAbstractButton):
                    _localize_qt_button(btn)
            elif isinstance(obj, QDialogButtonBox):
                obj.setLayoutDirection(Qt.RightToLeft)
                for btn in obj.buttons():
                    _localize_qt_button(btn)
            elif isinstance(obj, QPushButton):
                _localize_qt_button(obj)
                if not getattr(obj, "_rtl_icon_paint_patched", False) and not isinstance(obj, RTLButton):
                    obj.paintEvent = types.MethodType(_paint_rtl_pushbutton, obj)
                    obj._rtl_icon_paint_patched = True
            elif isinstance(obj, QHeaderView):
                if obj.orientation() == Qt.Horizontal and not getattr(obj, "_rtl_hdr_aligned", False):
                    obj.setDefaultAlignment(Qt.AlignCenter)
                    obj._rtl_hdr_aligned = True
        return False


def _paint_rtl_pushbutton(self, event):
    """
    Paint a QPushButton with its full QSS bevel & text color, keeping
    Arabic text and its icon tightly paired and centered:
    [icon] [6px gap] [Arabic text] (reading right-to-left: Arabic text THEN icon).
    Fixes Qt 5's QStyleSheetStyle bug that inserts a wide gap between them,
    and compensates for QSS padding re-subtraction in CE_PushButtonLabel.
    """
    opt = QStyleOptionButton()
    self.initStyleOption(opt)
    txt = opt.text
    ic = opt.icon
    if not txt or ic.isNull():
        QPushButton.paintEvent(self, event)
        return

    ic_sz = opt.iconSize if opt.iconSize.isValid() else QSize(14, 14)

    opt_bg = QStyleOptionButton(opt)
    opt_bg.text = ""
    opt_bg.icon = QIcon()
    p = QStylePainter(self)
    p.drawControl(QStyle.CE_PushButtonBevel, opt_bg)

    r = self.rect()
    cr = self.style().subElementRect(QStyle.SE_PushButtonContents, opt_bg, self)
    if not cr.isValid():
        cr = r

    pad_l = max(0, cr.left() - r.left())
    pad_r = max(0, r.right() - cr.right())

    p.setFont(self.font())
    fm = p.fontMetrics()
    gap = 6
    tw = max(fm.horizontalAdvance(txt), fm.boundingRect(txt).width())
    if opt.state & QStyle.State_On:
        bf = QFont(self.font())
        bf.setBold(True)
        bfm = QFontMetrics(bf)
        tw = max(tw, bfm.horizontalAdvance(txt), bfm.boundingRect(txt).width())
    tw += 4
    iw = ic_sz.width()
    ih = ic_sz.height()
    total_w = tw + gap + iw

    start_x = cr.x() + max(0, (cr.width() - total_w) // 2)
    # Icon always sits immediately to the LEFT of the Arabic text (i.e. AFTER the text in RTL reading order)
    ix = start_x
    tx = ix + iw + gap
    iy = cr.y() + (cr.height() - ih) // 2

    mode = QIcon.Disabled if not self.isEnabled() else QIcon.Normal
    ic.paint(p, QRect(ix, iy, iw, ih), Qt.AlignCenter, mode)

    # Paint text via QStyleSheetStyle CE_PushButtonLabel while compensating for horizontal QSS padding
    lbl_x = max(r.left(), tx - pad_l - 2)
    lbl_w = min(r.right() - lbl_x + 1, tw + pad_l + pad_r + 8)
    opt_lbl = QStyleOptionButton(opt)
    opt_lbl.icon = QIcon()
    opt_lbl.iconSize = QSize(0, 0)
    opt_lbl.rect = QRect(lbl_x, r.y(), max(0, lbl_w), r.height())
    p.drawControl(QStyle.CE_PushButtonLabel, opt_lbl)


class RTLButton(QPushButton):
    """QPushButton that pairs Arabic text (right) tightly with its icon (left)."""
    def paintEvent(self, event):
        _paint_rtl_pushbutton(self, event)


def install_rtl_button_icon_fix(root_widget):
    """
    Patch QPushButton instances under root_widget so any button with both text
    and an icon renders cleanly centered in Arabic RTL order: text THEN icon.
    Skips the canvas toolbar buttons (which are icon-only custom vector icons).
    """
    if root_widget is None:
        return
    for btn in root_widget.findChildren(QPushButton):
        if getattr(btn, "_rtl_icon_paint_patched", False):
            continue
        if isinstance(btn, RTLButton):
            continue
        btn.paintEvent = types.MethodType(_paint_rtl_pushbutton, btn)
        btn._rtl_icon_paint_patched = True


def build_master_qss() -> str:
    """Return the single unified Studio Dark QSS stylesheet for Mutarris."""
    asset_dir = _ensure_qss_svg_assets()
    up_url = f"{asset_dir}/spin_up.svg"
    down_url = f"{asset_dir}/spin_down.svg"
    up_dis_url = f"{asset_dir}/spin_up_disabled.svg"
    down_dis_url = f"{asset_dir}/spin_down_disabled.svg"
    combo_down_url = f"{asset_dir}/combo_down.svg"
    check_url = f"{asset_dir}/check_white.svg"

    return f"""
        QMainWindow, QDialog {{
            background-color: {C_BG_WINDOW};
            color: {C_TEXT_PRIMARY};
            font-family: {FONT_STACK};
            font-size: 11px;
        }}
        QWidget {{
            font-family: {FONT_STACK};
            font-size: 11px;
            color: {C_TEXT_PRIMARY};
        }}
        #centralWidget, #left_panel, #right_panel, #canvas_container {{
            background-color: {C_BG_WINDOW};
            color: {C_TEXT_PRIMARY};
        }}
        #right_footer {{
            background-color: {C_BG_WINDOW};
            border-top: 1px solid {C_BORDER_CARD};
        }}
        #canvas_toolbar {{
            background-color: #181920;
            border: 1px solid #282b38;
            border-radius: 6px;
        }}

        /* Tabs — identical font-weight on selected/unselected prevents Arabic clipping in Qt5 */
        QTabWidget::pane {{
            border: 1px solid {C_BORDER_CARD};
            border-radius: 6px;
            background-color: {C_BG_WINDOW};
            top: -1px;
        }}
        QTabBar {{
            font-size: 11px;
            font-weight: 600;
        }}
        QTabBar::tab {{
            background-color: #121318;
            color: {C_TEXT_SECONDARY};
            font-size: 11px;
            font-weight: 600;
            padding: 6px 18px;
            min-width: 108px;
            margin-left: 2px;
            border-top-left-radius: 5px;
            border-top-right-radius: 5px;
            border: 1px solid transparent;
            border-bottom: 2px solid transparent;
        }}
        QTabBar::tab:hover:!selected {{
            color: {C_TEXT_PRIMARY};
            background-color: #1b1d26;
        }}
        QTabBar::tab:selected {{
            background-color: {C_BG_CARD};
            color: #ffffff;
            font-weight: 600;
            border-color: {C_BORDER_CARD};
            border-bottom: 2px solid {C_ACCENT_BLUE_HOVER};
        }}

        /* Scroll areas */
        QScrollArea {{
            background-color: transparent;
            border: none;
        }}
        QScrollArea > QWidget > QWidget {{
            background-color: transparent;
        }}

        /* Cards & subtle right-edge accents (RTL) */
        QFrame[card="true"] {{
            background-color: {C_BG_CARD};
            border: 1px solid {C_BORDER_CARD};
            border-radius: 7px;
        }}
        QFrame[cardAccent="blue"] {{
            border-right: 2px solid #3b82f6;
        }}
        QFrame[cardAccent="teal"] {{
            border-right: 2px solid #14b8a6;
        }}
        QFrame[cardAccent="amber"] {{
            border-right: 2px solid #ea580c;
        }}
        QFrame[cardAccent="purple"] {{
            border-right: 2px solid #8b5cf6;
        }}
        QGroupBox {{
            background-color: {C_BG_CARD};
            border: 1px solid {C_BORDER_CARD};
            border-radius: 7px;
            margin-top: 10px;
            padding-top: 12px;
            font-size: 11px;
            font-weight: 600;
            color: #cbd5e1;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 12px;
            padding: 0 6px;
        }}

        /* Semantic labels */
        QLabel {{
            background: transparent;
            border: none;
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel[role="section-title"] {{
            font-size: 11px;
            font-weight: 600;
            color: #cbd5e1;
        }}
        QLabel[role="muted"] {{
            font-size: 10px;
            font-weight: 500;
            color: {C_TEXT_SECONDARY};
        }}
        QLabel[role="queue-preview"] {{
            background-color: {C_BG_INPUT};
            color: #f1f5f9;
            border: 1px solid {C_BORDER_CARD};
            border-radius: 5px;
            padding: 4px 7px;
            font-size: 12px;
            font-weight: 600;
        }}
        QLabel[role="progress"] {{
            font-size: 10px;
            font-weight: 600;
            color: #93c5fd;
            padding: 2px 2px;
        }}
        QLabel[role="counter"] {{
            background-color: {C_BG_INPUT};
            color: {C_TEXT_SECONDARY};
            border: 1px solid {C_BORDER_CARD};
            border-radius: 5px;
            padding: 5px 8px;
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel[role="counter"][active="true"] {{
            background-color: #2e1065;
            color: #e9d5ff;
            border: 1px solid #7c3aed;
        }}

        /* Base button */
        QPushButton {{
            background-color: {C_BG_CONTROL};
            color: #e2e8f0;
            border: 1px solid {C_BORDER_CONTROL};
            border-radius: 5px;
            padding: 2px 5px;
            font-size: 11px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background-color: {C_BG_CONTROL_HOVER};
            border-color: #4b526d;
            color: #ffffff;
        }}
        QPushButton:pressed {{
            background-color: #1f2230;
        }}
        QPushButton:disabled {{
            background-color: #191b24;
            color: #52596f;
            border-color: #252836;
        }}

        /* Button semantic variants */
        QPushButton[variant="primary"] {{
            background-color: {C_ACCENT_BLUE};
            color: #ffffff;
            border: 1px solid #3b82f6;
        }}
        QPushButton[variant="primary"]:hover {{
            background-color: {C_ACCENT_BLUE_HOVER};
            border-color: #60a5fa;
        }}
        QPushButton[variant="primary"]:pressed {{
            background-color: {C_ACCENT_BLUE_PRESSED};
        }}

        QPushButton[variant="secondary"] {{
            background-color: {C_BG_CONTROL};
            color: #e2e8f0;
            border: 1px solid {C_BORDER_CONTROL};
        }}
        QPushButton[variant="secondary"]:hover {{
            background-color: {C_BG_CONTROL_HOVER};
            border-color: #525a75;
            color: #ffffff;
        }}

        QPushButton[variant="teal"] {{
            background-color: {C_ACCENT_TEAL};
            color: #ffffff;
            border: 1px solid #14b8a6;
        }}
        QPushButton[variant="teal"]:hover {{
            background-color: {C_ACCENT_TEAL_HOVER};
            border-color: #2dd4bf;
        }}
        QPushButton[variant="teal"]:pressed {{
            background-color: {C_ACCENT_TEAL_PRESSED};
        }}

        QPushButton[variant="amber"] {{
            background-color: {C_ACCENT_AMBER};
            color: #ffffff;
            border: 1px solid #ea580c;
        }}
        QPushButton[variant="amber"]:hover {{
            background-color: {C_ACCENT_AMBER_HOVER};
            border-color: #fb923c;
        }}
        QPushButton[variant="amber"]:pressed {{
            background-color: {C_ACCENT_AMBER_PRESSED};
        }}

        QPushButton[variant="amber-dark"] {{
            background-color: {C_ACCENT_AMBER_DARK};
            color: #ffffff;
            border: 1px solid #c2410c;
        }}
        QPushButton[variant="amber-dark"]:hover {{
            background-color: {C_ACCENT_AMBER_DARK_HOVER};
            border-color: #ea580c;
        }}
        QPushButton[variant="amber-dark"]:pressed {{
            background-color: {C_ACCENT_AMBER_DARK_PRESSED};
        }}

        QPushButton[variant="purple"] {{
            background-color: {C_ACCENT_PURPLE};
            color: #ffffff;
            border: 1px solid #8b5cf6;
        }}
        QPushButton[variant="purple"]:hover {{
            background-color: {C_ACCENT_PURPLE_HOVER};
            border-color: #a78bfa;
        }}
        QPushButton[variant="purple"]:pressed {{
            background-color: {C_ACCENT_PURPLE_PRESSED};
        }}

        QPushButton[variant="purple-dark"] {{
            background-color: {C_ACCENT_PURPLE_DARK};
            color: #ffffff;
            border: 1px solid #7c3aed;
        }}
        QPushButton[variant="purple-dark"]:hover {{
            background-color: {C_ACCENT_PURPLE_DARK_HOVER};
            border-color: #8b5cf6;
        }}
        QPushButton[variant="purple-dark"]:pressed {{
            background-color: {C_ACCENT_PURPLE_DARK_PRESSED};
        }}

        QPushButton[variant="success"] {{
            background-color: {C_ACCENT_GREEN};
            color: #ffffff;
            border: 1px solid #22c55e;
        }}
        QPushButton[variant="success"]:hover {{
            background-color: {C_ACCENT_GREEN_HOVER};
            border-color: #4ade80;
        }}
        QPushButton[variant="success"]:pressed {{
            background-color: {C_ACCENT_GREEN_PRESSED};
        }}

        QPushButton[variant="danger"] {{
            background-color: {C_ACCENT_RED};
            color: #ffffff;
            border: 1px solid #ef4444;
        }}
        QPushButton[variant="danger"]:hover {{
            background-color: {C_ACCENT_RED_HOVER};
            border-color: #f87171;
        }}
        QPushButton[variant="danger"]:pressed {{
            background-color: {C_ACCENT_RED_PRESSED};
        }}

        QPushButton[variant="danger-ghost"] {{
            background-color: #251b20;
            color: #fca5a5;
            border: 1px solid #4c2930;
        }}
        QPushButton[variant="danger-ghost"]:hover {{
            background-color: {C_ACCENT_RED};
            color: #ffffff;
            border-color: #ef4444;
        }}

        QPushButton[variant="ghost"] {{
            background-color: transparent;
            color: {C_TEXT_SECONDARY};
            border: 1px solid {C_BORDER_CARD};
        }}
        QPushButton[variant="ghost"]:hover {{
            background-color: {C_BG_CONTROL};
            color: #ffffff;
            border-color: {C_BORDER_CONTROL};
        }}

        QPushButton[variant="icon"] {{
            background-color: {C_BG_CONTROL};
            color: #cbd5e1;
            border: 1px solid {C_BORDER_CONTROL};
            border-radius: 5px;
            padding: 0;
        }}
        QPushButton[variant="icon"]:hover {{
            background-color: {C_BG_CONTROL_HOVER};
            border-color: #5b6480;
            color: #ffffff;
        }}

        QPushButton[variant="icon-success"] {{
            background-color: {C_ACCENT_GREEN};
            color: #ffffff;
            border: 1px solid #22c55e;
            border-radius: 5px;
            padding: 0;
        }}
        QPushButton[variant="icon-success"]:hover {{
            background-color: {C_ACCENT_GREEN_HOVER};
            border-color: #4ade80;
        }}
        QPushButton[variant="icon-success"]:disabled {{
            background-color: #1b1d26;
            color: #4f566b;
            border-color: #2c3142;
        }}

        QPushButton[variant="icon-danger"] {{
            background-color: #2b2026;
            color: #fca5a5;
            border: 1px solid #593239;
            border-radius: 5px;
            padding: 0;
        }}
        QPushButton[variant="icon-danger"]:hover {{
            background-color: {C_ACCENT_RED};
            color: #ffffff;
            border-color: #ef4444;
        }}
        QPushButton[variant="icon-danger"]:disabled {{
            background-color: #1b1d26;
            color: #4f566b;
            border-color: #2c3142;
        }}

        QPushButton[variant="toggle"] {{
            background-color: {C_BG_INPUT};
            color: #cbd5e1;
            border: 1px solid {C_BORDER_INPUT};
            border-radius: 5px;
            padding: 0;
            font-size: 11px;
            font-weight: 700;
        }}
        QPushButton[variant="toggle"]:hover {{
            background-color: {C_BG_CONTROL};
            border-color: #4f5a78;
            color: #ffffff;
        }}
        QPushButton[variant="toggle"]:checked {{
            background-color: {C_ACCENT_BLUE};
            border-color: #60a5fa;
            color: #ffffff;
        }}

        QPushButton[variant="chip"] {{
            background-color: #242736;
            color: #e2e8f0;
            border: 1px solid #353950;
            border-radius: 4px;
            padding: 1px 4px;
            font-size: 11px;
            font-weight: 600;
        }}
        QPushButton[variant="chip"]:hover {{
            background-color: #342952;
            border-color: #8b5cf6;
            color: #ffffff;
        }}
        QPushButton[variant="chip"]:pressed {{
            background-color: {C_ACCENT_PURPLE};
            border-color: #a78bfa;
            color: #ffffff;
        }}

        QPushButton[variant="save-main"] {{
            background-color: {C_ACCENT_BLUE};
            color: #ffffff;
            border: 1px solid #3b82f6;
            border-radius: 5px;
            font-size: 11px;
            font-weight: 600;
            padding: 2px 5px;
        }}
        QPushButton[variant="save-main"]:hover {{
            background-color: {C_ACCENT_BLUE_HOVER};
            border-color: #60a5fa;
        }}
        QPushButton[variant="save-main"]:pressed {{
            background-color: {C_ACCENT_BLUE_PRESSED};
        }}

        QPushButton[variant="export-img"] {{
            background-color: #162b22;
            color: #86efac;
            border: 1px solid #1f5c3a;
            border-radius: 5px;
            font-size: 11px;
            font-weight: 600;
            padding: 2px 5px;
        }}
        QPushButton[variant="export-img"]:hover {{
            background-color: {C_ACCENT_GREEN};
            color: #ffffff;
            border-color: #22c55e;
        }}

        QPushButton[variant="export-psd"] {{
            background-color: #251b3d;
            color: #d8b4fe;
            border: 1px solid #553294;
            border-radius: 5px;
            font-size: 11px;
            font-weight: 600;
            padding: 2px 5px;
        }}
        QPushButton[variant="export-psd"]:hover {{
            background-color: {C_ACCENT_PURPLE};
            color: #ffffff;
            border-color: #8b5cf6;
        }}

        /* Spinboxes with crisp SVG up/down arrows anchored cleanly on the right side */
        QSpinBox, QDoubleSpinBox {{
            background-color: {C_BG_INPUT};
            color: #f8fafc;
            border: 1px solid {C_BORDER_INPUT};
            border-radius: 5px;
            padding: 0px 2px 0px 3px;
            font-size: 11px;
            font-weight: 600;
        }}
        QSpinBox:focus, QDoubleSpinBox:focus {{
            border: 1px solid {C_ACCENT_BLUE_HOVER};
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 13px;
            border: none;
            border-left: 1px solid #262a38;
            border-top-right-radius: 4px;
            background-color: #1c1f29;
        }}
        QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover {{
            background-color: #292d3d;
        }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 13px;
            border: none;
            border-left: 1px solid #262a38;
            border-bottom-right-radius: 4px;
            background-color: #1c1f29;
        }}
        QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
            background-color: #292d3d;
        }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
            image: url("{up_url}");
            width: 9px;
            height: 6px;
        }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
            image: url("{down_url}");
            width: 9px;
            height: 6px;
        }}
        QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled {{
            image: url("{up_dis_url}");
        }}
        QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {{
            image: url("{down_dis_url}");
        }}

        /* Combo boxes */
        QComboBox {{
            background-color: {C_BG_INPUT};
            color: #f8fafc;
            border: 1px solid {C_BORDER_INPUT};
            border-radius: 5px;
            padding: 2px 6px 2px 18px;
            font-size: 11px;
            font-weight: 600;
        }}
        QComboBox:hover {{
            border-color: #4b5470;
        }}
        QComboBox:focus {{
            border: 1px solid {C_ACCENT_BLUE_HOVER};
        }}
        QComboBox::drop-down {{
            subcontrol-origin: border;
            subcontrol-position: center left;
            width: 17px;
            border: none;
            border-top-left-radius: 4px;
            border-bottom-left-radius: 4px;
            background-color: transparent;
        }}
        QComboBox::down-arrow {{
            image: url("{combo_down_url}");
            width: 10px;
            height: 7px;
        }}
        QComboBox QAbstractItemView {{
            background-color: {C_BG_CARD};
            color: {C_TEXT_PRIMARY};
            border: 1px solid {C_BORDER_CONTROL};
            selection-background-color: {C_ACCENT_BLUE};
            selection-color: #ffffff;
            outline: 0;
            padding: 3px;
        }}

        /* Checkboxes & RadioButtons */
        QCheckBox, QRadioButton {{
            spacing: 5px;
            color: #e2e8f0;
            font-size: 11px;
            font-weight: 600;
        }}
        QCheckBox::indicator {{
            width: 14px;
            height: 14px;
            border: 1px solid #4a526b;
            border-radius: 4px;
            background-color: {C_BG_INPUT};
        }}
        QCheckBox::indicator:hover {{
            border-color: {C_ACCENT_BLUE_HOVER};
        }}
        QCheckBox::indicator:checked {{
            background-color: {C_ACCENT_BLUE};
            border-color: {C_ACCENT_BLUE_HOVER};
            image: url("{check_url}");
        }}
        QRadioButton::indicator {{
            width: 14px;
            height: 14px;
            border: 1px solid #4a526b;
            border-radius: 7px;
            background-color: {C_BG_INPUT};
        }}
        QRadioButton::indicator:hover {{
            border-color: {C_ACCENT_BLUE_HOVER};
        }}
        QRadioButton::indicator:checked {{
            width: 14px;
            height: 14px;
            border: 1.5px solid #60a5fa;
            border-radius: 7px;
            background-color: qradialgradient(cx:0.5, cy:0.5, radius:0.45, fx:0.5, fy:0.5,
                stop:0 #60a5fa, stop:0.55 #3b82f6, stop:0.6 {C_BG_INPUT}, stop:1 {C_BG_INPUT});
        }}

        /* Text inputs & list widget */
        QLineEdit, QTextEdit, QPlainTextEdit {{
            background-color: {C_BG_INPUT};
            color: #f8fafc;
            border: 1px solid {C_BORDER_INPUT};
            border-radius: 5px;
            padding: 3px 7px;
            font-size: 11px;
            font-weight: 600;
            selection-background-color: {C_ACCENT_BLUE};
            selection-color: #ffffff;
        }}
        QLineEdit {{
            min-height: 20px;
            padding: 2px 7px;
        }}
        QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
            border: 1px solid {C_ACCENT_BLUE_HOVER};
        }}
        QListWidget {{
            background-color: {C_BG_INPUT};
            border: 1px solid {C_BORDER_CARD};
            border-radius: 6px;
            padding: 4px;
            color: {C_TEXT_PRIMARY};
            font-size: 11px;
            outline: 0;
        }}
        QListWidget::item {{
            padding: 6px 8px;
            border-radius: 4px;
            margin-bottom: 2px;
        }}
        QListWidget::item:hover:!selected {{
            background-color: #1f222e;
        }}
        QListWidget::item:selected {{
            background-color: {C_ACCENT_BLUE};
            color: #ffffff;
        }}

        /* Canvas & splitters */
        QGraphicsView {{
            background-color: {C_BG_CANVAS};
            border: 1px solid {C_BORDER_CARD};
            border-radius: 6px;
        }}
        QSplitter::handle {{
            background-color: #222532;
        }}
        QSplitter::handle:horizontal {{
            width: 3px;
        }}
        QSplitter::handle:hover {{
            background-color: #3b82f6;
        }}

        /* Status bar */
        QStatusBar {{
            background-color: #121319;
            color: {C_TEXT_SECONDARY};
            font-size: 11px;
            border-top: 1px solid {C_BORDER_CARD};
            padding: 2px 6px;
        }}

        /* Sleek scrollbars */
        QScrollBar:vertical {{
            border: none;
            background: transparent;
            width: 7px;
            margin: 2px 1px 2px 1px;
        }}
        QScrollBar::handle:vertical {{
            background: #363c50;
            min-height: 24px;
            border-radius: 3px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: #525b78;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
        }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: none;
        }}
        QScrollBar:horizontal {{
            border: none;
            background: transparent;
            height: 7px;
            margin: 1px 2px 1px 2px;
        }}
        QScrollBar::handle:horizontal {{
            background: #363c50;
            min-width: 24px;
            border-radius: 3px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: #525b78;
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            width: 0px;
        }}

        /* Menus, tooltips, message boxes */
        QToolTip {{
            background-color: #1e2029;
            color: {C_TEXT_PRIMARY};
            border: 1px solid #3d4359;
            padding: 5px 8px;
            font-size: 11px;
        }}
        QMenu {{
            background-color: #1e2029;
            color: {C_TEXT_PRIMARY};
            border: 1px solid #3a4054;
            padding: 4px;
        }}
        QMenu::item {{
            padding: 5px 14px;
            border-radius: 4px;
        }}
        QMenu::item:selected {{
            background-color: {C_ACCENT_BLUE};
            color: #ffffff;
        }}
        QMessageBox {{
            background-color: {C_BG_WINDOW};
            color: {C_TEXT_PRIMARY};
        }}
        QMessageBox QLabel {{
            color: {C_TEXT_PRIMARY};
        }}
    """


def apply_app_theme(app: QApplication):
    """Apply the unified Studio Dark theme, font, palette, and Western digit locale to QApplication."""
    if app is None:
        return
    QLocale.setDefault(QLocale(QLocale.English, QLocale.UnitedStates))
    avail_fams = set(QFontDatabase().families())
    if PRIMARY_FONT_FAMILY in avail_fams:
        chosen_fam = PRIMARY_FONT_FAMILY
    elif sys.platform == "win32":
        chosen_fam = "Segoe UI" if "Segoe UI" in avail_fams else ("Tahoma" if "Tahoma" in avail_fams else PRIMARY_FONT_FAMILY)
    elif sys.platform == "darwin":
        chosen_fam = next(
            (f for f in ("SF Arabic", "Geeza Pro", "Helvetica Neue", "Arial") if f in avail_fams),
            PRIMARY_FONT_FAMILY,
        )
    else:
        chosen_fam = "DejaVu Sans" if "DejaVu Sans" in avail_fams else PRIMARY_FONT_FAMILY
    ui_font = QFont(chosen_fam)
    ui_font.setPixelSize(11)
    app.setFont(ui_font)
    app.setStyle("Fusion")

    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(C_BG_WINDOW))
    pal.setColor(QPalette.WindowText, QColor(C_TEXT_PRIMARY))
    pal.setColor(QPalette.Base, QColor(C_BG_INPUT))
    pal.setColor(QPalette.AlternateBase, QColor(C_BG_CARD))
    pal.setColor(QPalette.ToolTipBase, QColor(C_BG_CARD))
    pal.setColor(QPalette.ToolTipText, QColor(C_TEXT_PRIMARY))
    pal.setColor(QPalette.Text, QColor(C_TEXT_PRIMARY))
    pal.setColor(QPalette.Button, QColor(C_BG_CONTROL))
    pal.setColor(QPalette.ButtonText, QColor(C_TEXT_PRIMARY))
    pal.setColor(QPalette.BrightText, QColor("#ffffff"))
    pal.setColor(QPalette.Link, QColor(C_ACCENT_BLUE_HOVER))
    pal.setColor(QPalette.Highlight, QColor(C_ACCENT_BLUE))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(C_TEXT_MUTED))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(C_TEXT_MUTED))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(C_TEXT_MUTED))
    app.setPalette(pal)

    app.setStyleSheet(build_master_qss())
    if not app.property("_rtl_btn_filter_installed"):
        app._rtl_btn_filter = _GlobalRTLFixFilter(app)
        app.installEventFilter(app._rtl_btn_filter)
        app.setProperty("_rtl_btn_filter_installed", True)
    app.setProperty("_mutarris_theme_applied", True)
    sync_recent_colors_to_qcolordialog()


# ---------------------------------------------------------------------------
# Persistent Recent Colors & Fast Quick Color Picker (synced to QColorDialog)
# ---------------------------------------------------------------------------
RECENT_COLORS_PATH = os.path.join(APP_CONFIG_DIR, "recent_colors.json")
MAX_RECENT_COLORS = 16
DEFAULT_RECENT_COLORS = [
    "#000000", "#ffffff", "#dc2626", "#2563eb",
    "#16a34a", "#f59e0b", "#7c3aed", "#6b7280",
]
QUICK_PALETTE_COLORS = [
    ("#000000", "أسود"), ("#1f2937", "فحمي"), ("#4b5563", "رمادي غامق"), ("#9ca3af", "رمادي"),
    ("#d1d5db", "رمادي فاتح"), ("#f3f4f6", "أبيض مائل"), ("#ffffff", "أبيض"), ("#dc2626", "أحمر"),
    ("#ef4444", "أحمر فاتح"), ("#ea580c", "برتقالي"), ("#f59e0b", "ذهبي"), ("#fef08a", "أصفر فاتح"),
    ("#16a34a", "أخضر"), ("#0284c7", "سماوي"), ("#2563eb", "أزرق"), ("#7c3aed", "بنفسجي"),
]

_RECENT_COLORS_CACHE = None
_RECENT_COLORS_LISTENERS = []


def _normalize_hex_color(color):
    if isinstance(color, QColor):
        return color.name().lower() if color.isValid() else None
    if isinstance(color, str):
        qc = QColor(color.strip())
        return qc.name().lower() if qc.isValid() else None
    return None


def register_recent_colors_listener(callback):
    """Register a callable to be notified whenever recent colors change."""
    if callable(callback) and callback not in _RECENT_COLORS_LISTENERS:
        _RECENT_COLORS_LISTENERS.append(callback)


def load_recent_colors(max_count: int = MAX_RECENT_COLORS):
    """Load persisted recent colors (most-recent-first), falling back to defaults."""
    global _RECENT_COLORS_CACHE
    if _RECENT_COLORS_CACHE is None:
        loaded = []
        if os.path.exists(RECENT_COLORS_PATH):
            try:
                with open(RECENT_COLORS_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    for item in raw:
                        hx = _normalize_hex_color(item)
                        if hx and hx not in loaded:
                            loaded.append(hx)
            except Exception:
                pass
        if not loaded:
            loaded = list(DEFAULT_RECENT_COLORS)
        _RECENT_COLORS_CACHE = loaded[:MAX_RECENT_COLORS]
    return list(_RECENT_COLORS_CACHE[:max_count])


def sync_recent_colors_to_qcolordialog():
    """Populate Qt's QColorDialog custom color slots with the user's recent colors."""
    try:
        recents = load_recent_colors(MAX_RECENT_COLORS)
        slot_count = QColorDialog.customCount()
        for idx, hx in enumerate(recents):
            if idx >= slot_count:
                break
            qc = QColor(hx)
            if qc.isValid():
                QColorDialog.setCustomColor(idx, qc)
    except Exception:
        pass


def record_recent_color(color, max_count: int = MAX_RECENT_COLORS):
    """Add/move a color to the front of recent colors, persist, sync QColorDialog, and notify listeners."""
    global _RECENT_COLORS_CACHE
    hx = _normalize_hex_color(color)
    if not hx:
        return load_recent_colors(max_count)
    cur = load_recent_colors(MAX_RECENT_COLORS)
    cur = [c for c in cur if c != hx]
    cur.insert(0, hx)
    cur = cur[:MAX_RECENT_COLORS]
    _RECENT_COLORS_CACHE = cur
    try:
        os.makedirs(os.path.dirname(RECENT_COLORS_PATH), exist_ok=True)
        tmp_p = RECENT_COLORS_PATH + ".tmp"
        with open(tmp_p, "w", encoding="utf-8") as f:
            json.dump(cur, f, ensure_ascii=False, indent=2)
        os.replace(tmp_p, RECENT_COLORS_PATH)
    except Exception:
        pass
    sync_recent_colors_to_qcolordialog()
    for cb in list(_RECENT_COLORS_LISTENERS):
        try:
            cb()
        except RuntimeError:
            try:
                _RECENT_COLORS_LISTENERS.remove(cb)
            except ValueError:
                pass
        except Exception:
            pass
    return list(cur[:max_count])


def open_color_dialog_with_recents(initial_color, parent=None, title: str = "اختر لونًا") -> QColor:
    """Open Qt's full color dialog pre-populated with recent colors in its Custom Colors slots."""
    sync_recent_colors_to_qcolordialog()
    init_qc = initial_color if isinstance(initial_color, QColor) and initial_color.isValid() else QColor("#000000")
    col = QColorDialog.getColor(init_qc, parent, title, QColorDialog.DontUseNativeDialog)
    if col.isValid():
        record_recent_color(col)
    return col


QUICK_GRADIENT_PRESETS = [
    ([{"pos": 0.0, "color": "#dc2626"}, {"pos": 0.5, "color": "#f97316"}, {"pos": 1.0, "color": "#fde047"}], 90, "ناري"),
    ([{"pos": 0.0, "color": "#1d4ed8"}, {"pos": 0.5, "color": "#38bdf8"}, {"pos": 1.0, "color": "#e0f2fe"}], 90, "جليدي"),
    ([{"pos": 0.0, "color": "#92400e"}, {"pos": 0.48, "color": "#facc15"}, {"pos": 1.0, "color": "#fef9c3"}], 90, "ذهبي"),
    ([{"pos": 0.0, "color": "#7c3aed"}, {"pos": 0.5, "color": "#ec4899"}, {"pos": 1.0, "color": "#fb923c"}], 45, "غروب"),
    ([{"pos": 0.0, "color": "#0f172a"}, {"pos": 0.5, "color": "#475569"}, {"pos": 1.0, "color": "#cbd5e1"}], 90, "معدني"),
    ([{"pos": 0.0, "color": "#065f46"}, {"pos": 0.5, "color": "#10b981"}, {"pos": 1.0, "color": "#a7f3d0"}], 90, "زمردي"),
]


def _interp_hex_color(c1_hex: str, c2_hex: str, t: float) -> str:
    a = QColor(c1_hex)
    b = QColor(c2_hex)
    if not a.isValid():
        a = QColor("#ef4444")
    if not b.isValid():
        b = QColor("#facc15")
    t = max(0.0, min(1.0, float(t)))
    r = int(round(a.red() + (b.red() - a.red()) * t))
    g = int(round(a.green() + (b.green() - a.green()) * t))
    bl = int(round(a.blue() + (b.blue() - a.blue()) * t))
    return QColor(r, g, bl).name().lower()


class _GradientPreviewBar(QWidget):
    """شريط معاينة وتفاعل حيّ للتدرّج الخطي أو الدائري متعدد الألوان مع سحب نقاط الألوان وإضافتها."""
    stopSelected = pyqtSignal(int)
    stopMoved = pyqtSignal(int, float)
    stopAdded = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(42)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("اسحب أي مؤشر لتغيير موضع اللون وقوّته، أو انقر في الشريط السفلي لإضافة لون جديد")
        self._grad = {
            "type": "linear",
            "stops": [{"pos": 0.0, "color": "#ef4444"}, {"pos": 1.0, "color": "#facc15"}],
            "color1": "#ef4444",
            "color2": "#facc15",
            "angle": 90.0,
            "radius": 55.0,
        }
        self._active_idx = 0
        self._dragging_idx = None

    def _bar_rect(self) -> QRectF:
        return QRectF(7.0, 2.0, max(20.0, self.width() - 14.0), 22.0)

    def set_gradient(self, grad_dict, active_idx: int = None):
        norm = normalize_fill_gradient(grad_dict)
        if norm is not None:
            self._grad = norm
            if active_idx is not None:
                self._active_idx = max(0, min(len(norm["stops"]) - 1, int(active_idx)))
            self.update()

    def set_active_index(self, idx: int):
        stops = self._grad.get("stops", [])
        if stops:
            self._active_idx = max(0, min(len(stops) - 1, int(idx)))
            self.update()

    def _hit_stop(self, pos: QPointF):
        r = self._bar_rect()
        stops = self._grad.get("stops", [])
        best_i, best_d = None, 10.0
        for i, st in enumerate(stops):
            sx = r.left() + float(st["pos"]) * r.width()
            d = abs(pos.x() - sx)
            if d < best_d:
                best_d = d
                best_i = i
        return best_i

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = QPointF(event.pos())
            hit = self._hit_stop(pos)
            if hit is not None:
                self._active_idx = hit
                self._dragging_idx = hit
                self.stopSelected.emit(hit)
                self.update()
                event.accept()
                return
            if pos.y() >= 20.0:
                r = self._bar_rect()
                frac = max(0.0, min(1.0, (pos.x() - r.left()) / max(1.0, r.width())))
                self.stopAdded.emit(round(frac, 3))
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging_idx is not None:
            r = self._bar_rect()
            frac = max(0.0, min(1.0, (event.pos().x() - r.left()) / max(1.0, r.width())))
            self.stopMoved.emit(self._dragging_idx, round(frac, 3))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging_idx is not None:
            self._dragging_idx = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = self._bar_rect()
        stops = self._grad.get("stops", [])
        if self._grad["type"] == "radial":
            center = r.center()
            rad_f = max(0.15, min(1.5, float(self._grad.get("radius", 55.0)) / 100.0))
            rad = max(r.width(), r.height()) * rad_f
            brush = QRadialGradient(center, rad)
        else:
            ang = math.radians(float(self._grad.get("angle", 90.0)))
            cx, cy = r.center().x(), r.center().y()
            dx = math.cos(ang) * (r.width() * 0.5)
            dy = math.sin(ang) * (r.height() * 0.5)
            brush = QLinearGradient(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
        for st in stops:
            brush.setColorAt(max(0.0, min(1.0, float(st["pos"]))), QColor(st["color"]))
        p.setBrush(brush)
        p.setPen(QColor("#58607a"))
        p.drawRoundedRect(r, 5.0, 5.0)

        track_y = 33.0
        p.setPen(QPen(QColor("#334155"), 2.0))
        p.drawLine(QPointF(r.left(), track_y), QPointF(r.right(), track_y))

        for i, st in enumerate(stops):
            sx = r.left() + float(st["pos"]) * r.width()
            is_act = (i == self._active_idx)
            tri = QPolygonF([
                QPointF(sx, 24.5),
                QPointF(sx - (6.0 if is_act else 4.8), 32.0),
                QPointF(sx + (6.0 if is_act else 4.8), 32.0),
            ])
            p.setBrush(QColor(st["color"]))
            p.setPen(QPen(QColor("#fde047") if is_act else QColor("#cbd5e1"), 1.8 if is_act else 1.1))
            p.drawPolygon(tri)
            dot_r = QRectF(sx - (5.5 if is_act else 4.2), 30.5, 11.0 if is_act else 8.4, 9.0 if is_act else 7.4)
            p.drawRoundedRect(dot_r, 2.5, 2.5)
        p.end()


class _InlineHSVColorPicker(QWidget):
    """مختار ألوان متقدم مدمج داخل نفس النافذة (مربع التشبع/السطوع + شريط تدرّج الألوان)."""
    colorChanged = pyqtSignal(QColor)

    def __init__(self, initial_color=None, parent=None):
        super().__init__(parent)
        self._hue = 0.0
        self._sat = 1.0
        self._val = 1.0
        self._sv_h = 94
        self._pad = 6
        self._gap = 6
        self._hue_h = 14
        self._dragging = None
        total_h = self._pad * 2 + self._sv_h + self._gap + self._hue_h
        self.setMinimumSize(208, total_h)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(total_h)
        self.setCursor(Qt.CrossCursor)
        if isinstance(initial_color, QColor) and initial_color.isValid():
            self.set_color(initial_color)

    def _sv_rect(self):
        p = float(self._pad)
        return QRectF(p, p, max(10.0, self.width() - 2.0 * p), float(self._sv_h))

    def _hue_rect(self):
        p = float(self._pad)
        return QRectF(p, p + float(self._sv_h + self._gap), max(10.0, self.width() - 2.0 * p), float(self._hue_h))

    def current_color(self) -> QColor:
        return QColor.fromHsvF(max(0.0, min(0.9999, self._hue)), max(0.0, min(1.0, self._sat)), max(0.0, min(1.0, self._val)))

    def set_color(self, qc: QColor):
        if not isinstance(qc, QColor) or not qc.isValid():
            return
        h, s, v, _ = qc.getHsvF()
        if h >= 0.0:
            self._hue = float(h)
        self._sat = max(0.0, min(1.0, float(s)))
        self._val = max(0.0, min(1.0, float(v)))
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        # مربع التشبع × السطوع
        sv = self._sv_rect()
        base_hue_col = QColor.fromHsvF(max(0.0, min(0.9999, self._hue)), 1.0, 1.0)
        g_sat = QLinearGradient(sv.left(), sv.top(), sv.right(), sv.top())
        g_sat.setColorAt(0.0, QColor("#ffffff"))
        g_sat.setColorAt(1.0, base_hue_col)
        p.setPen(QPen(QColor("#3c4257"), 1.0))
        p.setBrush(g_sat)
        p.drawRoundedRect(sv, 4.0, 4.0)

        g_val = QLinearGradient(sv.left(), sv.top(), sv.left(), sv.bottom())
        g_val.setColorAt(0.0, QColor(0, 0, 0, 0))
        g_val.setColorAt(1.0, QColor(0, 0, 0, 255))
        p.setBrush(g_val)
        p.drawRoundedRect(sv, 4.0, 4.0)

        # مؤشر اللون الحالي داخل المربع
        ix = sv.left() + self._sat * sv.width()
        iy = sv.top() + (1.0 - self._val) * sv.height()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#000000"), 2.4))
        p.drawEllipse(QPointF(ix, iy), 5.5, 5.5)
        p.setPen(QPen(QColor("#ffffff"), 1.4))
        p.drawEllipse(QPointF(ix, iy), 5.5, 5.5)

        # شريط الطيف (Hue)
        hr = self._hue_rect()
        g_hue = QLinearGradient(hr.left(), hr.top(), hr.right(), hr.top())
        for step in range(7):
            frac = step / 6.0
            g_hue.setColorAt(frac, QColor.fromHsvF(min(0.9999, frac), 1.0, 1.0))
        p.setPen(QPen(QColor("#3c4257"), 1.0))
        p.setBrush(g_hue)
        p.drawRoundedRect(hr, 4.0, 4.0)

        hx = hr.left() + self._hue * hr.width()
        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(QColor("#111827"), 1.2))
        p.drawRoundedRect(QRectF(hx - 3.0, hr.top() - 1.5, 6.0, hr.height() + 3.0), 2.5, 2.5)
        p.end()

    def _update_from_pos(self, pos):
        if self._dragging == "sv":
            sv = self._sv_rect()
            self._sat = max(0.0, min(1.0, (pos.x() - sv.left()) / max(1.0, sv.width())))
            self._val = max(0.0, min(1.0, 1.0 - (pos.y() - sv.top()) / max(1.0, sv.height())))
            self.update()
            self.colorChanged.emit(self.current_color())
        elif self._dragging == "hue":
            hr = self._hue_rect()
            self._hue = max(0.0, min(0.9999, (pos.x() - hr.left()) / max(1.0, hr.width())))
            if self._sat < 0.05:
                self._sat = 0.85
            if self._val < 0.05:
                self._val = 0.90
            self.update()
            self.colorChanged.emit(self.current_color())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.pos()
            if self._hue_rect().adjusted(0, -3, 0, 3).contains(pos):
                self._dragging = "hue"
            else:
                self._dragging = "sv"
            self._update_from_pos(pos)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._update_from_pos(event.pos())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging:
            self._dragging = None
            event.accept()
            return
        super().mouseReleaseEvent(event)


_ACTIVE_EYEDROPPER_OVERLAY = None


def _grab_screen_for_eyedropper(parent=None):
    """Capture the active screen (handling HiDPI & X11 virtual desktop quirks) with window fallback."""
    cur_pos = QCursor.pos()
    scr = QApplication.screenAt(cur_pos)
    if scr is None and parent is not None:
        try:
            top = parent.window()
            if top is not None and top.windowHandle() is not None:
                scr = top.windowHandle().screen()
        except Exception:
            scr = None
    if scr is None:
        scr = QApplication.primaryScreen()

    if scr is not None:
        geo = scr.geometry()
        try:
            pm = scr.grabWindow(0)
            if pm is not None and not pm.isNull() and pm.width() > 0 and pm.height() > 0:
                dpr = float(pm.devicePixelRatio() or 1.0)
                pm_w_log = int(round(pm.width() / dpr))
                pm_h_log = int(round(pm.height() / dpr))
                if pm_w_log > geo.width() + 4 or pm_h_log > geo.height() + 4:
                    v_geo = scr.virtualGeometry()
                    cx = max(0, int(round((geo.x() - v_geo.x()) * dpr)))
                    cy = max(0, int(round((geo.y() - v_geo.y()) * dpr)))
                    cw = min(pm.width() - cx, int(round(geo.width() * dpr)))
                    ch = min(pm.height() - cy, int(round(geo.height() * dpr)))
                    if cw > 0 and ch > 0:
                        pm = pm.copy(cx, cy, cw, ch)
                        pm.setDevicePixelRatio(dpr)
                return pm, geo
        except Exception:
            pass

    if parent is not None:
        try:
            top = parent.window()
            if top is not None and top.isVisible():
                pm = top.grab()
                if pm is not None and not pm.isNull() and pm.width() > 0 and pm.height() > 0:
                    return pm, top.geometry()
        except Exception:
            pass
    return None, QRect()


class _ScreenEyedropperOverlay(QDialog):
    """
    لاقطة ألوان شاملة بملء الشاشة مع عدسة مكبّرة شبكية (11×11 بكسل):
    - تعمل فوق النافذة الرئيسية أو فوق أي نافذة حوارية منبثقة (QDialog).
    - النقر الأيسر (أو Enter) يلتقط اللون، والأسهم تحرّك المؤشر بكسلًا واحدًا بدقة، والنقر الأيمن أو Esc يُلغي.
    """

    colorPicked = pyqtSignal(QColor)
    cancelled = pyqtSignal()

    def __init__(self, screenshot_pm: QPixmap, target_geo: QRect, parent=None):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setWindowModality(Qt.ApplicationModal)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self._pixmap = screenshot_pm
        self._image = screenshot_pm.toImage().convertToFormat(QImage.Format_RGB32)
        self._target_geo = QRect(target_geo)
        self._finished = False
        self.setGeometry(self._target_geo)
        local_init = QCursor.pos() - self._target_geo.topLeft()
        self._cursor_pos = QPoint(
            max(0, min(max(0, self._target_geo.width() - 1), local_init.x())),
            max(0, min(max(0, self._target_geo.height() - 1), local_init.y())),
        )

    def _map_local_to_img_xy(self, pos: QPoint):
        iw = max(1, self._image.width())
        ih = max(1, self._image.height())
        ww = max(1, self.width())
        wh = max(1, self.height())
        ix = int(pos.x() * (iw / float(ww)))
        iy = int(pos.y() * (ih / float(wh)))
        return max(0, min(iw - 1, ix)), max(0, min(ih - 1, iy))

    def sample_color_at(self, pos: QPoint) -> QColor:
        if self._image.isNull():
            return QColor("#000000")
        ix, iy = self._map_local_to_img_xy(pos)
        return self._image.pixelColor(ix, iy)

    def _finish_pick(self, pos: QPoint):
        if self._finished:
            return
        self._finished = True
        col = self.sample_color_at(pos)
        self.close()
        if col.isValid():
            self.colorPicked.emit(col)
        else:
            self.cancelled.emit()

    def _finish_cancel(self):
        if self._finished:
            return
        self._finished = True
        self.close()
        self.cancelled.emit()

    def closeEvent(self, event):
        global _ACTIVE_EYEDROPPER_OVERLAY
        if _ACTIVE_EYEDROPPER_OVERLAY is self:
            _ACTIVE_EYEDROPPER_OVERLAY = None
        super().closeEvent(event)

    def mouseMoveEvent(self, event):
        self._cursor_pos = event.pos()
        self.update()
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._finish_pick(event.pos())
            event.accept()
            return
        if event.button() == Qt.RightButton:
            self._finish_cancel()
            event.accept()
            return
        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self._finish_cancel()
            event.accept()
            return
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._finish_pick(self._cursor_pos)
            event.accept()
            return
        deltas = {
            Qt.Key_Left: (-1, 0),
            Qt.Key_Right: (1, 0),
            Qt.Key_Up: (0, -1),
            Qt.Key_Down: (0, 1),
        }
        if key in deltas:
            dx, dy = deltas[key]
            nx = max(0, min(max(0, self.width() - 1), self._cursor_pos.x() + dx))
            ny = max(0, min(max(0, self.height() - 1), self._cursor_pos.y() + dy))
            self._cursor_pos = QPoint(nx, ny)
            try:
                QCursor.setPos(self.mapToGlobal(self._cursor_pos))
            except Exception:
                pass
            self.update()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        if not self._pixmap.isNull():
            painter.drawPixmap(self.rect(), self._pixmap)

        pos = self._cursor_pos
        ix, iy = self._map_local_to_img_xy(pos)
        center_col = self._image.pixelColor(ix, iy) if not self._image.isNull() else QColor("#000000")

        # عدسة مكبّرة شبكية 11×11 بكسل
        cells = 11
        half = cells // 2
        cell_sz = 11
        grid_sz = cells * cell_sz  # 121px
        pad = 7
        info_h = 44
        box_w = grid_sz + pad * 2
        box_h = grid_sz + pad * 2 + info_h

        lx = pos.x() + 22
        ly = pos.y() + 22
        if lx + box_w > self.width() - 8:
            lx = pos.x() - box_w - 22
        if ly + box_h > self.height() - 8:
            ly = pos.y() - box_h - 22
        lx = max(6, min(self.width() - box_w - 6, lx))
        ly = max(6, min(self.height() - box_h - 6, ly))

        painter.setRenderHint(QPainter.Antialiasing, True)
        card_r = QRectF(lx, ly, box_w, box_h)
        painter.setPen(QPen(QColor("#60a5fa"), 1.6))
        painter.setBrush(QBrush(QColor(18, 20, 29, 242)))
        painter.drawRoundedRect(card_r, 9.0, 9.0)

        gx0 = lx + pad
        gy0 = ly + pad
        painter.setRenderHint(QPainter.Antialiasing, False)
        iw = self._image.width()
        ih = self._image.height()
        for dy in range(-half, half + 1):
            sy = iy + dy
            ry = gy0 + (dy + half) * cell_sz
            for dx in range(-half, half + 1):
                sx = ix + dx
                rx = gx0 + (dx + half) * cell_sz
                if 0 <= sx < iw and 0 <= sy < ih:
                    pc = self._image.pixelColor(sx, sy)
                else:
                    pc = QColor("#11131a")
                painter.fillRect(rx, ry, cell_sz, cell_sz, pc)

        # شبكة خفيفة بين البكسلات
        painter.setPen(QPen(QColor(255, 255, 255, 32), 1))
        for i in range(cells + 1):
            painter.drawLine(gx0 + i * cell_sz, gy0, gx0 + i * cell_sz, gy0 + grid_sz)
            painter.drawLine(gx0, gy0 + i * cell_sz, gx0 + grid_sz, gy0 + i * cell_sz)

        # إبراز البكسل المركزي الملتقط بإطار مزدوج متباين
        cx0 = gx0 + half * cell_sz
        cy0 = gy0 + half * cell_sz
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#000000"), 2))
        painter.drawRect(cx0 - 1, cy0 - 1, cell_sz + 1, cell_sz + 1)
        painter.setPen(QPen(QColor("#ffffff"), 1))
        painter.drawRect(cx0, cy0, cell_sz - 1, cell_sz - 1)

        painter.setPen(QPen(QColor("#475569"), 1))
        painter.drawRect(gx0, gy0, grid_sz, grid_sz)

        # شريط معلومات اللون أسفل العدسة
        painter.setRenderHint(QPainter.Antialiasing, True)
        iy_bar = gy0 + grid_sz + 6
        sw_r = QRectF(gx0, iy_bar, 24, 24)
        painter.setPen(QPen(QColor("#94a3b8"), 1.0))
        painter.setBrush(QBrush(center_col))
        painter.drawRoundedRect(sw_r, 4.0, 4.0)

        hx_txt = center_col.name().upper()
        rgb_txt = f"{center_col.red()},{center_col.green()},{center_col.blue()}"
        f_hex = QFont("monospace", 9, QFont.Bold)
        painter.setFont(f_hex)
        painter.setPen(QColor("#f8fafc"))
        painter.drawText(QRectF(gx0 + 29, iy_bar - 1, grid_sz - 29, 14), Qt.AlignLeft | Qt.AlignVCenter, hx_txt)
        f_rgb = QFont("monospace", 8)
        painter.setFont(f_rgb)
        painter.setPen(QColor("#94a3b8"))
        painter.drawText(QRectF(gx0 + 29, iy_bar + 12, grid_sz - 29, 12), Qt.AlignLeft | Qt.AlignVCenter, f"RGB {rgb_txt}")

        f_hint = QFont(PRIMARY_FONT_FAMILY, 7)
        painter.setFont(f_hint)
        painter.setPen(QColor("#7c879e"))
        painter.drawText(
            QRectF(gx0, iy_bar + 25, grid_sz, 14),
            Qt.AlignCenter,
            "انقر للالتقاط • Esc للإلغاء",
        )
        painter.end()


def pick_screen_color(parent=None, on_picked=None, on_cancelled=None):
    """
    تشغيل لاقطة الألوان الشاملة فوق الشاشة مع عدسة مكبّرة وإرجاع اللون الملتقط عبر on_picked(QColor).
    """
    global _ACTIVE_EYEDROPPER_OVERLAY
    if _ACTIVE_EYEDROPPER_OVERLAY is not None:
        try:
            _ACTIVE_EYEDROPPER_OVERLAY.close()
        except Exception:
            pass
        _ACTIVE_EYEDROPPER_OVERLAY = None

    pm, geo = _grab_screen_for_eyedropper(parent=parent)
    if pm is None or pm.isNull() or geo.width() <= 0 or geo.height() <= 0:
        if callable(on_cancelled):
            on_cancelled()
        return None

    overlay = _ScreenEyedropperOverlay(pm, geo, parent=parent)
    _ACTIVE_EYEDROPPER_OVERLAY = overlay

    if callable(on_picked):
        overlay.colorPicked.connect(on_picked)
    if callable(on_cancelled):
        overlay.cancelled.connect(on_cancelled)

    overlay.show()
    overlay.raise_()
    overlay.activateWindow()
    overlay.setFocus()
    return overlay


class QuickColorPopup(QFrame):
    """
    نافذة اختيار اللون والتدرّج الموحّدة:
    - محرّك ألوان متقدم مدمج (مربع تشبع/سطوع + شريط طيف + كود لون + لاقطة ألوان من الشاشة + ألوان سريعة وآخر المستخدمة)
    - وعند allow_gradient=True: وضع «لون واحد» / «تدرّج خطي» / «تدرّج دائري» داخل نفس النافذة دون أي نوافذ إضافية.
    """

    def __init__(
        self,
        current_color,
        on_select,
        parent=None,
        title: str = "اختيار لون",
        dialog_title: str = "اختر لونًا",
        allow_gradient: bool = False,
        current_gradient=None,
        on_select_gradient=None,
        _initial_mode: str = None,
        _initial_active_stop: int = 1,
    ):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setObjectName("quickColorPopup")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        qc_init = QColor(current_color) if isinstance(current_color, (QColor, str)) else QColor("#000000")
        self._current_color = qc_init if qc_init.isValid() else QColor("#000000")
        self._on_select = on_select
        self._on_select_gradient = on_select_gradient
        self._allow_gradient = bool(allow_gradient and callable(on_select_gradient))
        self._dialog_parent = parent
        self._dialog_title = dialog_title or title
        self._title_text = title
        self._anchor_widget = None

        norm_g = normalize_fill_gradient(current_gradient)
        if norm_g is not None:
            import copy as _copy
            self._grad_state = _copy.deepcopy(norm_g)
        else:
            c1_def = self._current_color.name().lower() if self._current_color.lightness() > 30 else "#ef4444"
            c2_def = "#facc15" if c1_def != "#facc15" else "#ef4444"
            self._grad_state = {
                "type": "linear",
                "stops": [{"pos": 0.0, "color": c1_def}, {"pos": 1.0, "color": c2_def}],
                "color1": c1_def,
                "color2": c2_def,
                "angle": 90.0,
                "radius": 55.0,
            }
        self._active_stop_idx = max(0, min(len(self._grad_state["stops"]) - 1, int(_initial_active_stop) - 1 if _initial_active_stop in (1, 2) else 0))
        if _initial_mode in ("solid", "linear", "radial"):
            self._mode = _initial_mode
        elif self._allow_gradient and norm_g is not None:
            self._mode = norm_g["type"]
        else:
            self._mode = "solid"

        self.setFixedWidth(274)
        self.setStyleSheet(f"""
            #quickColorPopup {{
                background-color: #1a1c26;
                border: 1px solid #3c4257;
                border-radius: 8px;
            }}
            #quickColorPopup QLabel {{
                color: #9aa4b8;
                font-size: 10px;
                font-weight: 600;
            }}
            #quickColorPopup QLineEdit {{
                background-color: {C_BG_INPUT};
                color: #f8fafc;
                border: 1px solid {C_BORDER_INPUT};
                border-radius: 4px;
                padding: 2px 5px;
                font-family: monospace;
                font-size: 11px;
                font-weight: 600;
            }}
            #quickColorPopup QLineEdit:focus {{
                border-color: {C_ACCENT_BLUE_HOVER};
            }}
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(9, 8, 9, 9)
        root.setSpacing(6)
        root.setSizeConstraint(QLayout.SetFixedSize)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(4)
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("color: #e2e8f0; font-size: 11px; font-weight: 700;")
        lbl_t.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lbl_t.setFixedHeight(18)
        hdr.addWidget(lbl_t)
        hdr.addStretch()
        self._lbl_hex_cur = QLabel(self._current_color.name().upper())
        self._lbl_hex_cur.setStyleSheet("color: #7c879e; font-family: monospace; font-size: 10px;")
        self._lbl_hex_cur.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._lbl_hex_cur.setFixedHeight(18)
        hdr.addWidget(self._lbl_hex_cur)
        root.addLayout(hdr)

        self._mode_btns = {}
        self._grad_type_btns = {}
        if self._allow_gradient:
            mode_row = QHBoxLayout()
            mode_row.setContentsMargins(0, 0, 0, 1)
            mode_row.setSpacing(4)
            for m_key, m_label in [("solid", "لون واحد"), ("gradient", "تدرّج")]:
                mb = QPushButton(m_label)
                mb.setCheckable(True)
                mb.setFixedHeight(24)
                mb.setCursor(Qt.PointingHandCursor)
                mb.setStyleSheet("""
                    QPushButton {
                        background-color: #232736; color: #cbd5e1;
                        border: 1px solid #3a4158; border-radius: 5px;
                        padding: 0 8px; font-size: 11px; font-weight: 700;
                    }
                    QPushButton:hover { background-color: #2e3448; border-color: #60a5fa; }
                    QPushButton:checked { background-color: #1d4ed8; color: #ffffff; border-color: #93c5fd; }
                """)
                mb.clicked.connect(lambda _=False, k=m_key: self._set_mode(k))
                mode_row.addWidget(mb, 1)
                self._mode_btns[m_key] = mb
            root.addLayout(mode_row)

        # قسم التدرّج المدمج (خيار خطي / دائري داخل نفس التبويب)
        self._grad_section = QWidget(self)
        self._grad_section.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        grad_l = QVBoxLayout(self._grad_section)
        grad_l.setContentsMargins(0, 0, 0, 0)
        grad_l.setSpacing(5)
        if self._allow_gradient:
            gtype_row = QHBoxLayout()
            gtype_row.setContentsMargins(0, 0, 0, 0)
            gtype_row.setSpacing(4)
            gtype_row.addWidget(QLabel("النوع:"))
            for gt_key, gt_label in [("linear", "خطي"), ("radial", "دائري")]:
                gb = QPushButton(gt_label)
                gb.setCheckable(True)
                gb.setFixedHeight(22)
                gb.setCursor(Qt.PointingHandCursor)
                gb.setStyleSheet("""
                    QPushButton {
                        background-color: #232736; color: #cbd5e1;
                        border: 1px solid #3a4158; border-radius: 4px;
                        padding: 0 10px; font-size: 10px; font-weight: 700;
                    }
                    QPushButton:hover { background-color: #2e3448; border-color: #60a5fa; }
                    QPushButton:checked { background-color: #0369a1; color: #ffffff; border-color: #7dd3fc; }
                """)
                gb.clicked.connect(lambda _=False, k=gt_key: self._set_gradient_type(k))
                gtype_row.addWidget(gb, 1)
                self._grad_type_btns[gt_key] = gb
            grad_l.addLayout(gtype_row)

            self._grad_preview = _GradientPreviewBar()
            self._grad_preview.stopSelected.connect(self._select_stop_idx)
            self._grad_preview.stopMoved.connect(self._move_stop_pos)
            self._grad_preview.stopAdded.connect(self._add_stop_at_pos)
            grad_l.addWidget(self._grad_preview)

            stops_row = QHBoxLayout()
            stops_row.setContentsMargins(0, 0, 0, 0)
            stops_row.setSpacing(4)
            self._lbl_stop_info = QLabel("لون 1/2")
            self._lbl_stop_info.setStyleSheet("color: #e2e8f0; font-size: 10px; font-weight: 700;")
            self._stop_color_dot = QLabel()
            self._stop_color_dot.setFixedSize(16, 16)
            self._stop_color_dot.setStyleSheet("background-color: #ef4444; border: 1px solid #fde047; border-radius: 3px;")

            self._btn_add_stop = QPushButton("+")
            self._btn_add_stop.setFixedSize(26, 22)
            self._btn_add_stop.setToolTip("إضافة لون جديد للتدرّج (حتى 10 ألوان)")
            self._btn_add_stop.setCursor(Qt.PointingHandCursor)
            set_widget_variant(self._btn_add_stop, "secondary")
            self._btn_add_stop.clicked.connect(self._add_stop_midpoint)

            self._btn_del_stop = QPushButton("−")
            self._btn_del_stop.setFixedSize(26, 22)
            self._btn_del_stop.setToolTip("حذف اللون المحدّد")
            self._btn_del_stop.setCursor(Qt.PointingHandCursor)
            set_widget_variant(self._btn_del_stop, "secondary")
            self._btn_del_stop.clicked.connect(self._remove_active_stop)

            btn_swap = QPushButton("عكس")
            btn_swap.setFixedHeight(22)
            btn_swap.setFixedWidth(44)
            btn_swap.setToolTip("عكس ترتيب الألوان ومواضعها")
            set_widget_variant(btn_swap, "secondary")
            btn_swap.clicked.connect(self._swap_grad_stops)

            stops_row.addWidget(self._stop_color_dot)
            stops_row.addWidget(self._lbl_stop_info)
            stops_row.addStretch()
            stops_row.addWidget(self._btn_add_stop)
            stops_row.addWidget(self._btn_del_stop)
            stops_row.addWidget(btn_swap)
            grad_l.addLayout(stops_row)

            # موضع وقوة اللون المحدّد (0%–100%)
            pos_row = QHBoxLayout()
            pos_row.setContentsMargins(0, 0, 0, 0)
            pos_row.setSpacing(4)
            pos_row.addWidget(QLabel("الموضع:"))
            self._stop_pos_slider = QSlider(Qt.Horizontal)
            self._stop_pos_slider.setRange(0, 100)
            self._stop_pos_slider.setValue(0)
            self._stop_pos_spin = QSpinBox()
            self._stop_pos_spin.setRange(0, 100)
            self._stop_pos_spin.setSuffix("%")
            configure_spinbox(self._stop_pos_spin, min_w=54, height=22)
            self._stop_pos_slider.valueChanged.connect(self._on_stop_pos_control_changed)
            self._stop_pos_spin.valueChanged.connect(self._on_stop_pos_control_changed)
            pos_row.addWidget(self._stop_pos_slider, 1)
            pos_row.addWidget(self._stop_pos_spin)
            grad_l.addLayout(pos_row)

            # خاصية التدرّج الدائري: المدى / الانتشار
            self._radial_container = QWidget(self._grad_section)
            rad_l = QHBoxLayout(self._radial_container)
            rad_l.setContentsMargins(0, 0, 0, 0)
            rad_l.setSpacing(4)
            rad_l.addWidget(QLabel("المدى:"))
            self._radius_slider = QSlider(Qt.Horizontal)
            self._radius_slider.setRange(15, 150)
            self._radius_slider.setValue(int(round(self._grad_state.get("radius", 55.0))))
            self._radius_spin = QSpinBox()
            self._radius_spin.setRange(15, 150)
            self._radius_spin.setSuffix("%")
            self._radius_spin.setValue(int(round(self._grad_state.get("radius", 55.0))))
            configure_spinbox(self._radius_spin, min_w=58, height=22)
            self._radius_slider.valueChanged.connect(self._on_radius_changed)
            self._radius_spin.valueChanged.connect(self._on_radius_changed)
            rad_l.addWidget(self._radius_slider, 1)
            rad_l.addWidget(self._radius_spin)
            grad_l.addWidget(self._radial_container)

            self._angle_container = QWidget(self._grad_section)
            ang_l = QVBoxLayout(self._angle_container)
            ang_l.setContentsMargins(0, 0, 0, 0)
            ang_l.setSpacing(3)
            ang_top = QHBoxLayout()
            ang_top.setSpacing(4)
            ang_top.addWidget(QLabel("الزاوية:"))
            self._angle_slider = QSlider(Qt.Horizontal)
            self._angle_slider.setRange(0, 360)
            self._angle_slider.setValue(int(round(self._grad_state["angle"])))
            self._angle_spin = QSpinBox()
            self._angle_spin.setRange(0, 360)
            self._angle_spin.setSuffix("°")
            self._angle_spin.setValue(int(round(self._grad_state["angle"])))
            configure_spinbox(self._angle_spin, min_w=54, height=22)
            self._angle_slider.valueChanged.connect(self._on_angle_changed)
            self._angle_spin.valueChanged.connect(self._on_angle_changed)
            ang_top.addWidget(self._angle_slider, 1)
            ang_top.addWidget(self._angle_spin)
            ang_l.addLayout(ang_top)

            ang_presets = QHBoxLayout()
            ang_presets.setSpacing(3)
            for lbl_a, val_a in [("عمودي 90°", 90), ("أفقي 0°", 0), ("مائل 45°", 45), ("مائل 135°", 135)]:
                ba = QPushButton(lbl_a)
                ba.setFixedHeight(20)
                ba.setStyleSheet(
                    "QPushButton { background:#232736; color:#cbd5e1; border:1px solid #3a4158; "
                    "border-radius:4px; padding:0 3px; font-size:9px; }"
                    "QPushButton:hover { border-color:#93c5fd; color:#fff; }"
                )
                ba.clicked.connect(lambda _=False, v=val_a: self._on_angle_changed(v))
                ang_presets.addWidget(ba, 1)
            ang_l.addLayout(ang_presets)
            grad_l.addWidget(self._angle_container)

            pre_row = QHBoxLayout()
            pre_row.setSpacing(4)
            pre_row.addWidget(QLabel("جاهزة:"))
            for stops_p, ang_p, tip_p in QUICK_GRADIENT_PRESETS:
                bp = QPushButton()
                bp.setFixedSize(28, 18)
                bp.setCursor(Qt.PointingHandCursor)
                bp.setToolTip(tip_p)
                st_css = ", ".join(f"stop:{s['pos']:.3f} {s['color']}" for s in stops_p)
                bp.setStyleSheet(
                    f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, {st_css}); "
                    f"border: 1px solid #464d66; border-radius: 4px; padding: 0; }}"
                    f"QPushButton:hover {{ border: 2px solid #fde047; }}"
                )
                bp.clicked.connect(
                    lambda _=False, st=stops_p, g=ang_p: self._apply_gradient_preset(st, g)
                )
                pre_row.addWidget(bp)
            pre_row.addStretch()
            grad_l.addLayout(pre_row)
        root.addWidget(self._grad_section)
        self._grad_section.setVisible(self._allow_gradient and self._mode in ("linear", "radial"))

        # مختار الألوان المدمج (مشترك للون الواحد ولطرفَي التدرّج داخل نفس النافذة)
        self._hsv_picker = _InlineHSVColorPicker(self._active_target_color())
        self._hsv_picker.colorChanged.connect(self._on_picker_color_changed)
        root.addWidget(self._hsv_picker)

        hex_row = QHBoxLayout()
        hex_row.setContentsMargins(0, 0, 0, 0)
        hex_row.setSpacing(4)
        self._preview_pill = QLabel()
        self._preview_pill.setFixedSize(30, 24)
        self._preview_pill.setStyleSheet(
            f"background-color: {self._active_target_color().name()}; border: 1px solid #58607a; border-radius: 4px;"
        )
        self._btn_eyedropper = QPushButton()
        self._btn_eyedropper.setIcon(svg_icon("pipette", "#93c5fd", 13))
        self._btn_eyedropper.setIconSize(QSize(13, 13))
        self._btn_eyedropper.setFixedSize(26, 24)
        self._btn_eyedropper.setCursor(Qt.PointingHandCursor)
        self._btn_eyedropper.setToolTip("لاقطة الألوان: التقط أي لون من الصفحة أو الشاشة بعدسة مكبّرة")
        self._btn_eyedropper.setStyleSheet(
            "QPushButton { background-color: #232736; border: 1px solid #3a4158; border-radius: 4px; padding: 0; }"
            "QPushButton:hover { background-color: #2e3650; border-color: #60a5fa; }"
            "QPushButton:pressed { background-color: #1d4ed8; border-color: #93c5fd; }"
        )
        self._btn_eyedropper.clicked.connect(self._start_eyedropper)
        self._hex_edit = QLineEdit(self._active_target_color().name().upper())
        self._hex_edit.setFixedHeight(24)
        self._hex_edit.setLayoutDirection(Qt.LeftToRight)
        self._hex_edit.setAlignment(Qt.AlignCenter)
        self._hex_edit.setToolTip("اكتب كود اللون بصيغة #RRGGBB ثم اضغط Enter")
        self._hex_edit.returnPressed.connect(self._apply_hex_input)
        self._btn_apply = QPushButton("تطبيق")
        self._btn_apply.setFixedHeight(24)
        self._btn_apply.setMinimumWidth(76)
        set_widget_variant(self._btn_apply, "primary")
        self._btn_apply.clicked.connect(self._commit_current)

        hex_row.addWidget(self._preview_pill)
        hex_row.addWidget(self._btn_eyedropper)
        hex_row.addWidget(self._hex_edit, 1)
        hex_row.addWidget(self._btn_apply)
        root.addLayout(hex_row)

        div = QFrame()
        div.setFrameShape(QFrame.HLine)
        div.setFixedHeight(1)
        div.setStyleSheet("background-color: #2b3042; border: none;")
        root.addWidget(div)

        # صف آخر الألوان المستخدمة
        recents = load_recent_colors(8)
        rec_grid = QHBoxLayout()
        rec_grid.setContentsMargins(0, 0, 0, 0)
        rec_grid.setSpacing(4)
        cur_hx = self._current_color.name().lower()
        for hx in recents[:8]:
            rec_grid.addWidget(self._make_swatch_btn(hx, hx.upper(), is_active=(hx == cur_hx)))
        rec_grid.addStretch()
        root.addLayout(rec_grid)

        # شبكة الألوان السريعة
        pal_grid = QGridLayout()
        pal_grid.setContentsMargins(0, 0, 0, 0)
        pal_grid.setSpacing(4)
        for idx, (hx, name_ar) in enumerate(QUICK_PALETTE_COLORS):
            pal_grid.addWidget(self._make_swatch_btn(hx, f"{name_ar} ({hx.upper()})", is_active=(hx.lower() == cur_hx)), idx // 8, idx % 8)
        root.addLayout(pal_grid)

        if self._allow_gradient:
            self._set_mode(self._mode)
            self._refresh_gradient_ui()
        else:
            self._btn_apply.setText("تطبيق اللون")

    def _active_target_color(self) -> QColor:
        if self._allow_gradient and self._mode in ("linear", "radial"):
            stops = self._grad_state.get("stops", [])
            if stops:
                idx = max(0, min(len(stops) - 1, self._active_stop_idx))
                return QColor(stops[idx]["color"])
        return QColor(self._current_color)

    def _sync_picker_and_hex(self, qc: QColor):
        if not qc or not qc.isValid():
            return
        self._hsv_picker.set_color(qc)
        hx = qc.name().upper()
        self._hex_edit.blockSignals(True)
        self._hex_edit.setText(hx)
        self._hex_edit.blockSignals(False)
        self._lbl_hex_cur.setText(hx)
        self._preview_pill.setStyleSheet(
            f"background-color: {qc.name()}; border: 1px solid #58607a; border-radius: 4px;"
        )

    def _on_picker_color_changed(self, qc: QColor):
        if not qc or not qc.isValid():
            return
        hx = qc.name().upper()
        self._hex_edit.blockSignals(True)
        self._hex_edit.setText(hx)
        self._hex_edit.blockSignals(False)
        self._lbl_hex_cur.setText(hx)
        self._preview_pill.setStyleSheet(
            f"background-color: {qc.name()}; border: 1px solid #58607a; border-radius: 4px;"
        )
        if self._allow_gradient and self._mode in ("linear", "radial"):
            stops = self._grad_state.get("stops", [])
            if stops:
                idx = max(0, min(len(stops) - 1, self._active_stop_idx))
                stops[idx]["color"] = qc.name().lower()
                self._grad_state["color1"] = stops[0]["color"]
                self._grad_state["color2"] = stops[-1]["color"]
                self._refresh_gradient_ui()
        else:
            self._current_color = QColor(qc)

    def _set_gradient_type(self, gtype: str):
        if not self._allow_gradient:
            return
        gt = "radial" if gtype == "radial" else "linear"
        self._grad_state["type"] = gt
        self._mode = gt
        for k, b in self._grad_type_btns.items():
            b.blockSignals(True)
            b.setChecked(k == gt)
            b.blockSignals(False)
        self._angle_container.setVisible(gt == "linear")
        self._radial_container.setVisible(gt == "radial")
        self._refresh_gradient_ui()
        self._reposition_within_screen()

    def _set_mode(self, mode_key: str):
        if not self._allow_gradient:
            self._mode = "solid"
            return
        if mode_key == "gradient":
            mode_key = self._grad_state.get("type", "linear")
        if mode_key not in ("solid", "linear", "radial"):
            mode_key = "solid"
        self._mode = mode_key
        is_grad = mode_key in ("linear", "radial")
        for k, b in self._mode_btns.items():
            b.blockSignals(True)
            b.setChecked((k == "gradient" and is_grad) or (k == "solid" and not is_grad))
            b.blockSignals(False)
        self._grad_section.setVisible(is_grad)
        if is_grad:
            self._grad_state["type"] = mode_key
            for k, b in self._grad_type_btns.items():
                b.blockSignals(True)
                b.setChecked(k == mode_key)
                b.blockSignals(False)
            self._angle_container.setVisible(mode_key == "linear")
            self._radial_container.setVisible(mode_key == "radial")
            self._btn_apply.setText("تطبيق التدرّج")
            self._refresh_gradient_ui()
        else:
            self._btn_apply.setText("تطبيق اللون")
        self._sync_picker_and_hex(self._active_target_color())
        if self._anchor_widget is not None or self.isVisible():
            self._reposition_within_screen()

    def _select_stop_idx(self, idx: int):
        stops = self._grad_state.get("stops", [])
        if not stops:
            return
        self._active_stop_idx = max(0, min(len(stops) - 1, int(idx)))
        self._refresh_gradient_ui()
        self._sync_picker_and_hex(self._active_target_color())

    def _move_stop_pos(self, idx: int, pos: float):
        stops = self._grad_state.get("stops", [])
        if not (0 <= idx < len(stops)):
            return
        active_obj = stops[idx]
        active_obj["pos"] = round(max(0.0, min(1.0, float(pos))), 3)
        stops.sort(key=lambda s: s["pos"])
        self._active_stop_idx = stops.index(active_obj)
        self._grad_state["color1"] = stops[0]["color"]
        self._grad_state["color2"] = stops[-1]["color"]
        self._refresh_gradient_ui()

    def _on_stop_pos_control_changed(self, val: int):
        stops = self._grad_state.get("stops", [])
        if not stops:
            return
        idx = max(0, min(len(stops) - 1, self._active_stop_idx))
        self._move_stop_pos(idx, max(0, min(100, int(val))) / 100.0)

    def _add_stop_at_pos(self, pos: float):
        stops = self._grad_state.get("stops", [])
        if len(stops) >= 10:
            return
        p = round(max(0.0, min(1.0, float(pos))), 3)
        stops.sort(key=lambda s: s["pos"])
        # تحديد لون مدمج بين أقرب نقطتين تحيطان بالموضع الجديد
        c_new = stops[0]["color"] if stops else "#ef4444"
        for i in range(len(stops) - 1):
            p0, p1 = float(stops[i]["pos"]), float(stops[i + 1]["pos"])
            if p0 <= p <= p1:
                t = (p - p0) / max(1e-6, p1 - p0)
                c_new = _interp_hex_color(stops[i]["color"], stops[i + 1]["color"], t)
                break
        else:
            if stops and p > float(stops[-1]["pos"]):
                c_new = stops[-1]["color"]
        new_st = {"pos": p, "color": c_new}
        stops.append(new_st)
        stops.sort(key=lambda s: s["pos"])
        self._active_stop_idx = stops.index(new_st)
        self._grad_state["color1"] = stops[0]["color"]
        self._grad_state["color2"] = stops[-1]["color"]
        self._refresh_gradient_ui()
        self._sync_picker_and_hex(QColor(c_new))

    def _add_stop_midpoint(self):
        stops = self._grad_state.get("stops", [])
        if len(stops) >= 10 or len(stops) < 2:
            return
        stops.sort(key=lambda s: s["pos"])
        best_gap, best_mid = -1.0, 0.5
        for i in range(len(stops) - 1):
            g = float(stops[i + 1]["pos"]) - float(stops[i]["pos"])
            if g > best_gap:
                best_gap = g
                best_mid = (float(stops[i]["pos"]) + float(stops[i + 1]["pos"])) * 0.5
        self._add_stop_at_pos(best_mid)

    def _remove_active_stop(self):
        stops = self._grad_state.get("stops", [])
        if len(stops) <= 2:
            return
        idx = max(0, min(len(stops) - 1, self._active_stop_idx))
        stops.pop(idx)
        self._active_stop_idx = max(0, min(len(stops) - 1, idx))
        self._grad_state["color1"] = stops[0]["color"]
        self._grad_state["color2"] = stops[-1]["color"]
        self._refresh_gradient_ui()
        self._sync_picker_and_hex(self._active_target_color())

    def _swap_grad_stops(self):
        stops = self._grad_state.get("stops", [])
        if not stops:
            return
        active_obj = stops[max(0, min(len(stops) - 1, self._active_stop_idx))]
        for st in stops:
            st["pos"] = round(1.0 - float(st["pos"]), 3)
        stops.sort(key=lambda s: s["pos"])
        self._active_stop_idx = stops.index(active_obj)
        self._grad_state["color1"] = stops[0]["color"]
        self._grad_state["color2"] = stops[-1]["color"]
        self._refresh_gradient_ui()
        self._sync_picker_and_hex(self._active_target_color())

    def _on_radius_changed(self, val: int):
        v = max(15, min(150, int(val)))
        self._grad_state["radius"] = float(v)
        self._radius_slider.blockSignals(True)
        self._radius_spin.blockSignals(True)
        self._radius_slider.setValue(v)
        self._radius_spin.setValue(v)
        self._radius_slider.blockSignals(False)
        self._radius_spin.blockSignals(False)
        self._grad_preview.set_gradient(self._grad_state, active_idx=self._active_stop_idx)

    def _on_angle_changed(self, val: int):
        v = max(0, min(360, int(val)))
        self._grad_state["angle"] = float(v)
        self._angle_slider.blockSignals(True)
        self._angle_spin.blockSignals(True)
        self._angle_slider.setValue(v)
        self._angle_spin.setValue(v)
        self._angle_slider.blockSignals(False)
        self._angle_spin.blockSignals(False)
        self._grad_preview.set_gradient(self._grad_state, active_idx=self._active_stop_idx)

    def _apply_gradient_preset(self, stops_list, angle: float):
        self._grad_state["stops"] = [dict(s) for s in stops_list]
        self._grad_state["color1"] = self._grad_state["stops"][0]["color"]
        self._grad_state["color2"] = self._grad_state["stops"][-1]["color"]
        self._active_stop_idx = 0
        if self._mode == "linear":
            self._on_angle_changed(int(angle))
        self._refresh_gradient_ui()
        self._sync_picker_and_hex(self._active_target_color())

    def _refresh_gradient_ui(self):
        if not self._allow_gradient:
            return
        stops = self._grad_state.get("stops", [])
        if not stops:
            return
        self._active_stop_idx = max(0, min(len(stops) - 1, self._active_stop_idx))
        cur_st = stops[self._active_stop_idx]
        self._grad_preview.set_gradient(self._grad_state, active_idx=self._active_stop_idx)
        self._lbl_stop_info.setText(f"لون {self._active_stop_idx + 1}/{len(stops)}")
        self._stop_color_dot.setStyleSheet(
            f"background-color: {cur_st['color']}; border: 1px solid #fde047; border-radius: 3px;"
        )
        self._btn_del_stop.setEnabled(len(stops) > 2)
        self._btn_add_stop.setEnabled(len(stops) < 10)
        pct = int(round(float(cur_st["pos"]) * 100.0))
        self._stop_pos_slider.blockSignals(True)
        self._stop_pos_spin.blockSignals(True)
        self._stop_pos_slider.setValue(pct)
        self._stop_pos_spin.setValue(pct)
        self._stop_pos_slider.blockSignals(False)
        self._stop_pos_spin.blockSignals(False)
        if hasattr(self, "_radius_slider"):
            rv = int(round(float(self._grad_state.get("radius", 55.0))))
            self._radius_slider.blockSignals(True)
            self._radius_spin.blockSignals(True)
            self._radius_slider.setValue(rv)
            self._radius_spin.setValue(rv)
            self._radius_slider.blockSignals(False)
            self._radius_spin.blockSignals(False)

    def _commit_current(self):
        if self._allow_gradient and self._mode in ("linear", "radial"):
            self._commit_gradient()
        else:
            raw = self._hex_edit.text().strip()
            if raw and not raw.startswith("#"):
                raw = "#" + raw
            qc = QColor(raw)
            if not qc.isValid():
                qc = self._hsv_picker.current_color()
            self._choose_and_close(qc)

    def _commit_gradient(self):
        if not self._allow_gradient or not callable(self._on_select_gradient):
            return
        g_out = normalize_fill_gradient(self._grad_state)
        if g_out is None:
            return
        g_out["type"] = "radial" if self._mode == "radial" else "linear"
        for st in g_out["stops"]:
            record_recent_color(st["color"])
        cb = self._on_select_gradient
        self.close()
        cb(g_out)

    def _on_swatch_clicked(self, qc: QColor):
        if not qc or not qc.isValid():
            return
        if self._allow_gradient and self._mode in ("linear", "radial"):
            stops = self._grad_state.get("stops", [])
            if stops:
                idx = max(0, min(len(stops) - 1, self._active_stop_idx))
                stops[idx]["color"] = qc.name().lower()
                self._grad_state["color1"] = stops[0]["color"]
                self._grad_state["color2"] = stops[-1]["color"]
            record_recent_color(qc)
            self._refresh_gradient_ui()
            self._sync_picker_and_hex(qc)
        else:
            self._choose_and_close(qc)

    def _make_swatch_btn(self, hex_code: str, tip: str, is_active: bool = False) -> QPushButton:
        btn = QPushButton()
        btn.setFixedSize(24, 20)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(tip)
        border_col = "#60a5fa" if is_active else "#464d66"
        border_w = "2px" if is_active else "1px"
        btn.setStyleSheet(
            f"QPushButton {{ background-color: {hex_code}; border: {border_w} solid {border_col}; "
            f"border-radius: 4px; padding: 0; }}"
            f"QPushButton:hover {{ border: 2px solid #93c5fd; }}"
        )
        btn.clicked.connect(lambda _=False, hx=hex_code: self._on_swatch_clicked(QColor(hx)))
        return btn

    def _start_eyedropper(self):
        self._eyedropper_pending = True
        self.hide()
        QTimer.singleShot(55, self._launch_screen_eyedropper)

    def _launch_screen_eyedropper(self):
        if not getattr(self, "_eyedropper_pending", False):
            return
        try:
            pick_screen_color(
                parent=self._dialog_parent,
                on_picked=self._on_eyedropper_picked,
                on_cancelled=self._on_eyedropper_cancelled,
            )
        except Exception:
            self._on_eyedropper_cancelled()

    def _on_eyedropper_picked(self, qc: QColor):
        self._eyedropper_pending = False
        if not qc or not qc.isValid():
            self._on_eyedropper_cancelled()
            return
        if self._allow_gradient and self._mode in ("linear", "radial"):
            self._on_swatch_clicked(qc)
            self.popup_at(self._anchor_widget)
        else:
            self._sync_picker_and_hex(qc)
            self._choose_and_close(qc)

    def _on_eyedropper_cancelled(self):
        self._eyedropper_pending = False
        try:
            self.popup_at(self._anchor_widget)
        except RuntimeError:
            pass

    def _choose_and_close(self, qc: QColor):
        if not qc or not qc.isValid():
            return
        record_recent_color(qc)
        cb = self._on_select
        self.close()
        if callable(cb):
            cb(qc)

    def _apply_hex_input(self):
        raw = self._hex_edit.text().strip()
        if raw and not raw.startswith("#"):
            raw = "#" + raw
        qc = QColor(raw)
        if qc.isValid():
            if self._allow_gradient and self._mode in ("linear", "radial"):
                self._on_swatch_clicked(qc)
            else:
                self._choose_and_close(qc)

    def _reposition_within_screen(self):
        if getattr(self, "_grad_section", None) is not None and self._grad_section.layout() is not None:
            self._grad_section.layout().invalidate()
            self._grad_section.layout().activate()
            self._grad_section.adjustSize()
        if self.layout() is not None:
            self.layout().invalidate()
            self.layout().activate()
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        sz = self.layout().sizeHint() if self.layout() is not None else self.sizeHint()
        target_w = max(274, sz.width())
        target_h = max(120, sz.height())
        self.setFixedSize(target_w, target_h)
        sz = QSize(target_w, target_h)
        anchor_widget = self._anchor_widget
        if anchor_widget is not None:
            g_pos = anchor_widget.mapToGlobal(QPoint(0, anchor_widget.height() + 3))
        elif self.isVisible():
            g_pos = self.pos()
        else:
            from PyQt5.QtGui import QCursor
            g_pos = QCursor.pos()
        screen = QApplication.screenAt(g_pos) or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            if sz.height() > avail.height() - 16:
                target_h = max(120, avail.height() - 16)
                self.setFixedSize(target_w, target_h)
                sz = QSize(target_w, target_h)
            x = max(avail.left() + 4, min(g_pos.x(), avail.right() - sz.width() - 4))
            y = g_pos.y()
            if y + sz.height() > avail.bottom() - 4:
                if anchor_widget is not None:
                    y = anchor_widget.mapToGlobal(QPoint(0, -sz.height() - 3)).y()
                else:
                    y = avail.bottom() - sz.height() - 4
            y = max(avail.top() + 4, min(y, avail.bottom() - sz.height() - 4))
            g_pos = QPoint(x, y)
        self.move(g_pos)

    def popup_at(self, anchor_widget):
        self._anchor_widget = anchor_widget
        self._reposition_within_screen()
        self.show()
        self.raise_()
        self.activateWindow()


# ---------------------------------------------------------------------------
# First-Use AI Tool Notices (Arabic RTL, concise, clear, per-tool persistence)
# ---------------------------------------------------------------------------
AI_NOTICES_CONFIG_PATH = os.path.join(APP_CONFIG_DIR, "ai_notices_seen.json")

AI_TOOL_NOTICES = {
    "ai_translation": (
        "تنبيه — اقتراح الترجمة",
        "تقترح هذه الأداة ترجمةً أولية للمساعدة فقط؛ اعتمد الترجمة البشرية وراجع الصياغة والمعنى قبل التثبيت.",
    ),
    "ai_region_typeset": (
        "تنبيه — أداة المنطقة الذكية",
        "أداة تجريبية لترتيب النصوص فوق القصاصات وتقدير مواضعها؛ راجع بعدها الأحجام والمحاذاة والترجمة.",
    ),
    "ai_fullpage_typeset": (
        "تنبيه — الضبط الآلي للصفحة",
        "أداة تجريبية لتنسيق الصفحة كاملةً؛ قد تغفل تفاصيل أو تخطئ في المقاس، فراجع الصفحة بعدها دائمًا.",
    ),
}


def _load_seen_ai_notices():
    try:
        if os.path.exists(AI_NOTICES_CONFIG_PATH):
            with open(AI_NOTICES_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {str(k): bool(v) for k, v in data.items()}
    except Exception:
        pass
    return {}


def _save_seen_ai_notices(seen_map):
    try:
        os.makedirs(os.path.dirname(AI_NOTICES_CONFIG_PATH), exist_ok=True)
        tmp_path = AI_NOTICES_CONFIG_PATH + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(seen_map, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, AI_NOTICES_CONFIG_PATH)
    except Exception:
        pass


def confirm_ai_first_use(tool_key, parent=None, title=None, message=None) -> bool:
    """
    Display a clear Arabic RTL notice before the first use of an AI tool.
    Returns True if the user chooses to proceed (or has already dismissed it).
    """
    seen = _load_seen_ai_notices()
    if seen.get(tool_key):
        return True

    def_title, def_msg = AI_TOOL_NOTICES.get(
        tool_key,
        ("تنبيه — أداة مساعدة", "هذه أداة مساعدة قيد الاختبار، والأفضل أن تراجع نتائجها خلفها."),
    )
    dlg_title = title or def_title
    dlg_msg = message or def_msg

    from PyQt5.QtWidgets import QCheckBox, QDialog

    dlg = QDialog(parent)
    dlg.setLayoutDirection(Qt.RightToLeft)
    dlg.setWindowTitle(dlg_title)
    dlg.setMinimumWidth(420)
    dlg.setStyleSheet(
        f"QDialog {{ background-color: {C_BG_WINDOW}; color: {C_TEXT_PRIMARY}; }}"
    )

    root = QVBoxLayout(dlg)
    root.setContentsMargins(16, 14, 16, 14)
    root.setSpacing(12)

    card = QFrame(dlg)
    card.setStyleSheet(
        "QFrame { background-color: #1f2433; border: 1px solid #3b445c; "
        "border-right: 3px solid #f59e0b; border-radius: 7px; }"
    )
    card_l = QHBoxLayout(card)
    card_l.setContentsMargins(12, 12, 12, 12)
    card_l.setSpacing(10)

    ico_lbl = QLabel(card)
    ico_lbl.setStyleSheet("border: none; background: transparent;")
    ico_lbl.setPixmap(svg_icon("info", "#fbbf24", 24).pixmap(24, 24))
    ico_lbl.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
    card_l.addWidget(ico_lbl)

    txt_lbl = QLabel(dlg_msg, card)
    txt_lbl.setWordWrap(True)
    txt_lbl.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
    txt_lbl.setStyleSheet(
        "color: #f1f5f9; font-size: 13px; line-height: 1.6; border: none; background: transparent;"
    )
    card_l.addWidget(txt_lbl, 1)
    root.addWidget(card)

    chk_hide = QCheckBox("لا تُظهر هذا التنبيه لهذه الأداة مجددًا", dlg)
    chk_hide.setChecked(True)
    chk_hide.setStyleSheet("color: #cbd5e1; font-size: 12px;")
    root.addWidget(chk_hide)

    btns = QHBoxLayout()
    btns.setSpacing(8)
    btns.addStretch()

    btn_ok = QPushButton("فهمت، متابعة", dlg)
    btn_ok.setFixedHeight(32)
    set_widget_variant(btn_ok, "primary")
    btn_ok.clicked.connect(dlg.accept)

    btn_cancel = QPushButton("إلغاء", dlg)
    btn_cancel.setFixedHeight(32)
    set_widget_variant(btn_cancel, "secondary")
    btn_cancel.clicked.connect(dlg.reject)

    btns.addWidget(btn_ok)
    btns.addWidget(btn_cancel)
    root.addLayout(btns)

    accepted = (dlg.exec_() == QDialog.Accepted)
    if accepted and chk_hide.isChecked():
        seen[tool_key] = True
        _save_seen_ai_notices(seen)
    return accepted


# ═══════════════════════════════════════════════════════════════════════════
# محرّك رسم الفوريغانا (نطق الكانجي) فوق النص الياباني مباشرةً داخل الجداول
# ═══════════════════════════════════════════════════════════════════════════

def layout_furigana_lines(runs, max_width, base_font, ruby_font):
    """تقسيم مقاطع الفوريغانا إلى أسطر قابلة للعرض مع إبقاء كل كلمة كانجي وقراءتها كتلةً واحدة."""
    from PyQt5.QtGui import QFontMetricsF

    base_fm = QFontMetricsF(base_font)
    ruby_fm = QFontMetricsF(ruby_font)
    limit_w = max(40.0, float(max_width))

    clusters = []
    has_any_ruby = False
    for base, ruby, d_slice in (runs or []):
        if not base:
            continue
        if ruby:
            has_any_ruby = True
            bw = float(base_fm.horizontalAdvance(base))
            rw = float(ruby_fm.horizontalAdvance(ruby))
            clusters.append([base, ruby, list(d_slice or [False] * len(base)), bw, bw, rw, 0.0])
        else:
            for idx_c, ch in enumerate(base):
                if ch == '\n':
                    clusters.append(['\n', '', [False], 0.0, 0.0, 0.0, 0.0])
                else:
                    raw_d = d_slice[idx_c] if (d_slice and idx_c < len(d_slice)) else 0
                    is_d = int(raw_d) if (isinstance(raw_d, int) and not isinstance(raw_d, bool)) else (1 if raw_d else 0)
                    cw = float(base_fm.horizontalAdvance(ch))
                    clusters.append([ch, '', [is_d], cw, cw, 0.0, 0.0])

    def _is_jp_ch(ch):
        if not ch or ch == '\n':
            return False
        o = ord(ch)
        return (0x3040 <= o <= 0x30FF) or (0x4E00 <= o <= 0x9FFF) or ch in '々〆ヶー'

    # تقليص عرض المسافات الزائدة بين الأحرف اليابانية (شائعة في ملفات CC)
    n_cl = len(clusters)
    for i_c in range(1, n_cl - 1):
        if clusters[i_c][0] in (' ', '\u3000') and not clusters[i_c][1]:
            if _is_jp_ch(clusters[i_c - 1][0][-1]) and _is_jp_ch(clusters[i_c + 1][0][0]):
                clusters[i_c][3] = min(clusters[i_c][3], 2.5)
                clusters[i_c][4] = clusters[i_c][3]

    # تداخل متماثل للفوريغانا فوق الفراغ المجاور فقط، مع فصل مضمون بين أي فوريغانتين متجاورتين
    for i_c in range(n_cl):
        base_c, ruby_c, _, _, bw_c, rw_c, _ = clusters[i_c]
        if not ruby_c:
            continue
        extra = max(0.0, rw_c - bw_c)
        prev_has_ruby = (i_c > 0 and bool(clusters[i_c - 1][1]))
        next_has_ruby = (i_c + 1 < n_cl and bool(clusters[i_c + 1][1]))
        avail_l = (
            0.0 if (i_c == 0 or clusters[i_c - 1][0] == '\n' or prev_has_ruby)
            else min(extra * 0.5, clusters[i_c - 1][3] * 0.55)
        )
        avail_r = (
            0.0 if (i_c + 1 >= n_cl or clusters[i_c + 1][0] == '\n' or next_has_ruby)
            else min(extra * 0.5, clusters[i_c + 1][3] * 0.55)
        )
        pad_l = max(0.0, extra * 0.5 - avail_l) + (2.0 if prev_has_ruby else 0.0)
        pad_r = max(0.0, extra * 0.5 - avail_r) + (2.0 if next_has_ruby else 0.0)
        clusters[i_c][6] = pad_l
        clusters[i_c][3] = pad_l + bw_c + pad_r

    clusters = [tuple(c) for c in clusters]

    lines = [[]]
    cur_w = 0.0
    for cl in clusters:
        if cl[0] == '\n':
            lines.append([])
            cur_w = 0.0
            continue
        cw = cl[3]
        if lines[-1] and cur_w + cw > limit_w:
            lines.append([cl])
            cur_w = cw
        else:
            lines[-1].append(cl)
            cur_w += cw

    base_h = float(base_fm.height())
    ruby_h = float(ruby_fm.height()) if has_any_ruby else 0.0
    ruby_gap = 1.0 if has_any_ruby else 0.0
    line_step = ruby_h + ruby_gap + base_h + 2.0
    metrics = {
        'base_h': base_h,
        'base_ascent': float(base_fm.ascent()),
        'ruby_h': ruby_h,
        'ruby_ascent': float(ruby_fm.ascent()),
        'ruby_gap': ruby_gap,
        'line_step': line_step,
        'has_ruby': has_any_ruby,
    }
    return lines, metrics


def measure_furigana_height(runs, max_width, base_font, ruby_font, pad_v=10):
    """حساب الارتفاع الكلي اللازم بالبكسل لعرض نص مع فوريغانا فوق الكانجي دون قصّ."""
    lines, m = layout_furigana_lines(runs, max_width, base_font, ruby_font)
    n_lines = max(1, len(lines))
    return int(math.ceil(n_lines * m['line_step'] + float(pad_v)))


def paint_furigana_runs(
    painter,
    rect,
    runs,
    base_font,
    ruby_font,
    text_color,
    ruby_color,
    diff_color=None,
    diff_bg_color=None,
    soft_diff_color=None,
    soft_diff_bg_color=None,
    pad_x=8.0,
):
    """رسم النص الياباني مع الفوريغانا فوق الكانجي بلون واضح مع تمييز الفوارق الحمراء والمرادفات/الحشو الخضراء."""
    from PyQt5.QtGui import QBrush, QFont, QFontMetricsF, QPen
    from PyQt5.QtCore import QPointF, QRectF

    if diff_color is None:
        diff_color = QColor("#ff5252")
    if diff_bg_color is None:
        diff_bg_color = QColor(255, 82, 82, 42)
    if soft_diff_color is None:
        soft_diff_color = QColor("#81c784")
    if soft_diff_bg_color is None:
        soft_diff_bg_color = QColor(102, 187, 106, 44)

    avail_w = max(40.0, float(rect.width()) - 2.0 * float(pad_x))
    lines, m = layout_furigana_lines(runs, avail_w, base_font, ruby_font)
    total_h = len(lines) * m['line_step']
    start_y = float(rect.top()) + max(2.0, (float(rect.height()) - total_h) * 0.5)
    start_x = float(rect.left()) + float(pad_x)

    bold_base_font = QFont(base_font)
    bold_base_font.setBold(True)
    base_fm = QFontMetricsF(base_font)

    painter.save()
    painter.setClipRect(rect.adjusted(2, 1, -2, -1))
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.TextAntialiasing, True)

    y = start_y
    for line in lines:
        x = start_x
        ruby_baseline = y + m['ruby_ascent']
        base_top = y + m['ruby_h'] + m['ruby_gap']
        base_baseline = base_top + m['base_ascent']

        for base, ruby, d_slice, cw, bw, rw, pad_l in line:
            bx = x + pad_l
            if ruby:
                painter.setFont(ruby_font)
                painter.setPen(QPen(ruby_color))
                rx = bx + (bw - rw) * 0.5
                rx = max(start_x, min(start_x + avail_w - rw, rx))
                painter.drawText(QPointF(rx, ruby_baseline), ruby)

            if any(d_slice):
                cx = bx
                for idx_ch, ch in enumerate(base):
                    ch_w = float(base_fm.horizontalAdvance(ch))
                    d_val = d_slice[idx_ch] if idx_ch < len(d_slice) else 0
                    if d_val == 2:
                        painter.fillRect(QRectF(cx, base_top, ch_w + 0.5, m['base_h']), QBrush(soft_diff_bg_color))
                        painter.setFont(bold_base_font)
                        painter.setPen(QPen(soft_diff_color))
                    elif d_val:
                        painter.fillRect(QRectF(cx, base_top, ch_w + 0.5, m['base_h']), QBrush(diff_bg_color))
                        painter.setFont(bold_base_font)
                        painter.setPen(QPen(diff_color))
                    else:
                        painter.setFont(base_font)
                        painter.setPen(QPen(text_color))
                    painter.drawText(QPointF(cx, base_baseline), ch)
                    cx += ch_w
            else:
                painter.setFont(base_font)
                painter.setPen(QPen(text_color))
                painter.drawText(QPointF(bx, base_baseline), base)
            x += cw

        y += m['line_step']

    painter.restore()


class FilterableHeaderView(QHeaderView):
    """رأس جدول تفاعلي بأزرار تصفية مدمجة لكل عمود ومؤشر واضح للفلتر النشط."""

    filter_clicked = pyqtSignal(int, QPoint)

    def __init__(self, filterable_cols=None, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self._filterable_cols = set(filterable_cols or [])
        self._active_filters = {}
        self._hover_col = -1
        self._press_pos = None
        self._press_section = None
        self.setMouseTracking(True)
        self.setSectionsClickable(True)

    def set_filterable_columns(self, cols):
        self._filterable_cols = set(cols or [])
        self.viewport().update()

    def set_column_filter_active(self, col, active, active_label=""):
        if active:
            self._active_filters[int(col)] = str(active_label or "نشط")
        else:
            self._active_filters.pop(int(col), None)
        self.viewport().update()

    def is_column_filter_active(self, col):
        return int(col) in self._active_filters

    def paintSection(self, painter, rect, logicalIndex):
        painter.save()
        super().paintSection(painter, rect, logicalIndex)
        painter.restore()

        if logicalIndex not in self._filterable_cols or rect.width() < 40:
            return

        is_active = logicalIndex in self._active_filters
        is_hover = (logicalIndex == self._hover_col)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        if is_active:
            bar_rect = QRectF(rect.left() + 1, rect.bottom() - 2.0, max(1, rect.width() - 2), 2.5)
            painter.fillRect(bar_rect, QColor("#38bdf8"))

        btn_sz = 16.0 if rect.width() >= 95 else 13.0
        btn_x = float(rect.left()) + 3.0
        btn_y = float(rect.top()) + (float(rect.height()) - btn_sz) * 0.5
        pill_rect = QRectF(btn_x, btn_y, btn_sz, btn_sz)

        if is_active:
            painter.setBrush(QBrush(QColor(56, 189, 248, 52)))
            painter.setPen(QPen(QColor("#38bdf8"), 1.0))
            icon_color = QColor("#38bdf8")
        elif is_hover:
            painter.setBrush(QBrush(QColor("#334155")))
            painter.setPen(QPen(QColor("#64748b"), 0.8))
            icon_color = QColor("#e2e8f0")
        else:
            painter.setBrush(QBrush(QColor(15, 23, 42, 70)))
            painter.setPen(Qt.NoPen)
            icon_color = QColor("#64748b")

        painter.drawRoundedRect(pill_rect, 3.5, 3.5)

        cx = pill_rect.center().x()
        cy = pill_rect.center().y()
        half = btn_sz * 0.28
        if is_active:
            funnel = QPolygonF([
                QPointF(cx - half, cy - half * 0.72),
                QPointF(cx + half, cy - half * 0.72),
                QPointF(cx + half * 0.28, cy + half * 0.12),
                QPointF(cx + half * 0.28, cy + half * 0.85),
                QPointF(cx - half * 0.28, cy + half * 0.58),
                QPointF(cx - half * 0.28, cy + half * 0.12),
            ])
            painter.setBrush(QBrush(icon_color))
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(funnel)
        else:
            pen = QPen(icon_color, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            poly = QPolygonF([
                QPointF(cx - half * 0.85, cy - half * 0.35),
                QPointF(cx, cy + half * 0.45),
                QPointF(cx + half * 0.85, cy - half * 0.35),
            ])
            painter.drawPolyline(poly)

        painter.restore()

    def mouseMoveEvent(self, event):
        sec = self.logicalIndexAt(event.pos())
        if sec != self._hover_col:
            self._hover_col = sec if sec in self._filterable_cols else -1
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover_col != -1:
            self._hover_col = -1
            self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.cursor().shape() != Qt.SplitHCursor:
            sec = self.logicalIndexAt(event.pos())
            if sec in self._filterable_cols:
                self._press_pos = event.pos()
                self._press_section = sec
                event.accept()
                return
        self._press_pos = None
        self._press_section = None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if (
            event.button() == Qt.LeftButton
            and self._press_pos is not None
            and self._press_section is not None
        ):
            moved = (event.pos() - self._press_pos).manhattanLength()
            sec = self._press_section
            self._press_pos = None
            self._press_section = None
            if moved <= 5 and self.logicalIndexAt(event.pos()) == sec:
                anchor = self.mapToGlobal(
                    QPoint(self.sectionViewportPosition(sec) + self.sectionSize(sec), self.height())
                )
                self.filter_clicked.emit(sec, anchor)
                event.accept()
                return
        self._press_pos = None
        self._press_section = None
        super().mouseReleaseEvent(event)

    def event(self, ev):
        if ev.type() == QEvent.ToolTip:
            sec = self.logicalIndexAt(ev.pos())
            if sec in self._filterable_cols:
                if sec in self._active_filters:
                    tip = f"الفلتر النشط: {self._active_filters[sec]} (انقر للتغيير)"
                else:
                    tip = "انقر لتصفية هذا العمود"
                QToolTip.showText(ev.globalPos(), tip, self)
                return True
        return super().event(ev)


def show_column_filter_menu(
    parent,
    anchor_right_global,
    title,
    options,
    current_value="ALL",
    on_select=None,
    text_filter=None,
    on_text_change=None,
    show_reset_all=False,
    on_reset_all=None,
):
    """عرض قائمة تصفية منسدلة عربية RTL أسفل رأس العمود."""
    menu = QMenu(parent)
    menu.setLayoutDirection(Qt.RightToLeft)
    menu.setStyleSheet("""
        QMenu {
            background-color: #1a2030;
            color: #e2e8f0;
            border: 1px solid #334155;
            border-radius: 7px;
            padding: 5px 3px;
            font-family: 'Noto Sans Arabic UI', 'Bahij Nassim', 'Segoe UI', sans-serif;
            font-size: 12px;
        }
        QMenu::item {
            padding: 6px 26px 6px 14px;
            border-radius: 4px;
            margin: 1px 3px;
        }
        QMenu::item:selected {
            background-color: #1e3a5f;
            color: #ffffff;
        }
        QMenu::item:checked {
            color: #38bdf8;
            font-weight: bold;
        }
        QMenu::separator {
            height: 1px;
            background-color: #2d3748;
            margin: 4px 8px;
        }
    """)

    if title:
        hdr_w = QLabel(str(title))
        hdr_w.setLayoutDirection(Qt.RightToLeft)
        hdr_w.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
        hdr_w.setStyleSheet(
            "color: #93c5fd; font-weight: bold; font-size: 11px; "
            "padding: 4px 10px 3px 10px; background: transparent;"
        )
        wa_hdr = QWidgetAction(menu)
        wa_hdr.setDefaultWidget(hdr_w)
        menu.addAction(wa_hdr)

    if on_text_change is not None:
        search_box = QWidget(menu)
        search_box.setLayoutDirection(Qt.RightToLeft)
        sb_lay = QHBoxLayout(search_box)
        sb_lay.setContentsMargins(8, 3, 8, 5)
        le = QLineEdit(search_box)
        le.setLayoutDirection(Qt.RightToLeft)
        le.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        le.setClearButtonEnabled(True)
        le.setPlaceholderText("بحث في هذا العمود...")
        le.setText(str(text_filter or ""))
        le.setMinimumWidth(200)
        le.setFixedHeight(27)
        le.setStyleSheet("""
            QLineEdit {
                background-color: #0f141e;
                color: #f1f5f9;
                border: 1px solid #334155;
                border-radius: 5px;
                padding: 2px 8px;
                font-size: 12px;
            }
            QLineEdit:focus { border-color: #38bdf8; }
        """)
        le.textChanged.connect(on_text_change)
        le.returnPressed.connect(menu.close)
        sb_lay.addWidget(le)
        wa_s = QWidgetAction(menu)
        wa_s.setDefaultWidget(search_box)
        menu.addAction(wa_s)
        menu.addSeparator()

    for opt in options:
        val, label, count = opt
        if val is None:
            menu.addSeparator()
            continue
        disp = f"{label}  ({count})" if count is not None else str(label)
        act = QAction(disp, menu)
        act.setCheckable(True)
        act.setChecked(val == current_value)
        if on_select is not None:
            act.triggered.connect(lambda _checked=False, v=val: on_select(v))
        menu.addAction(act)

    if show_reset_all and on_reset_all is not None:
        menu.addSeparator()
        act_rst = QAction("إعادة ضبط جميع الفلاتر", menu)
        act_rst.triggered.connect(lambda _checked=False: on_reset_all())
        menu.addAction(act_rst)

    menu.adjustSize()
    sz = menu.sizeHint()
    x = anchor_right_global.x() - sz.width()
    y = anchor_right_global.y() + 2
    screen = QApplication.screenAt(anchor_right_global) or QApplication.primaryScreen()
    if screen is not None:
        geo = screen.availableGeometry()
        x = max(geo.left() + 4, min(x, geo.right() - sz.width() - 4))
        if y + sz.height() > geo.bottom() - 4:
            y = max(geo.top() + 4, anchor_right_global.y() - sz.height() - 28)
    menu.exec_(QPoint(int(x), int(y)))


_LAST_DIALOG_DIRS_PATH = os.path.expanduser("~/.config/Mutarris/last_dirs.json")
_LAST_DIALOG_DIRS_CACHE = None


def _load_last_dialog_dirs():
    global _LAST_DIALOG_DIRS_CACHE
    if isinstance(_LAST_DIALOG_DIRS_CACHE, dict):
        return _LAST_DIALOG_DIRS_CACHE
    data = {}
    if os.path.exists(_LAST_DIALOG_DIRS_PATH):
        try:
            with open(_LAST_DIALOG_DIRS_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = {str(k): str(v) for k, v in loaded.items() if isinstance(v, str) and v}
        except Exception:
            data = {}
    _LAST_DIALOG_DIRS_CACHE = data
    return data


def _save_last_dialog_dirs(data):
    global _LAST_DIALOG_DIRS_CACHE
    _LAST_DIALOG_DIRS_CACHE = dict(data or {})
    try:
        os.makedirs(os.path.dirname(_LAST_DIALOG_DIRS_PATH), exist_ok=True)
        tmp_path = _LAST_DIALOG_DIRS_PATH + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(_LAST_DIALOG_DIRS_CACHE, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, _LAST_DIALOG_DIRS_PATH)
    except Exception:
        pass


def _resolve_existing_dir(path):
    raw = str(path or "").strip()
    if not raw:
        return ""
    try:
        abs_p = os.path.abspath(os.path.expanduser(raw))
        if os.path.isfile(abs_p):
            return os.path.dirname(abs_p)
        if os.path.isdir(abs_p):
            return abs_p
        parent = os.path.dirname(abs_p)
        if parent and os.path.isdir(parent) and abs_p != parent:
            return parent
    except Exception:
        pass
    return ""


def get_last_dialog_dir(category="", current_path="", fallback=""):
    """إرجاع آخر مجلد فُتح في مستكشف الملفات لهذه الفئة أو آخر مجلد عام."""
    cache = _load_last_dialog_dirs()
    cat = str(category or "").strip()
    for candidate in (
        current_path,
        cache.get(cat, "") if cat else "",
        fallback,
        cache.get("_last", ""),
    ):
        resolved = _resolve_existing_dir(candidate)
        if resolved:
            return resolved
    return os.path.expanduser("~")


def remember_dialog_dir(category, chosen_path):
    """حفظ آخر مجلد اختاره المستخدم في مستكشف الملفات بشكل دائم."""
    resolved = _resolve_existing_dir(chosen_path)
    if not resolved:
        return
    cache = dict(_load_last_dialog_dirs())
    cat = str(category or "").strip()
    if cat:
        cache[cat] = resolved
    cache["_last"] = resolved
    _save_last_dialog_dirs(cache)


# ---------------------------------------------------------------------------
# Visual Arabic RTL Thumbnail Image Picker (ImageBrowserDialog)
# ---------------------------------------------------------------------------
import re as _ib_re
from urllib.parse import unquote as _ib_unquote

_DEFAULT_IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")


def _ib_natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in _ib_re.split(r'(\d+)', str(s or ""))]


def _ib_format_size(num_bytes):
    try:
        b = float(num_bytes)
    except Exception:
        return ""
    if b < 1024:
        return f"{int(b)} B"
    if b < 1024 * 1024:
        return f"{b / 1024.0:.1f} KB"
    return f"{b / (1024.0 * 1024.0):.1f} MB"


def _ib_draw_checkerboard(painter, rect, cell=8):
    c1 = QColor("#1b1e29")
    c2 = QColor("#252a38")
    painter.save()
    painter.setClipRect(rect)
    x0 = int(rect.left())
    y0 = int(rect.top())
    x1 = int(rect.right()) + cell
    y1 = int(rect.bottom()) + cell
    for y in range(y0, y1, cell):
        row = (y - y0) // cell
        for x in range(x0, x1, cell):
            col = (x - x0) // cell
            painter.fillRect(x, y, cell, cell, c1 if ((row + col) % 2 == 0) else c2)
    painter.restore()


def _ib_make_card_qimage(src_img, box_px, has_alpha=False):
    card = QImage(box_px, box_px, QImage.Format_ARGB32_Premultiplied)
    card.fill(QColor("#151822"))
    p = QPainter(card)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    inner = QRectF(4.0, 4.0, max(1.0, box_px - 8.0), max(1.0, box_px - 8.0))
    if src_img is not None and not src_img.isNull():
        sw, sh = float(src_img.width()), float(src_img.height())
        if sw > 0 and sh > 0:
            sc = min(inner.width() / sw, inner.height() / sh)
            dw, dh = max(1.0, sw * sc), max(1.0, sh * sc)
            dx = inner.left() + (inner.width() - dw) * 0.5
            dy = inner.top() + (inner.height() - dh) * 0.5
            dst = QRectF(dx, dy, dw, dh)
            if has_alpha:
                _ib_draw_checkerboard(p, dst, cell=6)
            p.drawImage(dst, src_img)
    p.setPen(QPen(QColor("#2f3548"), 1.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(0.5, 0.5, box_px - 1.0, box_px - 1.0), 6.0, 6.0)
    p.end()
    return card


def _ib_collect_places():
    places = []
    seen = set()

    def _add(label, path, kind="folder"):
        if not path or not os.path.isdir(path):
            return
        try:
            rp = os.path.realpath(path)
        except Exception:
            rp = os.path.abspath(path)
        if rp in seen:
            return
        seen.add(rp)
        places.append((label, path, kind))

    home = os.path.expanduser("~")
    _add("الرئيسية", home, "folder")
    for sub, lbl in (
        ("Desktop", "سطح المكتب"),
        ("Downloads", "التنزيلات"),
        ("Pictures", "الصور"),
        ("Documents", "المستندات"),
    ):
        _add(lbl, os.path.join(home, sub), "folder")

    # إشارات النظام المرجعية (GTK bookmarks)
    bm_file = os.path.join(home, ".config", "gtk-3.0", "bookmarks")
    if os.path.isfile(bm_file):
        try:
            with open(bm_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line.startswith("file://"):
                        continue
                    parts = line.split(" ", 1)
                    raw_path = _ib_unquote(parts[0][len("file://"):])
                    lbl = parts[1].strip() if len(parts) > 1 and parts[1].strip() else os.path.basename(os.path.normpath(raw_path))
                    _add(lbl or raw_path, raw_path, "bookmark")
        except Exception:
            pass

    # أقراص ووحدات التخزين الحقيقية في النظام مع أسمائها العربية والوصفية
    skip_fs = {
        "tmpfs", "devtmpfs", "proc", "sysfs", "cgroup", "cgroup2", "squashfs",
        "overlay", "autofs", "devpts", "pstore", "efivarfs", "tracefs", "debugfs",
        "securityfs", "ramfs", "hugetlbfs", "mqueue", "fuse.portal", "fuse.gvfsd-fuse",
        "fusectl", "configfs", "rpc_pipefs", "nsfs", "bpf",
    }
    skip_prefixes = ("/boot", "/run", "/sys", "/proc", "/dev", "/snap", "/System/Volumes", "/private/var")
    for vol in QStorageInfo.mountedVolumes():
        try:
            if not vol.isValid() or not vol.isReady():
                continue
            root_p = vol.rootPath()
            if not root_p or not os.path.isdir(root_p):
                continue
            if os.name == "nt":
                drv = root_p.rstrip("\\/")
                vol_name = (vol.name() or "").strip()
                lbl = f"{vol_name} ({drv})" if vol_name else f"قرص ({drv})"
                _add(lbl, root_p, "drive")
            else:
                fs = bytes(vol.fileSystemType()).decode("utf-8", errors="ignore").strip().lower()
                if fs in skip_fs:
                    continue
                if any(root_p == pfx or root_p.startswith(pfx + "/") for pfx in skip_prefixes):
                    continue
                if root_p == "/":
                    lbl = "النظام (/)"
                else:
                    vol_name = (vol.name() or "").strip()
                    if vol_name:
                        lbl = vol_name
                    else:
                        total_b = vol.bytesTotal()
                        gb = int(round(total_b / 1e9)) if total_b and total_b > 0 else 0
                        lbl = f"قرص {gb} GB" if gb >= 1 else (os.path.basename(os.path.normpath(root_p)) or root_p)
                _add(lbl, root_p, "drive")
        except Exception:
            continue
    return places


class _ThumbnailLoaderThread(QThread):
    thumbReady = pyqtSignal(int, int, QImage)

    def __init__(self, generation, items_list, thumb_px, parent=None):
        super().__init__(parent)
        self._generation = int(generation)
        self._items = list(items_list)
        self._thumb_px = int(thumb_px)

    def run(self):
        max_inner = max(24, self._thumb_px - 8)
        for row_idx, path in self._items:
            if self.isInterruptionRequested():
                return
            try:
                reader = QImageReader(path)
                reader.setAutoTransform(True)
                orig_sz = reader.size()
                if orig_sz.isValid() and orig_sz.width() > 0 and orig_sz.height() > 0:
                    sc = min(max_inner / float(orig_sz.width()), max_inner / float(orig_sz.height()))
                    tw = max(1, int(round(orig_sz.width() * sc)))
                    th = max(1, int(round(orig_sz.height() * sc)))
                    reader.setScaledSize(QSize(tw, th))
                img = reader.read()
                if self.isInterruptionRequested():
                    return
                if not img.isNull():
                    card = _ib_make_card_qimage(img, self._thumb_px, has_alpha=img.hasAlphaChannel())
                    self.thumbReady.emit(self._generation, int(row_idx), card)
            except Exception:
                continue


class MutarrisFileDialog(QDialog):
    """مستكشف ملفات ومجلدات عربي مرئي موحّد لكامل البرنامج (صور، ملفات، مجلدات، حفظ)."""

    def __init__(self, parent=None, title="اختر ملفًا", start_dir="", mode="open_images", multi=False, extensions=None, default_name=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(960, 630)
        self.setMinimumSize(720, 480)
        self._mode = mode if mode in ("open_images", "open_files", "select_dir", "save_file") else "open_images"
        self._multi = bool(multi) and self._mode in ("open_images", "open_files")
        self._default_name = str(default_name or "").strip()
        if extensions is not None:
            self._exts = tuple(e.lower() for e in extensions if e)
        elif self._mode == "open_images":
            self._exts = _DEFAULT_IMG_EXTS
        else:
            self._exts = None
        self._cur_dir = _resolve_existing_dir(start_dir) or os.path.expanduser("~")
        self._history = []
        self._view_mode = "grid" if self._mode == "open_images" else "list"
        self._thumb_px = 136
        self._generation = 0
        self._thumb_thread = None
        self._selected_result = []
        self._use_native_fallback = False
        self._folder_icon = svg_icon("folder", "#fbbf24", 42)
        self._file_icon = svg_icon("file-check", "#7dd3fc", 24)
        self._placeholder_icon = QIcon()
        self._build_ui()
        self._rebuild_placeholder_icon()
        self._navigate_to(self._cur_dir, push_history=False)

    def _rebuild_placeholder_icon(self):
        ph = QImage(self._thumb_px, self._thumb_px, QImage.Format_ARGB32_Premultiplied)
        ph.fill(QColor("#151822"))
        p = QPainter(ph)
        p.setPen(QPen(QColor("#2c3245"), 1.0))
        p.drawRoundedRect(QRectF(0.5, 0.5, self._thumb_px - 1.0, self._thumb_px - 1.0), 6.0, 6.0)
        p.end()
        self._placeholder_icon = QIcon(QPixmap.fromImage(ph))

    def _build_ui(self):
        self.setStyleSheet(f"""
            QDialog {{ background-color: {C_BG_WINDOW}; color: {C_TEXT_PRIMARY}; }}
            QListWidget {{
                background-color: #12141c;
                color: {C_TEXT_PRIMARY};
                border: 1px solid {C_BORDER_CARD};
                border-radius: 6px;
                padding: 4px;
                font-size: 11px;
                font-weight: 600;
            }}
            QListWidget::item {{
                border: 1px solid transparent;
                border-radius: 6px;
                padding: 4px;
            }}
            QListWidget::item:hover {{
                background-color: #1f2638;
                border-color: #3b4b6b;
            }}
            QListWidget::item:selected {{
                background-color: #1e3a5f;
                border: 1px solid #60a5fa;
                color: #ffffff;
            }}
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # شريط التنقل والبحث والعرض العلوي
        top = QHBoxLayout()
        top.setSpacing(5)

        self.btn_back = QPushButton()
        self.btn_back.setIcon(svg_icon("chevron-right", "#cbd5e1", 15))
        self.btn_back.setFixedSize(28, 28)
        self.btn_back.setToolTip("رجوع للمجلد السابق")
        self.btn_back.clicked.connect(self._go_back)
        set_widget_variant(self.btn_back, "secondary")

        self.btn_up = QPushButton()
        self.btn_up.setIcon(svg_icon("arrow-up", "#cbd5e1", 15))
        self.btn_up.setFixedSize(28, 28)
        self.btn_up.setToolTip("الصعود للمجلد الأعلى")
        self.btn_up.clicked.connect(self._go_up)
        set_widget_variant(self.btn_up, "secondary")

        self.path_edit = QLineEdit()
        self.path_edit.setLayoutDirection(Qt.LeftToRight)
        self.path_edit.setFixedHeight(28)
        self.path_edit.returnPressed.connect(self._on_path_entered)

        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("تصفية بالاسم...")
        self.filter_edit.setFixedHeight(28)
        self.filter_edit.setFixedWidth(155)
        self.filter_edit.textChanged.connect(self._apply_filter)

        self.btn_view_grid = QPushButton()
        self.btn_view_grid.setCheckable(True)
        self.btn_view_grid.setChecked(self._view_mode == "grid")
        self.btn_view_grid.setIcon(svg_icon("grid", "#cbd5e1", 14))
        self.btn_view_grid.setFixedSize(28, 28)
        self.btn_view_grid.setToolTip("عرض مصغّرات")
        self.btn_view_grid.clicked.connect(lambda: self._set_view_mode("grid"))
        set_widget_variant(self.btn_view_grid, "toggle")

        self.btn_view_list = QPushButton()
        self.btn_view_list.setCheckable(True)
        self.btn_view_list.setChecked(self._view_mode == "list")
        self.btn_view_list.setIcon(svg_icon("list", "#cbd5e1", 14))
        self.btn_view_list.setFixedSize(28, 28)
        self.btn_view_list.setToolTip("عرض قائمة")
        self.btn_view_list.clicked.connect(lambda: self._set_view_mode("list"))
        set_widget_variant(self.btn_view_list, "toggle")

        self._size_btns = {}
        size_wrap = QHBoxLayout()
        size_wrap.setSpacing(2)
        for lbl_s, px_s in (("ص", 96), ("م", 136), ("ك", 184)):
            bs = QPushButton(lbl_s)
            bs.setCheckable(True)
            bs.setChecked(px_s == self._thumb_px)
            bs.setFixedSize(26, 28)
            bs.setToolTip(f"حجم المصغّرات: {px_s}px")
            set_widget_variant(bs, "toggle")
            bs.clicked.connect(lambda _=False, v=px_s: self._set_thumb_size(v))
            size_wrap.addWidget(bs)
            self._size_btns[px_s] = bs

        top.addWidget(self.btn_back)
        top.addWidget(self.btn_up)
        top.addWidget(self.path_edit, 1)
        top.addWidget(self.filter_edit)
        top.addWidget(self.btn_view_grid)
        top.addWidget(self.btn_view_list)
        top.addLayout(size_wrap)
        root.addLayout(top)

        # الجسم الرئيسي: الأماكن | المصغّرات | المعاينة الكبيرة
        splitter = QSplitter(Qt.Horizontal)
        splitter.setLayoutDirection(Qt.RightToLeft)

        # قائمة الأماكن
        places_box = QWidget()
        places_l = QVBoxLayout(places_box)
        places_l.setContentsMargins(0, 0, 0, 0)
        places_l.setSpacing(4)
        lbl_pl = QLabel("الأماكن")
        lbl_pl.setStyleSheet("color: #9aa4b8; font-size: 11px; font-weight: 700; padding: 0 4px;")
        places_l.addWidget(lbl_pl)
        self.places_list = QListWidget()
        self.places_list.setLayoutDirection(Qt.RightToLeft)
        self.places_list.setIconSize(QSize(16, 16))
        self.places_list.setMinimumWidth(160)
        for lbl_p, path_p, kind_p in _ib_collect_places():
            if kind_p == "drive":
                ic_p = svg_icon("hard-drive", "#38bdf8", 15)
            elif kind_p == "bookmark":
                ic_p = svg_icon("folder", "#fbbf24", 15)
            else:
                ic_p = svg_icon("folder", "#60a5fa", 15)
            it = QListWidgetItem(ic_p, lbl_p)
            it.setData(Qt.UserRole, path_p)
            it.setToolTip(f"{lbl_p}\n{path_p}")
            self.places_list.addItem(it)
        self.places_list.itemClicked.connect(self._on_place_clicked)
        places_l.addWidget(self.places_list, 1)
        splitter.addWidget(places_box)

        # شبكة/قائمة الملفات والمصغّرات
        self.file_list = QListWidget()
        self.file_list.setLayoutDirection(Qt.RightToLeft)
        self.file_list.setTextElideMode(Qt.ElideMiddle)
        self.file_list.setSelectionMode(QAbstractItemView.ExtendedSelection if self._multi else QAbstractItemView.SingleSelection)
        self.file_list.setDragDropMode(QAbstractItemView.NoDragDrop)
        self.file_list.setMovement(QListWidget.Static)
        self.file_list.setResizeMode(QListWidget.Adjust)
        self.file_list.setWordWrap(True)
        self.file_list.setUniformItemSizes(True)
        self.file_list.itemSelectionChanged.connect(self._on_selection_changed)
        self.file_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._apply_list_view_metrics()
        splitter.addWidget(self.file_list)

        # لوحة المعاينة الكبيرة
        prev_box = QFrame()
        prev_box.setMinimumWidth(220)
        prev_box.setMaximumWidth(320)
        prev_box.setStyleSheet(f"QFrame {{ background-color: {C_BG_CARD}; border: 1px solid {C_BORDER_CARD}; border-radius: 6px; }}")
        prev_l = QVBoxLayout(prev_box)
        prev_l.setContentsMargins(8, 8, 8, 8)
        prev_l.setSpacing(6)
        lbl_pr_t = QLabel("معاينة")
        lbl_pr_t.setAlignment(Qt.AlignCenter)
        lbl_pr_t.setStyleSheet("color: #9aa4b8; font-size: 11px; font-weight: 700; border: none;")
        prev_l.addWidget(lbl_pr_t)

        self.preview_lbl = QLabel("اختر صورة للمعاينة")
        self.preview_lbl.setAlignment(Qt.AlignCenter)
        self.preview_lbl.setMinimumHeight(240)
        self.preview_lbl.setStyleSheet("background-color: #11131a; color: #6c758a; border: 1px solid #2b3145; border-radius: 5px; font-size: 11px;")
        prev_l.addWidget(self.preview_lbl, 1)

        self.preview_info = QLabel("")
        self.preview_info.setAlignment(Qt.AlignCenter)
        self.preview_info.setWordWrap(True)
        self.preview_info.setStyleSheet("color: #dbe4f0; font-size: 11px; font-weight: 600; border: none;")
        prev_l.addWidget(self.preview_info)
        splitter.addWidget(prev_box)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([205, 515, 240])
        root.addWidget(splitter, 1)

        # حقل اسم الملف في وضع الحفظ
        self.save_name_edit = None
        if self._mode == "save_file":
            save_row = QHBoxLayout()
            save_row.setSpacing(6)
            lbl_sn = QLabel("اسم الملف:")
            lbl_sn.setStyleSheet("color: #dbe4f0; font-size: 12px; font-weight: 700;")
            self.save_name_edit = QLineEdit(self._default_name)
            self.save_name_edit.setFixedHeight(28)
            self.save_name_edit.setLayoutDirection(Qt.LeftToRight)
            self.save_name_edit.returnPressed.connect(self._accept_selected)
            self.save_name_edit.textChanged.connect(lambda t: self.btn_open.setEnabled(bool(str(t or "").strip())))
            save_row.addWidget(lbl_sn)
            save_row.addWidget(self.save_name_edit, 1)
            root.addLayout(save_row)

        # الشريط السفلي
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        init_status = "اختيار المجلد الحالي أو مجلد محدّد" if self._mode == "select_dir" else ("اكتب اسم الملف أو اختر ملفًا" if self._mode == "save_file" else "لم يُحدّد أي عنصر")
        self.status_lbl = QLabel(init_status)
        self.status_lbl.setStyleSheet("color: #9aa4b8; font-size: 11px; font-weight: 600;")
        bottom.addWidget(self.status_lbl, 1)

        if self._multi:
            btn_sel_all = QPushButton("تحديد الكل")
            btn_sel_all.setFixedHeight(28)
            set_widget_variant(btn_sel_all, "secondary")
            btn_sel_all.clicked.connect(self._select_all_images)
            bottom.addWidget(btn_sel_all)

        btn_native = QPushButton("نافذة النظام")
        btn_native.setFixedHeight(28)
        set_widget_variant(btn_native, "secondary")
        btn_native.setToolTip("الانتقال مؤقتًا لنافذة النظام الافتراضية")
        btn_native.clicked.connect(self._fallback_to_native)
        bottom.addWidget(btn_native)

        primary_txt = "اختيار المجلد" if self._mode == "select_dir" else ("حفظ" if self._mode == "save_file" else "فتح")
        self.btn_open = QPushButton(primary_txt)
        self.btn_open.setFixedHeight(28)
        self.btn_open.setMinimumWidth(96 if self._mode == "select_dir" else 84)
        self.btn_open.setEnabled(self._mode == "select_dir" or (self._mode == "save_file" and bool(self._default_name)))
        self.btn_open.setDefault(True)
        set_widget_variant(self.btn_open, "primary")
        self.btn_open.clicked.connect(self._accept_selected)
        bottom.addWidget(self.btn_open)

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.setFixedHeight(28)
        btn_cancel.setMinimumWidth(72)
        set_widget_variant(btn_cancel, "secondary")
        btn_cancel.clicked.connect(self.reject)
        bottom.addWidget(btn_cancel)
        root.addLayout(bottom)

    def _apply_list_view_metrics(self):
        if self._view_mode == "grid":
            self.file_list.setViewMode(QListWidget.IconMode)
            self.file_list.setIconSize(QSize(self._thumb_px, self._thumb_px))
            self.file_list.setGridSize(QSize(self._thumb_px + 26, self._thumb_px + 48))
            self.file_list.setSpacing(6)
        else:
            self.file_list.setViewMode(QListWidget.ListMode)
            self.file_list.setIconSize(QSize(40, 40))
            self.file_list.setGridSize(QSize())
            self.file_list.setSpacing(2)

    def _stop_thumb_thread(self):
        t = self._thumb_thread
        if t is not None:
            self._thumb_thread = None
            try:
                t.thumbReady.disconnect()
            except Exception:
                pass
            if t.isRunning():
                t.requestInterruption()
                t.wait(400)

    def _set_view_mode(self, mode):
        self._view_mode = "list" if mode == "list" else "grid"
        self.btn_view_grid.setChecked(self._view_mode == "grid")
        self.btn_view_list.setChecked(self._view_mode == "list")
        self._apply_list_view_metrics()
        self._populate_current_dir()

    def _set_thumb_size(self, px):
        self._thumb_px = int(px)
        for v, b in self._size_btns.items():
            b.setChecked(v == self._thumb_px)
        self._rebuild_placeholder_icon()
        if self._view_mode == "grid":
            self._apply_list_view_metrics()
            self._populate_current_dir()

    def _on_place_clicked(self, item):
        p = item.data(Qt.UserRole)
        if p and os.path.isdir(p):
            self._navigate_to(p)

    def _on_path_entered(self):
        raw = self.path_edit.text().strip()
        if os.path.isdir(raw):
            self._navigate_to(raw)
        else:
            self.path_edit.setText(self._cur_dir)

    def _go_back(self):
        if self._history:
            prev = self._history.pop()
            if os.path.isdir(prev):
                self._navigate_to(prev, push_history=False)

    def _go_up(self):
        parent = os.path.dirname(os.path.abspath(self._cur_dir))
        if parent and parent != os.path.abspath(self._cur_dir) and os.path.isdir(parent):
            self._navigate_to(parent)

    def _navigate_to(self, path, push_history=True):
        target = _resolve_existing_dir(path)
        if not target:
            return
        if push_history and self._cur_dir and os.path.abspath(self._cur_dir) != os.path.abspath(target):
            self._history.append(self._cur_dir)
        self._cur_dir = target
        self.path_edit.setText(target)
        self.btn_back.setEnabled(bool(self._history))
        self.filter_edit.blockSignals(True)
        self.filter_edit.clear()
        self.filter_edit.blockSignals(False)
        self._populate_current_dir()

    def _populate_current_dir(self):
        self._stop_thumb_thread()
        self._generation += 1
        gen = self._generation
        self.file_list.clear()
        self.preview_lbl.setPixmap(QPixmap())
        self.preview_lbl.setText("اختر عنصرًا للمعاينة")
        self.preview_info.setText("")
        if self._mode == "select_dir":
            self.status_lbl.setText(self._cur_dir)
            self.btn_open.setEnabled(True)
        elif self._mode == "save_file":
            self.status_lbl.setText(self._cur_dir)
            self.btn_open.setEnabled(bool(self.save_name_edit and self.save_name_edit.text().strip()))
        else:
            self.status_lbl.setText("لم يُحدّد أي عنصر")
            self.btn_open.setEnabled(False)

        dirs = []
        files = []
        try:
            with os.scandir(self._cur_dir) as it:
                for entry in it:
                    name = entry.name
                    if name.startswith("."):
                        continue
                    try:
                        if entry.is_dir():
                            dirs.append((name, entry.path))
                        elif self._mode != "select_dir" and entry.is_file():
                            ext = os.path.splitext(name)[1].lower()
                            if self._exts is None or ext in self._exts:
                                files.append((name, entry.path))
                    except Exception:
                        continue
        except Exception:
            self.status_lbl.setText("تعذّرت قراءة محتويات المجلد")
            return

        dirs.sort(key=lambda x: _ib_natural_key(x[0]))
        files.sort(key=lambda x: _ib_natural_key(x[0]))

        for name, full in dirs:
            item = QListWidgetItem(self._folder_icon, name)
            item.setData(Qt.UserRole, full)
            item.setData(Qt.UserRole + 1, "dir")
            item.setToolTip(full)
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop if self._view_mode == "grid" else Qt.AlignVCenter | Qt.AlignRight)
            self.file_list.addItem(item)

        thumb_jobs = []
        for name, full in files:
            ext = os.path.splitext(name)[1].lower()
            is_img = ext in _DEFAULT_IMG_EXTS
            row_idx = self.file_list.count()
            ic = self._placeholder_icon if is_img else self._file_icon
            item = QListWidgetItem(ic, name)
            item.setData(Qt.UserRole, full)
            item.setData(Qt.UserRole + 1, "img" if is_img else "file")
            item.setToolTip(full)
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop if self._view_mode == "grid" else Qt.AlignVCenter | Qt.AlignRight)
            self.file_list.addItem(item)
            if is_img:
                thumb_jobs.append((row_idx, full))

        if thumb_jobs:
            load_px = self._thumb_px if self._view_mode == "grid" else 48
            t = _ThumbnailLoaderThread(gen, thumb_jobs, load_px, parent=self)
            t.thumbReady.connect(self._on_thumb_ready)
            self._thumb_thread = t
            t.start()
        if self._mode == "select_dir":
            self._update_folder_preview(self._cur_dir)

    def _on_thumb_ready(self, gen, row_idx, qimg):
        if gen != self._generation or qimg is None or qimg.isNull():
            return
        it = self.file_list.item(row_idx)
        if it is not None:
            it.setIcon(QIcon(QPixmap.fromImage(qimg)))

    def _apply_filter(self, text):
        q = str(text or "").strip().lower()
        for i in range(self.file_list.count()):
            it = self.file_list.item(i)
            it.setHidden(bool(q) and q not in it.text().lower())

    def _selected_file_paths(self):
        out = []
        for it in self.file_list.selectedItems():
            if it.data(Qt.UserRole + 1) in ("img", "file"):
                out.append(it.data(Qt.UserRole))
        return out

    def _selected_image_paths(self):
        return self._selected_file_paths()

    def _selected_dir_path(self):
        for it in self.file_list.selectedItems():
            if it.data(Qt.UserRole + 1) == "dir":
                return it.data(Qt.UserRole)
        return self._cur_dir

    def _on_selection_changed(self):
        if self._mode == "select_dir":
            d_path = self._selected_dir_path()
            self.status_lbl.setText(d_path)
            self.btn_open.setEnabled(True)
            self._update_folder_preview(d_path)
            return
        paths = self._selected_file_paths()
        if self._mode == "save_file":
            if paths and self.save_name_edit is not None:
                self.save_name_edit.setText(os.path.basename(paths[-1]))
            self.btn_open.setEnabled(bool(self.save_name_edit and self.save_name_edit.text().strip()))
            if paths:
                self._update_any_preview(paths[-1])
            return
        self.btn_open.setEnabled(bool(paths))
        if not paths:
            self.status_lbl.setText("لم يُحدّد أي ملف")
            return
        if len(paths) == 1:
            self.status_lbl.setText(os.path.basename(paths[0]))
        else:
            self.status_lbl.setText(f"محدّد: {len(paths)} ملفات")
        self._update_any_preview(paths[-1])

    def _update_any_preview(self, path):
        if not path or not os.path.isfile(path):
            return
        ext = os.path.splitext(path)[1].lower()
        if ext in _DEFAULT_IMG_EXTS:
            self._update_large_preview(path)
            return
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                snippet = "".join(f.readline() for _ in range(24)).strip()
            self.preview_lbl.setPixmap(QPixmap())
            self.preview_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            self.preview_lbl.setWordWrap(True)
            self.preview_lbl.setText(snippet[:900] if snippet else "(ملف فارغ أو ثنائي)")
            fsize = _ib_format_size(os.path.getsize(path))
            self.preview_info.setText(f"{os.path.basename(path)}\n{fsize}".strip())
        except Exception:
            self.preview_lbl.setText("تعذّرت معاينة الملف")

    def _update_folder_preview(self, folder_path):
        if not folder_path or not os.path.isdir(folder_path):
            return
        sub_cnt = 0
        img_paths = []
        file_cnt = 0
        try:
            with os.scandir(folder_path) as it:
                for entry in it:
                    if entry.name.startswith("."):
                        continue
                    try:
                        if entry.is_dir():
                            sub_cnt += 1
                        elif entry.is_file():
                            file_cnt += 1
                            if os.path.splitext(entry.name)[1].lower() in _DEFAULT_IMG_EXTS:
                                img_paths.append(entry.path)
                    except Exception:
                        continue
        except Exception:
            self.preview_lbl.setPixmap(QPixmap())
            self.preview_lbl.setText("تعذّرت قراءة المجلد")
            return
        img_paths.sort(key=_ib_natural_key)
        sample = img_paths[:4]
        self.preview_lbl.setAlignment(Qt.AlignCenter)
        if sample:
            cw, ch = 220, 220
            collage = QImage(cw, ch, QImage.Format_ARGB32_Premultiplied)
            collage.fill(QColor("#11131a"))
            cp = QPainter(collage)
            cp.setRenderHint(QPainter.SmoothPixmapTransform, True)
            cells = [QRectF(4, 4, cw - 8, ch - 8)] if len(sample) == 1 else [
                QRectF(4, 4, cw / 2 - 6, ch / 2 - 6),
                QRectF(cw / 2 + 2, 4, cw / 2 - 6, ch / 2 - 6),
                QRectF(4, ch / 2 + 2, cw / 2 - 6, ch / 2 - 6),
                QRectF(cw / 2 + 2, ch / 2 + 2, cw / 2 - 6, ch / 2 - 6),
            ]
            for sp, crect in zip(sample, cells):
                try:
                    rd = QImageReader(sp)
                    rd.setAutoTransform(True)
                    osz = rd.size()
                    if osz.isValid() and osz.width() > 0 and osz.height() > 0:
                        sc = min(crect.width() / float(osz.width()), crect.height() / float(osz.height()))
                        rd.setScaledSize(QSize(max(1, int(round(osz.width() * sc))), max(1, int(round(osz.height() * sc)))))
                    im = rd.read()
                    if not im.isNull():
                        sw, sh = float(im.width()), float(im.height())
                        sc = min(crect.width() / max(1.0, sw), crect.height() / max(1.0, sh))
                        dw, dh = sw * sc, sh * sc
                        dx = crect.left() + (crect.width() - dw) * 0.5
                        dy = crect.top() + (crect.height() - dh) * 0.5
                        cp.drawImage(QRectF(dx, dy, dw, dh), im)
                except Exception:
                    continue
            cp.end()
            self.preview_lbl.setText("")
            self.preview_lbl.setPixmap(QPixmap.fromImage(collage))
        else:
            self.preview_lbl.setPixmap(QPixmap())
            self.preview_lbl.setText("مجلد بدون صور مباشرة")
        name_d = os.path.basename(os.path.normpath(folder_path)) or folder_path
        self.preview_info.setText(f"{name_d}\nمجلدات فرعية: {sub_cnt}  |  صور: {len(img_paths)}  |  ملفات: {file_cnt}")

    def _update_large_preview(self, path):
        if not path or not os.path.isfile(path):
            return
        try:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            orig_sz = reader.size()
            w_o, h_o = (orig_sz.width(), orig_sz.height()) if orig_sz.isValid() else (0, 0)
            max_w = max(160, self.preview_lbl.width() - 12)
            max_h = max(160, self.preview_lbl.height() - 12)
            if w_o > 0 and h_o > 0:
                sc = min(max_w / float(w_o), max_h / float(h_o))
                reader.setScaledSize(QSize(max(1, int(round(w_o * sc))), max(1, int(round(h_o * sc)))))
            img = reader.read()
            if not img.isNull():
                pm = QPixmap.fromImage(img)
                if img.hasAlphaChannel():
                    bg = QPixmap(pm.size())
                    bg.fill(Qt.transparent)
                    bp = QPainter(bg)
                    _ib_draw_checkerboard(bp, QRectF(0, 0, pm.width(), pm.height()), cell=8)
                    bp.drawPixmap(0, 0, pm)
                    bp.end()
                    pm = bg
                self.preview_lbl.setText("")
                self.preview_lbl.setPixmap(pm)
            fsize = _ib_format_size(os.path.getsize(path))
            dim_txt = f"{w_o} × {h_o} px" if (w_o > 0 and h_o > 0) else ""
            self.preview_info.setText(f"{os.path.basename(path)}\n{dim_txt}   {fsize}".strip())
        except Exception:
            self.preview_lbl.setText("تعذّرت المعاينة")

    def _on_item_double_clicked(self, item):
        kind = item.data(Qt.UserRole + 1)
        path = item.data(Qt.UserRole)
        if kind == "dir":
            self._navigate_to(path)
        elif kind in ("img", "file"):
            if self._mode == "save_file" and self.save_name_edit is not None:
                self.save_name_edit.setText(os.path.basename(path))
                self._accept_selected()
            elif self._mode != "select_dir":
                self._selected_result = [path]
                self.accept()

    def _select_all_images(self):
        self.file_list.clearSelection()
        for i in range(self.file_list.count()):
            it = self.file_list.item(i)
            if not it.isHidden() and it.data(Qt.UserRole + 1) in ("img", "file"):
                it.setSelected(True)

    def _accept_selected(self):
        if self._mode == "select_dir":
            self._selected_result = [self._selected_dir_path()]
            self.accept()
            return
        if self._mode == "save_file":
            raw_name = (self.save_name_edit.text().strip() if self.save_name_edit else "")
            if not raw_name:
                return
            out_path = raw_name if os.path.isabs(raw_name) else os.path.join(self._cur_dir, raw_name)
            if self._exts and os.path.splitext(out_path)[1].lower() not in self._exts:
                out_path += self._exts[0]
            if os.path.exists(out_path):
                ans = QMessageBox.question(
                    self, "تأكيد الاستبدال",
                    f"الملف «{os.path.basename(out_path)}» موجود مسبقًا. هل تريد استبداله؟",
                    QMessageBox.Yes | QMessageBox.No,
                )
                if ans != QMessageBox.Yes:
                    return
            self._selected_result = [out_path]
            self.accept()
            return
        paths = self._selected_file_paths()
        if not paths:
            return
        self._selected_result = paths
        self.accept()

    def _fallback_to_native(self):
        self._use_native_fallback = True
        self.reject()

    def selected_files(self):
        return list(self._selected_result)

    def done(self, r):
        self._stop_thumb_thread()
        super().done(r)

    def closeEvent(self, event):
        self._stop_thumb_thread()
        super().closeEvent(event)


ImageBrowserDialog = MutarrisFileDialog


def _build_ext_filter(extensions, fallback_label="كل الملفات"):
    if not extensions:
        return f"{fallback_label} (*.*)"
    pats = " ".join(f"*{e}" for e in extensions)
    return f"الملفات المدعومة ({pats});;كل الملفات (*.*)"


def pick_image_file(parent=None, title="اختر صورة", start_dir="", extensions=None):
    dlg = MutarrisFileDialog(parent=parent, title=title, start_dir=start_dir, mode="open_images", multi=False, extensions=extensions)
    res = dlg.exec_()
    if dlg._use_native_fallback:
        flt = _build_ext_filter(extensions or _DEFAULT_IMG_EXTS, "ملفات الصور")
        path, _ = QFileDialog.getOpenFileName(parent, title, start_dir or os.path.expanduser("~"), flt)
        return path or ""
    if res == QDialog.Accepted:
        files = dlg.selected_files()
        return files[0] if files else ""
    return ""


def pick_image_files(parent=None, title="اختر صورًا", start_dir="", extensions=None):
    dlg = MutarrisFileDialog(parent=parent, title=title, start_dir=start_dir, mode="open_images", multi=True, extensions=extensions)
    res = dlg.exec_()
    if dlg._use_native_fallback:
        flt = _build_ext_filter(extensions or _DEFAULT_IMG_EXTS, "ملفات الصور")
        files, _ = QFileDialog.getOpenFileNames(parent, title, start_dir or os.path.expanduser("~"), flt)
        return list(files or [])
    if res == QDialog.Accepted:
        return dlg.selected_files()
    return []


def pick_open_file(parent=None, title="اختر ملفًا", start_dir="", extensions=None, filter_str=""):
    dlg = MutarrisFileDialog(parent=parent, title=title, start_dir=start_dir, mode="open_files", multi=False, extensions=extensions)
    res = dlg.exec_()
    if dlg._use_native_fallback:
        flt = filter_str or _build_ext_filter(extensions)
        path, _ = QFileDialog.getOpenFileName(parent, title, start_dir or os.path.expanduser("~"), flt)
        return path or ""
    if res == QDialog.Accepted:
        files = dlg.selected_files()
        return files[0] if files else ""
    return ""


def pick_open_files(parent=None, title="اختر ملفات", start_dir="", extensions=None, filter_str=""):
    dlg = MutarrisFileDialog(parent=parent, title=title, start_dir=start_dir, mode="open_files", multi=True, extensions=extensions)
    res = dlg.exec_()
    if dlg._use_native_fallback:
        flt = filter_str or _build_ext_filter(extensions)
        files, _ = QFileDialog.getOpenFileNames(parent, title, start_dir or os.path.expanduser("~"), flt)
        return list(files or [])
    if res == QDialog.Accepted:
        return dlg.selected_files()
    return []


def pick_directory(parent=None, title="اختر مجلدًا", start_dir=""):
    dlg = MutarrisFileDialog(parent=parent, title=title, start_dir=start_dir, mode="select_dir")
    res = dlg.exec_()
    if dlg._use_native_fallback:
        d = QFileDialog.getExistingDirectory(parent, title, start_dir or os.path.expanduser("~"))
        return d or ""
    if res == QDialog.Accepted:
        files = dlg.selected_files()
        return files[0] if files else ""
    return ""


def pick_save_file(parent=None, title="حفظ ملف", start_dir="", default_name="", extensions=None, filter_str=""):
    dlg = MutarrisFileDialog(parent=parent, title=title, start_dir=start_dir, mode="save_file", extensions=extensions, default_name=default_name)
    res = dlg.exec_()
    if dlg._use_native_fallback:
        flt = filter_str or _build_ext_filter(extensions)
        init_p = os.path.join(start_dir or os.path.expanduser("~"), default_name or "")
        path, _ = QFileDialog.getSaveFileName(parent, title, init_p, flt)
        return path or ""
    if res == QDialog.Accepted:
        files = dlg.selected_files()
        return files[0] if files else ""
    return ""




