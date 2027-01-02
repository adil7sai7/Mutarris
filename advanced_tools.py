# -*- coding: utf-8 -*-
"""
أدوات متقدمة لبرنامج المُطَرِّس (للمانغا فقط):
1. تنظيف الصور وتصحيح التباين (يبقى الأصل محفوظًا مع دعم التراجع).
2. قاموس مصطلحات وأسماء العمل (محفوظ لكل مجلد مانغا، مع فحص وتوحيد الفصل).
3. التدقيق السريع للفصل (تحرير موحّد لكل فقاعات الفصل مع معاينة وتنبيهات).
4. حزمة إعدادات الفريق (تصدير واستيراد ملف واحد يضم القوالب والخطوط والشعار والقاموس).
5. ترتيب وتخصيص أدوات الشريط العلوي وقائمة «متقدم».
"""

import difflib
import html
import json
import math
import os
import re
import sys
import time
import zipfile
from xml.sax.saxutils import escape as _xml_escape

import cv2
import numpy as np
from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PyQt5.QtGui import QBrush, QColor, QFont, QFontMetrics, QImage, QPainter, QPen, QPixmap, QTextDocument, QTextOption
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QRadioButton,
    QSizePolicy,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ui_theme import (
    FilterableHeaderView,
    configure_spinbox,
    confirm_ai_first_use,
    get_last_dialog_dir,
    install_rtl_button_icon_fix,
    make_japanese_font,
    remember_dialog_dir,
    set_widget_variant,
    show_column_filter_menu,
    svg_icon,
)

CONFIG_DIR = os.path.expanduser("~/.config/Mutarris")
GLOBAL_GLOSSARY_PATH = os.path.join(CONFIG_DIR, "global_glossary.json")
GLOSSARIES_STORE_PATH = os.path.join(CONFIG_DIR, "glossaries.json")
DEFAULT_GLOSSARY_NAME = "عام"
TOOLBAR_CONFIG_PATH = os.path.join(CONFIG_DIR, "toolbar_config.json")
GLOSSARY_FILENAME = ".mutarris_glossary.json"

DEFAULT_LEVELS_CFG = {
    "black": 0,
    "white": 255,
    "gamma": 1.0,
    "desaturate": False,
    "sharpen": 0,
}

LEVELS_PRESETS = [
    ("الأصل دون تعديل", {"black": 0, "white": 255, "gamma": 1.0, "desaturate": False, "sharpen": 0}),
    ("تنظيف خفيف", {"black": 12, "white": 242, "gamma": 1.0, "desaturate": False, "sharpen": 10}),
    ("تنظيف قياسي للمانغا", {"black": 24, "white": 232, "gamma": 0.95, "desaturate": True, "sharpen": 20}),
    ("تباين قوي للورق المصفرّ", {"black": 38, "white": 218, "gamma": 0.90, "desaturate": True, "sharpen": 30}),
]

TOOLBAR_DEFAULT_ITEMS = [
    {"id": "basic_tools", "label": "أزرار التراجع والتكبير", "shortcut": "Ctrl+Z / + / -", "default_pinned": False},
    {"id": "select", "label": "أداة التحديد", "shortcut": "V", "default_pinned": True},
    {"id": "pan", "label": "أداة اليد", "shortcut": "H", "default_pinned": True},
    {"id": "compare", "label": "الخط الفاصل قبل / بعد", "shortcut": "C", "default_pinned": True},
    {"id": "show_original", "label": "عرض الصفحة الأصلية", "shortcut": "O", "default_pinned": True},
    {"id": "bleach_brush", "label": "فرشاة التبييض", "shortcut": "B", "default_pinned": True},
    {"id": "bleach_eraser", "label": "ممحاة التبييض", "shortcut": "E", "default_pinned": True},
    {"id": "inpaint_brush", "label": "موسّعة الترميم", "shortcut": "Shift+B", "default_pinned": True},
    {"id": "inpaint_eraser", "label": "مساحة الترميم", "shortcut": "Shift+E", "default_pinned": True},
    {"id": "inpaint_direct", "label": "الترميم المباشر", "shortcut": "R", "default_pinned": True},
    {"id": "quick_clean_box", "label": "مربع تنظيف ذكي", "shortcut": "Q", "default_pinned": True},
    {"id": "clone_stamp", "label": "فرشاة الاستنساخ", "shortcut": "S", "default_pinned": True},
    {"id": "modesty_brush", "label": "فرشاة الستر", "shortcut": "M", "default_pinned": True},
    {"id": "modesty_eraser", "label": "ممحاة الستر", "shortcut": "Shift+M", "default_pinned": True},
    {"id": "ai_region", "label": "أداة المنطقة الذكية", "shortcut": "A", "default_pinned": True},
    {"id": "ai_fullpage", "label": "ضبط آلي للصفحة", "shortcut": "", "default_pinned": True},
    {"id": "free_text_tool", "label": "إضافة نص حر سريع", "shortcut": "T", "default_pinned": True},
    {"id": "insert_image", "label": "إضافة صورة على الصفحة", "shortcut": "", "default_pinned": True},
    {"id": "find_replace", "label": "بحث واستبدال في النصوص", "shortcut": "Ctrl+F", "default_pinned": True},
]

_TOOLBAR_ITEMS_MAP = {it["id"]: it for it in TOOLBAR_DEFAULT_ITEMS}
_TANWEEN_AFTER_ALIF_RE = re.compile(r"([\u0621-\u064A])\u0627\u064B")


def _atomic_write_json(path: str, payload):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def _bgr_to_qpixmap(img_bgr: np.ndarray) -> QPixmap:
    if img_bgr is None or img_bgr.size == 0:
        return QPixmap()
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


def _read_bgr_unicode(file_path: str):
    if not file_path or not os.path.exists(file_path):
        return None
    try:
        with open(file_path, "rb") as f:
            buf = bytearray(f.read())
        return cv2.imdecode(np.asarray(buf, dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None


# ===========================================================================
# 1. تنظيف الصور وتصحيح التباين (Levels & Contrast)
# ===========================================================================

def normalize_levels_cfg(cfg) -> dict:
    if not isinstance(cfg, dict):
        return dict(DEFAULT_LEVELS_CFG)
    try:
        black = max(0, min(120, int(round(float(cfg.get("black", 0))))))
    except Exception:
        black = 0
    try:
        white = max(135, min(255, int(round(float(cfg.get("white", 255))))))
    except Exception:
        white = 255
    if white <= black + 5:
        white = min(255, black + 10)
    try:
        gamma = max(0.50, min(2.00, float(cfg.get("gamma", 1.0))))
    except Exception:
        gamma = 1.0
    desaturate = bool(cfg.get("desaturate", False))
    try:
        sharpen = max(0, min(100, int(round(float(cfg.get("sharpen", 0))))))
    except Exception:
        sharpen = 0
    return {
        "black": black,
        "white": white,
        "gamma": round(gamma, 2),
        "desaturate": desaturate,
        "sharpen": sharpen,
    }


def is_levels_active(cfg) -> bool:
    c = normalize_levels_cfg(cfg)
    return (
        c["black"] != 0
        or c["white"] != 255
        or abs(c["gamma"] - 1.0) > 0.01
        or c["desaturate"]
        or c["sharpen"] > 0
    )


def apply_manga_levels_bgr(img_bgr: np.ndarray, cfg) -> np.ndarray:
    """تطبيق تنظيف الصفحات الخام (إزالة اصفرار، رفع البياض، تعميق الحبر، حدة خفيفة)."""
    if img_bgr is None or img_bgr.size == 0:
        return img_bgr
    c = normalize_levels_cfg(cfg)
    if not is_levels_active(c):
        return img_bgr

    out = img_bgr
    if c["desaturate"]:
        gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        out = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    black = float(c["black"])
    white = float(c["white"])
    gamma = max(0.50, min(2.00, float(c["gamma"])))
    if black > 0 or white < 255 or abs(gamma - 1.0) > 0.01:
        denom = max(1.0, white - black)
        vals = np.arange(256, dtype=np.float32)
        norm = np.clip((vals - black) / denom, 0.0, 1.0)
        lut = np.clip(np.power(norm, 1.0 / gamma) * 255.0, 0.0, 255.0).astype(np.uint8)
        out = cv2.LUT(out, lut)

    if c["sharpen"] > 0:
        amount = (float(c["sharpen"]) / 100.0) * 0.9
        blur = cv2.GaussianBlur(out, (0, 0), 1.1)
        out = cv2.addWeighted(out, 1.0 + amount, blur, -amount, 0.0)

    return np.ascontiguousarray(out)


class _BeforeAfterPreviewWidget(QWidget):
    """معاينة قبل/بعد مع خط فاصل عمودي قابل للسحب يمينًا ويسارًا مثل أداة المقارنة في المعرض."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 380)
        self.setCursor(Qt.SplitHCursor)
        self.setMouseTracking(True)
        self._orig_pm = QPixmap()
        self._clean_pm = QPixmap()
        self._split_ratio = 0.5
        self._dragging = False

    def set_pixmaps(self, orig_pm: QPixmap, clean_pm: QPixmap):
        self._orig_pm = orig_pm if orig_pm is not None else QPixmap()
        self._clean_pm = clean_pm if clean_pm is not None else QPixmap()
        self.update()

    def _image_target_rect(self) -> QRectF:
        pm = self._clean_pm if not self._clean_pm.isNull() else self._orig_pm
        if pm.isNull():
            return QRectF()
        ww, wh = float(self.width()), float(self.height())
        pw, ph = float(pm.width()), float(pm.height())
        if pw <= 0 or ph <= 0 or ww <= 0 or wh <= 0:
            return QRectF()
        scale = min((ww - 8.0) / pw, (wh - 8.0) / ph)
        tw, th = pw * scale, ph * scale
        return QRectF((ww - tw) * 0.5, (wh - th) * 0.5, tw, th)

    def _update_ratio_from_x(self, x: float):
        tr = self._image_target_rect()
        if tr.width() <= 1.0:
            return
        self._split_ratio = max(0.0, min(1.0, (x - tr.left()) / tr.width()))
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._update_ratio_from_x(float(event.x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._update_ratio_from_x(float(event.x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._split_ratio = 0.5
            self.update()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        bg_r = QRectF(self.rect())
        p.setBrush(QColor("#0e1016"))
        p.setPen(QPen(QColor("#2b3042"), 1.0))
        p.drawRoundedRect(bg_r.adjusted(0.5, 0.5, -0.5, -0.5), 6.0, 6.0)

        tr = self._image_target_rect()
        if tr.isEmpty():
            p.setPen(QColor("#94a3b8"))
            p.drawText(bg_r, Qt.AlignCenter, "لا توجد صفحة مفتوحة حاليًّا.")
            p.end()
            return

        # رسم الصورة بعد التنظيف كاملةً
        if not self._clean_pm.isNull():
            p.drawPixmap(tr, self._clean_pm, QRectF(self._clean_pm.rect()))

        split_x = tr.left() + tr.width() * self._split_ratio

        # قصّ ورسم الصورة الأصلية على يسار الخط الفاصل
        if not self._orig_pm.isNull() and split_x > tr.left() + 0.5:
            p.save()
            p.setClipRect(QRectF(tr.left(), tr.top(), split_x - tr.left(), tr.height()))
            p.drawPixmap(tr, self._orig_pm, QRectF(self._orig_pm.rect()))
            p.restore()

        # الخط الفاصل العمودي والمقبض
        p.setPen(QPen(QColor(0, 0, 0, 175), 4.0))
        p.drawLine(QPointF(split_x, tr.top()), QPointF(split_x, tr.bottom()))
        p.setPen(QPen(QColor("#22d3ee"), 2.0))
        p.drawLine(QPointF(split_x, tr.top()), QPointF(split_x, tr.bottom()))

        cy = tr.center().y()
        handle_r = 13.0
        p.setPen(QPen(QColor("#a5f3fc"), 1.8))
        p.setBrush(QBrush(QColor(14, 116, 144, 235)))
        p.drawEllipse(QPointF(split_x, cy), handle_r, handle_r)
        p.setPen(QPen(QColor("#ffffff"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(split_x - 3.5, cy - 3.5), QPointF(split_x - 7.0, cy))
        p.drawLine(QPointF(split_x - 7.0, cy), QPointF(split_x - 3.5, cy + 3.5))
        p.drawLine(QPointF(split_x + 3.5, cy - 3.5), QPointF(split_x + 7.0, cy))
        p.drawLine(QPointF(split_x + 7.0, cy), QPointF(split_x + 3.5, cy + 3.5))

        # شارتان صغيرتان واضحتان (الأصل | بعد التنظيف)
        f_lbl = QFont("Bahij Nassim", 10, QFont.Bold)
        p.setFont(f_lbl)
        r_before = QRectF(tr.left() + 8.0, tr.top() + 8.0, 58.0, 22.0)
        p.setPen(QPen(QColor("#64748b"), 1.0))
        p.setBrush(QColor(15, 23, 42, 210))
        p.drawRoundedRect(r_before, 5.0, 5.0)
        p.setPen(QColor("#e2e8f0"))
        p.drawText(r_before, Qt.AlignCenter, "الأصل")

        r_after = QRectF(tr.right() - 82.0, tr.top() + 8.0, 74.0, 22.0)
        p.setPen(QPen(QColor("#22d3ee"), 1.0))
        p.setBrush(QColor(12, 34, 44, 215))
        p.drawRoundedRect(r_after, 5.0, 5.0)
        p.setPen(QColor("#80deea"))
        p.drawText(r_after, Qt.AlignCenter, "بعد التنظيف")

        p.end()


class RawImageCleanDialog(QDialog):
    """نافذة تنظيف صفحات المانغا الخام وتصحيح التباين مع معاينة حيّة فورية."""

    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self.main_window = main_window
        self.setWindowTitle("تنظيف الصور وتصحيح التباين")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(720, 500)
        self.resize(820, 560)

        self._cur_path = None
        if getattr(main_window, "images_list", None) and 0 <= getattr(main_window, "current_index", -1) < len(main_window.images_list):
            self._cur_path = main_window.images_list[main_window.current_index]

        raw_full = _read_bgr_unicode(self._cur_path) if self._cur_path else None
        if raw_full is None and getattr(main_window, "orig_cv_img", None) is not None:
            raw_full = main_window.orig_cv_img.copy()
        self._preview_raw = self._resize_for_preview(raw_full, max_dim=700)
        self._preview_orig_pm = _bgr_to_qpixmap(self._preview_raw) if self._preview_raw is not None else QPixmap()

        init_cfg = {}
        if self._cur_path and hasattr(main_window, "page_levels_map"):
            init_cfg = main_window.page_levels_map.get(self._cur_path, {})
        self._cfg = normalize_levels_cfg(init_cfg)

        self._build_ui()
        self._load_cfg_into_controls(self._cfg)
        self._update_preview()
        install_rtl_button_icon_fix(self)

    @staticmethod
    def _resize_for_preview(img_bgr, max_dim=700):
        if img_bgr is None or img_bgr.size == 0:
            return None
        h, w = img_bgr.shape[:2]
        m = max(h, w)
        if m <= max_dim:
            return img_bgr.copy()
        scale = float(max_dim) / float(m)
        return cv2.resize(img_bgr, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        main_split = QHBoxLayout()
        main_split.setSpacing(12)

        # لوحة الإعدادات (يمين في RTL)
        ctrl_grp = QGroupBox("إعدادات التنظيف")
        ctrl_l = QVBoxLayout(ctrl_grp)
        ctrl_l.setSpacing(8)

        pre_lbl = QLabel("إعدادات جاهزة سريعة:")
        pre_lbl.setStyleSheet("color: #93c5fd; font-weight: 700;")
        ctrl_l.addWidget(pre_lbl)

        pre_grid = QVBoxLayout()
        pre_grid.setSpacing(4)
        for p_label, p_cfg in LEVELS_PRESETS:
            bp = QPushButton(p_label)
            bp.setFixedHeight(28)
            set_widget_variant(bp, "secondary")
            bp.clicked.connect(lambda _=False, c=p_cfg: self._apply_preset(c))
            pre_grid.addWidget(bp)
        ctrl_l.addLayout(pre_grid)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
        form.setFormAlignment(Qt.AlignRight | Qt.AlignTop)
        form.setSpacing(8)

        # النقطة السوداء
        b_row = QHBoxLayout()
        self.black_slider = QSlider(Qt.Horizontal)
        self.black_slider.setRange(0, 120)
        self.black_spin = QSpinBox()
        self.black_spin.setRange(0, 120)
        configure_spinbox(self.black_spin, min_w=54, height=24)
        self.black_slider.valueChanged.connect(self.black_spin.setValue)
        self.black_spin.valueChanged.connect(self.black_slider.setValue)
        self.black_spin.valueChanged.connect(self._on_controls_changed)
        b_row.addWidget(self.black_slider, 1)
        b_row.addWidget(self.black_spin)
        form.addRow("تعميق الأسود:", b_row)

        # النقطة البيضاء
        w_row = QHBoxLayout()
        self.white_slider = QSlider(Qt.Horizontal)
        self.white_slider.setRange(135, 255)
        self.white_spin = QSpinBox()
        self.white_spin.setRange(135, 255)
        configure_spinbox(self.white_spin, min_w=54, height=24)
        self.white_slider.valueChanged.connect(self.white_spin.setValue)
        self.white_spin.valueChanged.connect(self.white_slider.setValue)
        self.white_spin.valueChanged.connect(self._on_controls_changed)
        w_row.addWidget(self.white_slider, 1)
        w_row.addWidget(self.white_spin)
        form.addRow("تفتيح الأبيض:", w_row)

        # السطوع الوسطي (غاما)
        g_row = QHBoxLayout()
        self.gamma_slider = QSlider(Qt.Horizontal)
        self.gamma_slider.setRange(50, 200)
        self.gamma_spin = QDoubleSpinBox()
        self.gamma_spin.setRange(0.50, 2.00)
        self.gamma_spin.setSingleStep(0.05)
        self.gamma_spin.setDecimals(2)
        configure_spinbox(self.gamma_spin, min_w=62, height=24)
        self.gamma_slider.valueChanged.connect(lambda v: self.gamma_spin.setValue(v / 100.0))
        self.gamma_spin.valueChanged.connect(lambda v: self.gamma_slider.setValue(int(round(v * 100))))
        self.gamma_spin.valueChanged.connect(self._on_controls_changed)
        g_row.addWidget(self.gamma_slider, 1)
        g_row.addWidget(self.gamma_spin)
        form.addRow("توازن الوسط:", g_row)

        # الحدة
        s_row = QHBoxLayout()
        self.sharpen_slider = QSlider(Qt.Horizontal)
        self.sharpen_slider.setRange(0, 100)
        self.sharpen_spin = QSpinBox()
        self.sharpen_spin.setRange(0, 100)
        self.sharpen_spin.setSuffix("%")
        configure_spinbox(self.sharpen_spin, min_w=58, height=24)
        self.sharpen_slider.valueChanged.connect(self.sharpen_spin.setValue)
        self.sharpen_spin.valueChanged.connect(self.sharpen_slider.setValue)
        self.sharpen_spin.valueChanged.connect(self._on_controls_changed)
        s_row.addWidget(self.sharpen_slider, 1)
        s_row.addWidget(self.sharpen_spin)
        form.addRow("حدّة الحبر:", s_row)

        ctrl_l.addLayout(form)

        self.desat_cb = QCheckBox("إزالة الاصفرار وتحويل الصفحة إلى رمادي نقي")
        self.desat_cb.toggled.connect(self._on_controls_changed)
        ctrl_l.addWidget(self.desat_cb)

        hint_split = QLabel("اسحب الخط الفاصل داخل المعاينة يمينًا ويسارًا للمقارنة (نقرتان للتوسيط).")
        hint_split.setWordWrap(True)
        hint_split.setStyleSheet("color: #7dd3fc; font-size: 11px;")
        ctrl_l.addWidget(hint_split)
        ctrl_l.addStretch()

        main_split.addWidget(ctrl_grp, 2)

        # معاينة الصفحة (يسار في RTL) بخط فاصل قابل للسحب قبل / بعد
        prev_grp = QGroupBox("معاينة الصفحة (قبل / بعد)")
        prev_l = QVBoxLayout(prev_grp)
        self.preview_label = _BeforeAfterPreviewWidget(self)
        prev_l.addWidget(self.preview_label, 1)
        main_split.addWidget(prev_grp, 3)

        root.addLayout(main_split, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        btn_apply_page = QPushButton("تطبيق على الصفحة الحالية")
        btn_apply_page.setIcon(svg_icon("check", "#ffffff", 14))
        btn_apply_page.setIconSize(QSize(14, 14))
        btn_apply_page.setFixedHeight(30)
        set_widget_variant(btn_apply_page, "primary")
        btn_apply_page.clicked.connect(self._apply_current_page)

        btn_apply_all = QPushButton("تطبيق على الفصل كاملًا")
        btn_apply_all.setIcon(svg_icon("check-check", "#ffffff", 14))
        btn_apply_all.setIconSize(QSize(14, 14))
        btn_apply_all.setFixedHeight(30)
        set_widget_variant(btn_apply_all, "teal")
        btn_apply_all.clicked.connect(self._apply_all_pages)

        btn_reset = QPushButton("إعادة الأصل للصفحة")
        btn_reset.setIcon(svg_icon("rotate-ccw", "#e2e8f0", 14))
        btn_reset.setIconSize(QSize(14, 14))
        btn_reset.setFixedHeight(30)
        set_widget_variant(btn_reset, "secondary")
        btn_reset.clicked.connect(self._reset_current_page)

        btn_close = QPushButton("إغلاق")
        btn_close.setFixedHeight(30)
        set_widget_variant(btn_close, "secondary")
        btn_close.clicked.connect(self.reject)

        btn_row.addWidget(btn_apply_page)
        btn_row.addWidget(btn_apply_all)
        btn_row.addWidget(btn_reset)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

    def _load_cfg_into_controls(self, cfg):
        c = normalize_levels_cfg(cfg)
        for w in (self.black_spin, self.white_spin, self.gamma_spin, self.sharpen_spin, self.desat_cb):
            w.blockSignals(True)
        self.black_spin.setValue(c["black"])
        self.black_slider.setValue(c["black"])
        self.white_spin.setValue(c["white"])
        self.white_slider.setValue(c["white"])
        self.gamma_spin.setValue(c["gamma"])
        self.gamma_slider.setValue(int(round(c["gamma"] * 100)))
        self.sharpen_spin.setValue(c["sharpen"])
        self.sharpen_slider.setValue(c["sharpen"])
        self.desat_cb.setChecked(c["desaturate"])
        for w in (self.black_spin, self.white_spin, self.gamma_spin, self.sharpen_spin, self.desat_cb):
            w.blockSignals(False)

    def _read_cfg_from_controls(self) -> dict:
        return normalize_levels_cfg({
            "black": self.black_spin.value(),
            "white": self.white_spin.value(),
            "gamma": self.gamma_spin.value(),
            "desaturate": self.desat_cb.isChecked(),
            "sharpen": self.sharpen_spin.value(),
        })

    def _apply_preset(self, preset_cfg):
        self._load_cfg_into_controls(preset_cfg)
        self._on_controls_changed()

    def _on_controls_changed(self):
        self._cfg = self._read_cfg_from_controls()
        self._update_preview()

    def _update_preview(self):
        if self._preview_raw is None:
            return
        cleaned = apply_manga_levels_bgr(self._preview_raw, self._cfg)
        clean_pm = _bgr_to_qpixmap(cleaned)
        self.preview_label.set_pixmaps(self._preview_orig_pm, clean_pm)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_preview()

    def _apply_current_page(self):
        if not self._cur_path:
            return
        cfg = self._read_cfg_from_controls()
        if hasattr(self.main_window, "apply_page_levels"):
            self.main_window.apply_page_levels(cfg, all_pages=False)
        self.accept()

    def _apply_all_pages(self):
        if not getattr(self.main_window, "images_list", None):
            return
        cfg = self._read_cfg_from_controls()
        if hasattr(self.main_window, "apply_page_levels"):
            self.main_window.apply_page_levels(cfg, all_pages=True)
        self.accept()

    def _reset_current_page(self):
        self._load_cfg_into_controls(DEFAULT_LEVELS_CFG)
        self._on_controls_changed()
        if self._cur_path and hasattr(self.main_window, "apply_page_levels"):
            self.main_window.apply_page_levels(dict(DEFAULT_LEVELS_CFG), all_pages=False)


# ===========================================================================
# 2. قاموس مصطلحات وأسماء العمل (Series Glossary)
# ===========================================================================

def get_glossary_path(manga_root_dir: str = "", chapter_dir: str = "") -> str:
    if manga_root_dir and os.path.isdir(manga_root_dir):
        return os.path.join(manga_root_dir, GLOSSARY_FILENAME)
    if chapter_dir and os.path.isdir(chapter_dir):
        return os.path.join(chapter_dir, GLOSSARY_FILENAME)
    return GLOBAL_GLOSSARY_PATH


def normalize_glossary_entry(entry) -> dict:
    if not isinstance(entry, dict):
        return {"source": "", "arabic": "", "variants": [], "note": ""}
    src = str(entry.get("source", "") or "").strip()
    ar = str(entry.get("arabic", "") or "").strip()
    raw_vars = entry.get("variants", [])
    if isinstance(raw_vars, str):
        raw_vars = [v.strip() for v in re.split(r"[,،;؛]+", raw_vars) if v.strip()]
    elif isinstance(raw_vars, (list, tuple)):
        raw_vars = [str(v).strip() for v in raw_vars if str(v).strip()]
    else:
        raw_vars = []
    # استبعاد الصيغة المعتمدة نفسها من قائمة البدائل الخاطئة
    vars_clean = []
    for v in raw_vars:
        if v and v != ar and v not in vars_clean:
            vars_clean.append(v)
    note = str(entry.get("note", "") or "").strip()
    return {"source": src, "arabic": ar, "variants": vars_clean, "note": note}


def load_glossary(path: str) -> list:
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("entries", []) if isinstance(data, dict) else data
        if not isinstance(items, list):
            return []
        res = []
        for it in items:
            norm = normalize_glossary_entry(it)
            if norm["source"] or norm["arabic"]:
                res.append(norm)
        return res
    except Exception:
        return []


def save_glossary(path: str, entries: list) -> bool:
    clean = []
    for it in (entries or []):
        norm = normalize_glossary_entry(it)
        if norm["source"] or norm["arabic"]:
            clean.append(norm)
    payload = {
        "format": "Mutarris_Glossary",
        "version": "1.0",
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "entries": clean,
    }
    try:
        _atomic_write_json(path, payload)
        return True
    except Exception:
        return False


def format_glossary_for_prompt(entries: list, limit: int = 60) -> str:
    """تنسيق مصطلحات القاموس كفقرة عربية موجزة لإرسالها مع أوامر الترجمة."""
    lines = []
    for it in (entries or [])[:limit]:
        norm = normalize_glossary_entry(it)
        if norm["source"] and norm["arabic"]:
            line = f"- {norm['source']} => {norm['arabic']}"
            if norm["note"]:
                line += f" ({norm['note']})"
            lines.append(line)
    if not lines:
        return ""
    return "قاموس أسماء ومصطلحات العمل (التزم بها حرفيًّا في الترجمة):\n" + "\n".join(lines)


def _compile_tatweel_tolerant_pattern(term: str):
    """بناء نمط مطابقة يتجاهل علامات التطويل/المطّة (ـ) داخل الكلمة."""
    clean = str(term or "").replace("\u0640", "").strip()
    if not clean:
        return None
    parts = [re.escape(ch) for ch in clean]
    return re.compile(r"\u0640*".join(parts))


_AR_STOPWORDS = {
    "هذا", "هذه", "ذلك", "تلك", "الذي", "التي", "لكن", "ولكن", "على", "الى",
    "عن", "في", "من", "كان", "كانت", "يكون", "ليس", "ماذا", "لماذا", "كيف",
    "اين", "هنا", "هناك", "الان", "فقط", "نعم", "اجل", "كلا", "حتى", "منذ",
    "مثل", "غير", "بين", "حول", "قبل", "بعد", "عند", "تحت", "فوق", "امام",
    "خلف", "مع", "ثم", "او", "ام", "ان", "لا", "لم", "لن", "قد", "لقد", "بل",
}


def _norm_jp_for_glossary(s: str) -> str:
    """تطبيع النص المصدر للمقارنة (تحويل الكاتاكانا إلى هيراغانا وإزالة علامات الترقيم والمسافات)."""
    out = []
    for ch in str(s or "").lower():
        cp = ord(ch)
        if 0x30A1 <= cp <= 0x30F6:
            ch = chr(cp - 0x60)
        if ch.isspace() or ch in "・。、！？!?…「」『』()（）\"'.,;:ー〜~":
            continue
        out.append(ch)
    return "".join(out)


def _norm_ar_for_glossary(s: str) -> str:
    """تطبيع النص العربي بإزالة المطّات والتشكيل وتوحيد الألف والياء والتاء المربوطة."""
    t = re.sub(r"[\u0640\u064B-\u065F\u0670]", "", str(s or ""))
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    t = t.replace("ى", "ي").replace("ة", "ه")
    return t.strip()


def _ar_consonant_skeleton(w: str) -> str:
    if len(w) <= 1:
        return w
    return w[0] + re.sub(r"[اوي]", "", w[1:])


def _levenshtein_bounded(a: str, b: str, max_d: int = 2) -> int:
    if abs(len(a) - len(b)) > max_d:
        return max_d + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        row_min = i
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            val = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            cur.append(val)
            if val < row_min:
                row_min = val
        if row_min > max_d:
            return max_d + 1
        prev = cur
    return prev[-1]


def _strip_ar_proclitics(w_norm: str) -> list:
    cands = [w_norm]
    for pfx in ("وال", "فال", "بال", "كال", "لال", "ال"):
        if w_norm.startswith(pfx) and len(w_norm) - len(pfx) >= 3:
            cands.append(w_norm[len(pfx):])
            break
    else:
        for pfx in ("و", "ف", "ب", "ك", "ل"):
            if w_norm.startswith(pfx) and len(w_norm) - 1 >= 3:
                cands.append(w_norm[1:])
                break
    return cands


def find_glossary_issues(text: str, entries: list, source_text: str = "") -> list:
    """إرجاع التعارضات [(البديل_الخاطئ_أو_المصدر, الصيغة_المعتمدة)] بدقة عالية: بدائل مسجلة، فحص نص المصدر، والتشابه الإملائي."""
    if not text or not entries:
        return []
    issues = []
    seen = set()
    flagged_ar = set()
    text_norm = _norm_ar_for_glossary(text)
    src_raw = str(source_text or "")
    src_norm = _norm_jp_for_glossary(src_raw) if src_raw else ""
    ar_tokens = re.findall(r"[\u0621-\u064A\u0640\u064B-\u065F\u0670]+", text)

    for it in entries:
        norm = normalize_glossary_entry(it)
        ar = norm["arabic"]
        if not ar:
            continue
        ar_norm = _norm_ar_for_glossary(ar)
        ar_stem = ar_norm[2:] if (ar_norm.startswith("ال") and len(ar_norm) >= 5) else ar_norm
        entry_flagged = False

        # 1. البدائل الخاطئة المسجّلة صراحةً
        for bad in norm["variants"]:
            rx = _compile_tatweel_tolerant_pattern(bad)
            if rx is not None and rx.search(text) and (bad, ar) not in seen:
                seen.add((bad, ar))
                issues.append((bad, ar))
                entry_flagged = True

        # 2. التحقق من وجود المصطلح المعتمد إذا ظهر أصله في نص المصدر (يكتشف الترجمات المختلفة كليًّا مثل رب بدل حاكم)
        has_exact_ar = bool(ar_norm and ar_norm in text_norm) or bool(ar_stem and len(ar_stem) >= 3 and ar_stem in text_norm)
        src_term = norm.get("source", "")
        if not entry_flagged and src_term and src_norm and not has_exact_ar:
            st_norm = _norm_jp_for_glossary(src_term)
            has_kanji = any(0x4E00 <= ord(ch) <= 0x9FFF for ch in src_term)
            min_len = 1 if has_kanji else 2
            if (src_term in src_raw and len(src_term) >= min_len) or (len(st_norm) >= min_len and st_norm in src_norm):
                key = (f"الأصل «{src_term}»", ar)
                if key not in seen:
                    seen.add(key)
                    issues.append(key)
                    flagged_ar.add(ar)
                    entry_flagged = True

        # 3. الكشف الذكي عن الأخطاء الإملائية القريبة من الصيغة المعتمدة (مثل كزها بدل كازوها)
        if not entry_flagged and not has_exact_ar and ar not in flagged_ar and " " not in ar_stem and len(ar_stem) >= 4:
            ar_skel = _ar_consonant_skeleton(ar_stem)
            for tok in ar_tokens:
                tok_clean = re.sub(r"[\u0640\u064B-\u065F\u0670]", "", tok).strip()
                w_norm = _norm_ar_for_glossary(tok_clean)
                if len(w_norm) < 3 or w_norm in _AR_STOPWORDS:
                    continue
                matched = False
                for cand in _strip_ar_proclitics(w_norm):
                    if cand == ar_stem or len(cand) < 3 or cand in _AR_STOPWORDS:
                        continue
                    d = _levenshtein_bounded(cand, ar_stem, max_d=2)
                    if d > 2:
                        continue
                    ratio = difflib.SequenceMatcher(None, cand, ar_stem).ratio()
                    skel_match = (len(ar_stem) >= 5 and _ar_consonant_skeleton(cand) == ar_skel and ratio >= 0.66)
                    close_match = (
                        (len(ar_stem) <= 5 and d == 1 and ratio >= 0.72)
                        or (len(ar_stem) >= 6 and d <= 2 and ratio >= 0.70 and (cand[0] == ar_stem[0] or d == 1))
                    )
                    if close_match or skel_match:
                        key = (tok_clean, ar)
                        if key not in seen:
                            seen.add(key)
                            issues.append(key)
                        matched = True
                        break
                if matched:
                    break
    return issues


def apply_glossary_replacements(text: str, entries: list) -> str:
    """استبدال البدائل الخاطئة بالصيغة المعتمدة مع مطابقة النسخ الممطوطة (ـ)."""
    out = text or ""
    for it in (entries or []):
        norm = normalize_glossary_entry(it)
        ar = norm["arabic"]
        if not ar:
            continue
        for bad in norm["variants"]:
            rx = _compile_tatweel_tolerant_pattern(bad)
            if rx is not None:
                out = rx.sub(ar, out)
    return out


def load_glossaries_store() -> dict:
    """تحميل مخزن القواميس الموحّد (الأصل: «عام»، مع قواميس مخصّصة بالاسم)."""
    store = {"active": DEFAULT_GLOSSARY_NAME, "dictionaries": {DEFAULT_GLOSSARY_NAME: []}}
    if os.path.exists(GLOSSARIES_STORE_PATH):
        try:
            with open(GLOSSARIES_STORE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            raw_dicts = data.get("dictionaries", {}) if isinstance(data, dict) else {}
            dicts = {}
            if isinstance(raw_dicts, dict):
                for name, entries in raw_dicts.items():
                    n_clean = str(name or "").strip()
                    if not n_clean or not isinstance(entries, list):
                        continue
                    dicts[n_clean] = [
                        norm for it in entries
                        for norm in [normalize_glossary_entry(it)]
                        if norm["source"] or norm["arabic"]
                    ]
            if DEFAULT_GLOSSARY_NAME not in dicts:
                dicts[DEFAULT_GLOSSARY_NAME] = []
            active = str(data.get("active", DEFAULT_GLOSSARY_NAME) or DEFAULT_GLOSSARY_NAME).strip()
            if active not in dicts:
                active = DEFAULT_GLOSSARY_NAME
            return {"active": active, "dictionaries": dicts}
        except Exception:
            pass
    # ترحيل تلقائي من global_glossary.json القديم إن وجد
    if os.path.exists(GLOBAL_GLOSSARY_PATH):
        store["dictionaries"][DEFAULT_GLOSSARY_NAME] = load_glossary(GLOBAL_GLOSSARY_PATH)
    return store


def save_glossaries_store(store: dict) -> bool:
    """حفظ مخزن القواميس الموحّد (عام + مخصّصة) بأمان."""
    raw_dicts = (store or {}).get("dictionaries", {}) or {}
    clean_dicts = {}
    for name, entries in raw_dicts.items():
        n_clean = str(name or "").strip()
        if not n_clean:
            continue
        clean_dicts[n_clean] = [
            norm for it in (entries or [])
            for norm in [normalize_glossary_entry(it)]
            if norm["source"] or norm["arabic"]
        ]
    if DEFAULT_GLOSSARY_NAME not in clean_dicts:
        clean_dicts[DEFAULT_GLOSSARY_NAME] = []
    active = str((store or {}).get("active", DEFAULT_GLOSSARY_NAME) or DEFAULT_GLOSSARY_NAME).strip()
    if active not in clean_dicts:
        active = DEFAULT_GLOSSARY_NAME
    payload = {
        "format": "Mutarris_Glossaries",
        "version": "2.0",
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "active": active,
        "dictionaries": clean_dicts,
    }
    try:
        _atomic_write_json(GLOSSARIES_STORE_PATH, payload)
        return True
    except Exception:
        return False


def get_active_glossary_name() -> str:
    return load_glossaries_store().get("active", DEFAULT_GLOSSARY_NAME)


def get_active_glossary_entries() -> list:
    st = load_glossaries_store()
    active = st.get("active", DEFAULT_GLOSSARY_NAME)
    return list(st.get("dictionaries", {}).get(active, []))


class SeriesGlossaryDialog(QDialog):
    """نافذة إدارة القاموس العام والقواميس المخصّصة بالاسم وتوحيد الفصل."""

    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self.main_window = main_window
        self.setWindowTitle("قاموس المصطلحات والأسماء")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(720, 460)
        self.resize(840, 540)

        self._store = load_glossaries_store()
        self._cur_dict_name = self._store.get("active", DEFAULT_GLOSSARY_NAME)
        self._switching_dict = False

        self._build_ui()
        self._refresh_dict_combo(select_name=self._cur_dict_name)
        self._populate_table(self._store["dictionaries"].get(self._cur_dict_name, []))
        install_rtl_button_icon_fix(self)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        # شريط اختيار القاموس (عام افتراضيًّا + قواميس مخصّصة)
        dict_row = QHBoxLayout()
        dict_row.setSpacing(6)
        lbl_d = QLabel("القاموس النشط:")
        lbl_d.setStyleSheet("color: #93c5fd; font-weight: 700; font-size: 12px;")
        dict_row.addWidget(lbl_d)

        self.dict_combo = QComboBox()
        self.dict_combo.setMinimumWidth(180)
        self.dict_combo.setFixedHeight(30)
        self.dict_combo.currentTextChanged.connect(self._on_dict_combo_changed)
        dict_row.addWidget(self.dict_combo)

        btn_new_dict = QPushButton("قاموس جديد")
        btn_new_dict.setIcon(svg_icon("plus", "#ffffff", 13))
        btn_new_dict.setIconSize(QSize(13, 13))
        btn_new_dict.setFixedHeight(30)
        set_widget_variant(btn_new_dict, "teal")
        btn_new_dict.clicked.connect(self._create_new_dict)
        dict_row.addWidget(btn_new_dict)

        self.btn_ren_dict = QPushButton("إعادة تسمية")
        self.btn_ren_dict.setFixedHeight(30)
        set_widget_variant(self.btn_ren_dict, "secondary")
        self.btn_ren_dict.clicked.connect(self._rename_current_dict)
        dict_row.addWidget(self.btn_ren_dict)

        self.btn_del_dict = QPushButton("حذف القاموس")
        self.btn_del_dict.setIcon(svg_icon("trash", "#fca5a5", 13))
        self.btn_del_dict.setIconSize(QSize(13, 13))
        self.btn_del_dict.setFixedHeight(30)
        set_widget_variant(self.btn_del_dict, "danger-ghost")
        self.btn_del_dict.clicked.connect(self._delete_current_dict)
        dict_row.addWidget(self.btn_del_dict)
        dict_row.addStretch()
        root.addLayout(dict_row)

        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("ابحث في القاموس...")
        self.search_edit.textChanged.connect(self._filter_rows)
        search_row.addWidget(self.search_edit, 1)

        btn_add = QPushButton("إضافة مصطلح")
        btn_add.setIcon(svg_icon("plus", "#ffffff", 13))
        btn_add.setIconSize(QSize(13, 13))
        btn_add.setFixedHeight(28)
        set_widget_variant(btn_add, "primary")
        btn_add.clicked.connect(self._add_row)

        btn_del = QPushButton("حذف المحدد")
        btn_del.setIcon(svg_icon("trash", "#fca5a5", 13))
        btn_del.setIconSize(QSize(13, 13))
        btn_del.setFixedHeight(28)
        set_widget_variant(btn_del, "danger")
        btn_del.clicked.connect(self._delete_selected_rows)

        search_row.addWidget(btn_add)
        search_row.addWidget(btn_del)
        root.addLayout(search_row)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([
            "الأصل",
            "الترجمة المعتمدة",
            "بدائل خاطئة (افصل بفاصلة)",
            "ملاحظة",
        ])
        self.table.setLayoutDirection(Qt.RightToLeft)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Interactive)
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 160)
        self.table.setColumnWidth(3, 150)
        root.addWidget(self.table, 1)

        bot = QHBoxLayout()
        bot.setSpacing(6)

        btn_scan = QPushButton("فحص وتوحيد الفصل الحالي")
        btn_scan.setIcon(svg_icon("check-square", "#ffffff", 13))
        btn_scan.setIconSize(QSize(13, 13))
        btn_scan.setFixedHeight(30)
        set_widget_variant(btn_scan, "teal")
        btn_scan.clicked.connect(self._scan_and_unify_chapter)

        btn_save = QPushButton("حفظ وإغلاق")
        btn_save.setIcon(svg_icon("save", "#ffffff", 13))
        btn_save.setIconSize(QSize(13, 13))
        btn_save.setFixedHeight(30)
        set_widget_variant(btn_save, "primary")
        btn_save.clicked.connect(self._save_and_close)

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.setFixedHeight(30)
        set_widget_variant(btn_cancel, "secondary")
        btn_cancel.clicked.connect(self.reject)

        bot.addWidget(btn_scan)
        bot.addStretch()
        bot.addWidget(btn_save)
        bot.addWidget(btn_cancel)
        root.addLayout(bot)

    def _ordered_dict_names(self):
        names = [DEFAULT_GLOSSARY_NAME]
        others = sorted(k for k in self._store["dictionaries"].keys() if k != DEFAULT_GLOSSARY_NAME)
        names.extend(others)
        return names

    def _refresh_dict_combo(self, select_name: str):
        self._switching_dict = True
        try:
            self.dict_combo.clear()
            for nm in self._ordered_dict_names():
                self.dict_combo.addItem(nm)
            idx = self.dict_combo.findText(select_name)
            self.dict_combo.setCurrentIndex(idx if idx >= 0 else 0)
            is_custom = (self.dict_combo.currentText() != DEFAULT_GLOSSARY_NAME)
            self.btn_ren_dict.setEnabled(is_custom)
            self.btn_del_dict.setEnabled(is_custom)
        finally:
            self._switching_dict = False

    def _stash_current_table(self):
        self._store["dictionaries"][self._cur_dict_name] = self._collect_entries()

    def _on_dict_combo_changed(self, new_name: str):
        if self._switching_dict or not new_name:
            return
        self._stash_current_table()
        self._cur_dict_name = new_name
        self._store["active"] = new_name
        self._populate_table(self._store["dictionaries"].get(new_name, []))
        is_custom = (new_name != DEFAULT_GLOSSARY_NAME)
        self.btn_ren_dict.setEnabled(is_custom)
        self.btn_del_dict.setEnabled(is_custom)

    def _create_new_dict(self):
        name, ok = QInputDialog.getText(self, "قاموس جديد", "أدخل اسم القاموس الجديد (مثال: اسم العمل):")
        if not ok:
            return
        name = (name or "").strip()
        if not name:
            return
        if name in self._store["dictionaries"]:
            self._on_dict_combo_changed(name)
            self._refresh_dict_combo(name)
            return
        self._stash_current_table()
        self._store["dictionaries"][name] = []
        self._cur_dict_name = name
        self._store["active"] = name
        self._refresh_dict_combo(name)
        self._populate_table([])

    def _rename_current_dict(self):
        if self._cur_dict_name == DEFAULT_GLOSSARY_NAME:
            return
        new_name, ok = QInputDialog.getText(self, "إعادة تسمية القاموس", "الاسم الجديد:", text=self._cur_dict_name)
        if not ok:
            return
        new_name = (new_name or "").strip()
        if not new_name or new_name == self._cur_dict_name or new_name in self._store["dictionaries"]:
            return
        self._stash_current_table()
        entries = self._store["dictionaries"].pop(self._cur_dict_name, [])
        self._store["dictionaries"][new_name] = entries
        self._cur_dict_name = new_name
        self._store["active"] = new_name
        self._refresh_dict_combo(new_name)

    def _delete_current_dict(self):
        if self._cur_dict_name == DEFAULT_GLOSSARY_NAME:
            return
        ans = QMessageBox.question(
            self,
            "حذف القاموس",
            f"هل تريد حذف القاموس «{self._cur_dict_name}»؟",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        self._store["dictionaries"].pop(self._cur_dict_name, None)
        self._cur_dict_name = DEFAULT_GLOSSARY_NAME
        self._store["active"] = DEFAULT_GLOSSARY_NAME
        self._refresh_dict_combo(DEFAULT_GLOSSARY_NAME)
        self._populate_table(self._store["dictionaries"].get(DEFAULT_GLOSSARY_NAME, []))

    def _populate_table(self, entries):
        self.table.setRowCount(0)
        for it in entries:
            self._append_entry_row(it)

    def _append_entry_row(self, it):
        r = self.table.rowCount()
        self.table.insertRow(r)
        vals = [
            it.get("source", ""),
            it.get("arabic", ""),
            "، ".join(it.get("variants", [])),
            it.get("note", ""),
        ]
        for c, txt in enumerate(vals):
            cell = QTableWidgetItem(str(txt))
            cell.setTextAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
            self.table.setItem(r, c, cell)

    def _add_row(self):
        self._append_entry_row({"source": "", "arabic": "", "variants": [], "note": ""})
        r = self.table.rowCount() - 1
        self.table.scrollToBottom()
        self.table.setCurrentCell(r, 0)
        self.table.editItem(self.table.item(r, 0))

    def _delete_selected_rows(self):
        rows = sorted({idx.row() for idx in self.table.selectionModel().selectedRows()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)

    def _filter_rows(self, query: str):
        q = (query or "").strip().lower()
        for r in range(self.table.rowCount()):
            row_txt = " ".join(
                (self.table.item(r, c).text() if self.table.item(r, c) else "")
                for c in range(4)
            ).lower()
            self.table.setRowHidden(r, bool(q and q not in row_txt))

    def _collect_entries(self) -> list:
        out = []
        for r in range(self.table.rowCount()):
            src = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
            ar = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip()
            vars_s = (self.table.item(r, 2).text() if self.table.item(r, 2) else "").strip()
            note = (self.table.item(r, 3).text() if self.table.item(r, 3) else "").strip()
            if src or ar:
                out.append(normalize_glossary_entry({
                    "source": src,
                    "arabic": ar,
                    "variants": vars_s,
                    "note": note,
                }))
        return out

    def _scan_and_unify_chapter(self):
        entries = self._collect_entries()
        self._stash_current_table()
        self._store["active"] = self._cur_dict_name
        save_glossaries_store(self._store)
        texts_hist = getattr(self.main_window, "texts_history", {}) or {}
        if not entries or not texts_hist:
            QMessageBox.information(self, "فحص الفصل", "أضف مصطلحًا ببدائل خاطئة أولًا ثم افتح فصلًا يحتوي على نصوص.")
            return

        pending_changes = []
        for fp, t_list in texts_hist.items():
            for t_dict in (t_list or []):
                old_txt = t_dict.get("text", "") or ""
                issues = find_glossary_issues(old_txt, entries)
                if not issues:
                    continue
                new_txt = apply_glossary_replacements(old_txt, entries)
                if new_txt != old_txt:
                    pending_changes.append((fp, t_dict, old_txt, new_txt))

        if not pending_changes:
            QMessageBox.information(self, "فحص الفصل", f"لم نرصد أي تعارضات مع قاموس «{self._cur_dict_name}» في الفصل الحالي.")
            return

        ans = QMessageBox.question(
            self,
            "توحيد مصطلحات الفصل",
            f"رصدنا {len(pending_changes)} فقاعة تحتوي على بدائل غير معتمدة.\n"
            f"هل تريد توحيدها جميعًا حسب قاموس «{self._cur_dict_name}» الآن؟ (يدعم التراجع بـ Ctrl+Z)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if ans != QMessageBox.Yes:
            return

        if hasattr(self.main_window, "apply_bulk_text_replacements"):
            self.main_window.apply_bulk_text_replacements(pending_changes, f"توحيد مصطلحات الفصل حسب قاموس {self._cur_dict_name}")
        QMessageBox.information(self, "توحيد الفصل", f"وحّدنا المصطلحات في {len(pending_changes)} فقاعة.")

    def _save_and_close(self):
        self._stash_current_table()
        self._store["active"] = self._cur_dict_name
        count = len(self._store["dictionaries"].get(self._cur_dict_name, []))
        if save_glossaries_store(self._store):
            if hasattr(self.main_window, "status_bar") and self.main_window.status_bar:
                self.main_window.status_bar.showMessage(f"حُفظ القاموس «{self._cur_dict_name}» ({count} مصطلح).", 3000)
            self.accept()
        else:
            QMessageBox.warning(self, "تعذّر الحفظ", "تعذّر حفظ ملف القاموس.")


# ===========================================================================
# 3. التدقيق السريع للفصل (Quick Chapter Proofreading)
# ===========================================================================

def find_tanween_after_alif_issues(text: str) -> bool:
    if not text:
        return False
    return bool(_TANWEEN_AFTER_ALIF_RE.search(text))


def fix_tanween_after_alif(text: str) -> str:
    if not text:
        return text
    return _TANWEEN_AFTER_ALIF_RE.sub("\\1\u064b\u0627", text)


def _flatten_single_line(text: str) -> str:
    """دمج الأسطر المكسورة بمسافة واحدة لعرض نص الفقاعة في سطر متّصل."""
    return re.sub(r"\s*\r?\n+\s*", " ", str(text or "")).strip()


def _get_cleaner_module():
    mod = sys.modules.get("cleaner")
    if mod is not None and hasattr(mod, "TranslationSuggestionWorker"):
        return mod
    main_mod = sys.modules.get("__main__")
    if main_mod is not None and hasattr(main_mod, "TranslationSuggestionWorker"):
        return main_mod
    return None


_SUB_ALIGN_CFG_PATH = os.path.expanduser("~/.config/Mutarris/subtitle_align_config.json")
_ADV_KANJI_RE = re.compile(r"[\u4e00-\u9fff々〆ヶ]")


def _load_furigana_pref():
    if os.path.exists(_SUB_ALIGN_CFG_PATH):
        try:
            with open(_SUB_ALIGN_CFG_PATH, "r", encoding="utf-8") as f:
                return bool((json.load(f) or {}).get("show_furigana", True))
        except Exception:
            pass
    return True


def _save_furigana_pref(val: bool):
    try:
        cfg = {}
        if os.path.exists(_SUB_ALIGN_CFG_PATH):
            with open(_SUB_ALIGN_CFG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f) or {}
        cfg["show_furigana"] = bool(val)
        os.makedirs(os.path.dirname(_SUB_ALIGN_CFG_PATH), exist_ok=True)
        tmp = _SUB_ALIGN_CFG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, _SUB_ALIGN_CFG_PATH)
    except Exception:
        pass


class FuriganaSourceDelegate(QStyledItemDelegate):
    """رسم نص المصدر الياباني في جدول التدقيق السريع محاذًى لليسار (LTR) مع التفاف كامل وفوريغانا اختيارية."""

    def __init__(self, parent=None, dialog=None):
        super().__init__(parent)
        self._dialog = dialog

    @staticmethod
    def _make_plain_doc(txt: str, font: QFont, width: float, fg_color: QColor) -> QTextDocument:
        doc = QTextDocument()
        doc.setDocumentMargin(0.0)
        doc.setDefaultFont(font)
        topt = QTextOption()
        topt.setTextDirection(Qt.LeftToRight)
        topt.setAlignment(Qt.AlignLeft | Qt.AlignAbsolute)
        topt.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(topt)
        doc.setHtml(f'<div dir="ltr" style="color:{fg_color.name()};">{html.escape(txt)}</div>')
        doc.setTextWidth(max(24.0, width))
        return doc

    def paint(self, painter, option, index):
        dlg = self._dialog
        txt = str(index.data(Qt.DisplayRole) or "").strip()
        if not txt or txt == "—":
            super().paint(painter, option, index)
            return

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        is_sel = bool(opt.state & QStyle.State_Selected)
        painter.save()
        if is_sel:
            bg = QBrush(QColor("#1e40af"))
        else:
            bg_data = index.data(Qt.BackgroundRole)
            if isinstance(bg_data, QBrush):
                bg = bg_data
            elif isinstance(bg_data, QColor):
                bg = QBrush(bg_data)
            else:
                bg = QBrush(QColor("#1b202e" if (index.row() % 2 == 1) else "#141822"))
        painter.fillRect(opt.rect, bg)
        if not is_sel:
            painter.setPen(QPen(QColor("#262e42"), 1))
            painter.drawLine(opt.rect.bottomLeft(), opt.rect.bottomRight())

        use_furi = bool(
            dlg is not None
            and getattr(dlg, "show_furigana", False)
            and _ADV_KANJI_RE.search(txt)
        )
        if use_furi:
            try:
                from subtitle_aligner import build_furigana_runs
                from ui_theme import paint_furigana_runs
                ep_furi = getattr(dlg, "_episode_furigana_map", None)
                runs = build_furigana_runs(txt, None, ep_furi)
                base_f = make_japanese_font(14)
                ruby_f = make_japanese_font(10)
                ruby_f.setWeight(QFont.DemiBold)
                text_c = QColor("#ffffff" if is_sel else "#cbd5e1")
                ruby_c = QColor("#fde047" if is_sel else "#38bdf8")
                paint_furigana_runs(painter, opt.rect, runs, base_f, ruby_f, text_c, ruby_c, pad_x=8.0)
                painter.restore()
                return
            except Exception:
                pass

        pad_x = 8.0
        pad_y = 6.0
        avail_w = max(24.0, opt.rect.width() - pad_x * 2.0)
        text_c = QColor("#ffffff" if is_sel else "#cbd5e1")
        doc = self._make_plain_doc(txt, make_japanese_font(14), avail_w, text_c)
        doc_h = doc.size().height()
        ty = opt.rect.top() + max(pad_y, (opt.rect.height() - doc_h) * 0.5)
        painter.setClipRect(opt.rect.adjusted(2, 2, -2, -2))
        painter.translate(opt.rect.left() + pad_x, ty)
        doc.drawContents(painter, QRectF(0, 0, avail_w, doc_h + 2.0))
        painter.restore()

    def sizeHint(self, option, index):
        txt = str(index.data(Qt.DisplayRole) or "").strip()
        if not txt or txt == "—":
            return QSize(60, 38)
        table = self.parent()
        col_w = table.columnWidth(index.column()) if hasattr(table, "columnWidth") else option.rect.width()
        avail_w = max(24.0, float(col_w) - 16.0)
        dlg = self._dialog
        if dlg is not None and getattr(dlg, "show_furigana", False) and _ADV_KANJI_RE.search(txt):
            try:
                from subtitle_aligner import build_furigana_runs
                from ui_theme import measure_furigana_height
                ep_furi = getattr(dlg, "_episode_furigana_map", None)
                runs = build_furigana_runs(txt, None, ep_furi)
                base_f = make_japanese_font(14)
                ruby_f = make_japanese_font(10)
                ruby_f.setWeight(QFont.DemiBold)
                h = measure_furigana_height(runs, avail_w, base_f, ruby_f, pad_v=12)
                return QSize(int(math.ceil(avail_w + 16.0)), max(38, min(280, int(h))))
            except Exception:
                pass
        doc = self._make_plain_doc(txt, make_japanese_font(14), avail_w, QColor("#cbd5e1"))
        return QSize(int(math.ceil(avail_w + 16.0)), max(38, min(280, int(math.ceil(doc.size().height() + 14.0)))))


class ProofreadWrapNoteDelegate(QStyledItemDelegate):
    """رسم عمود الملاحظات والقاموس بالتفاف عربي كامل دون قصّ النص أو إظهار نقاط الحذف."""

    @staticmethod
    def _make_doc(txt: str, font: QFont, width: float, fg_color: QColor) -> QTextDocument:
        doc = QTextDocument()
        doc.setDocumentMargin(0.0)
        doc.setDefaultFont(font)
        topt = QTextOption()
        topt.setTextDirection(Qt.RightToLeft)
        topt.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        topt.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(topt)
        doc.setHtml(f'<div dir="rtl" style="color:{fg_color.name()};">{html.escape(txt)}</div>')
        doc.setTextWidth(max(24.0, width))
        return doc

    def paint(self, painter, option, index):
        txt = str(index.data(Qt.DisplayRole) or "").strip()
        if not txt or txt == "—":
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        is_sel = bool(opt.state & QStyle.State_Selected)
        painter.save()
        bg = QColor("#1e40af") if is_sel else QColor("#1b202e" if (index.row() % 2 == 1) else "#141822")
        painter.fillRect(opt.rect, bg)
        if not is_sel:
            painter.setPen(QPen(QColor("#262e42"), 1))
            painter.drawLine(opt.rect.bottomLeft(), opt.rect.bottomRight())
        fg_data = index.data(Qt.ForegroundRole)
        if is_sel:
            fg_col = QColor("#ffffff")
        elif isinstance(fg_data, QBrush):
            fg_col = fg_data.color()
        elif isinstance(fg_data, QColor):
            fg_col = fg_data
        else:
            fg_col = QColor("#edf2f7")
        pad_x = 8.0
        pad_y = 6.0
        avail_w = max(24.0, opt.rect.width() - pad_x * 2.0)
        doc = self._make_doc(txt, opt.font, avail_w, fg_col)
        doc_h = doc.size().height()
        ty = opt.rect.top() + max(pad_y, (opt.rect.height() - doc_h) * 0.5)
        painter.setClipRect(opt.rect.adjusted(2, 2, -2, -2))
        painter.translate(opt.rect.left() + pad_x, ty)
        doc.drawContents(painter, QRectF(0, 0, avail_w, doc_h + 2.0))
        painter.restore()

    def sizeHint(self, option, index):
        txt = str(index.data(Qt.DisplayRole) or "").strip()
        if not txt or txt == "—":
            return QSize(60, 38)
        table = self.parent()
        col_w = table.columnWidth(index.column()) if hasattr(table, "columnWidth") else option.rect.width()
        avail_w = max(24.0, float(col_w) - 16.0)
        doc = self._make_doc(txt, option.font, avail_w, QColor("#edf2f7"))
        return QSize(int(math.ceil(avail_w + 16.0)), max(38, min(280, int(math.ceil(doc.size().height() + 14.0)))))


def _compute_diff_segments(orig: str, cur: str) -> list:
    """إرجاع مقاطع الفارق [(نوع, نص)] بدقة الكلمة والحرف معًا: equal / insert / delete."""
    orig = orig or ""
    cur = cur or ""
    if orig == cur:
        return [("equal", cur)] if cur else []
    _tok_re = re.compile(r"[\u0621-\u064A\u064B-\u065F\u0670\u0640A-Za-z0-9]+|\s+|[^\u0621-\u064A\u064B-\u065F\u0670\u0640A-Za-z0-9\s]+")
    orig_toks = _tok_re.findall(orig)
    cur_toks = _tok_re.findall(cur)
    sm = difflib.SequenceMatcher(None, orig_toks, cur_toks)
    out = []

    def _emit_trimmed(toks, kind):
        if not toks:
            return
        s, e = 0, len(toks)
        while s < e and toks[s].isspace():
            s += 1
        while e > s and toks[e - 1].isspace():
            e -= 1
        if s > 0:
            out.append(("equal", "".join(toks[:s])))
        if e > s:
            out.append((kind, "".join(toks[s:e])))
        if e < len(toks):
            out.append(("equal", "".join(toks[e:])))

    def _emit_word_pair(w1: str, w2: str):
        csm = difflib.SequenceMatcher(None, w1, w2)
        is_same_word_edit = (
            csm.ratio() >= 0.45
            or (len(w1) >= 2 and (w2.startswith(w1) or w2.endswith(w1)))
            or (len(w2) >= 2 and (w1.startswith(w2) or w1.endswith(w2)))
        )
        if not is_same_word_edit:
            out.append(("delete", w1))
            out.append(("equal", " "))
            out.append(("insert", w2))
            return
        for ctag, ci1, ci2, cj1, cj2 in csm.get_opcodes():
            if ctag == "equal":
                out.append(("equal", w2[cj1:cj2]))
            elif ctag == "delete":
                out.append(("delete", w1[ci1:ci2]))
            elif ctag == "insert":
                out.append(("insert", w2[cj1:cj2]))
            elif ctag == "replace":
                out.append(("delete", w1[ci1:ci2]))
                out.append(("insert", w2[cj1:cj2]))

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            chunk = "".join(cur_toks[j1:j2])
            if chunk:
                out.append(("equal", chunk))
        elif tag == "delete":
            _emit_trimmed(orig_toks[i1:i2], "delete")
        elif tag == "insert":
            _emit_trimmed(cur_toks[j1:j2], "insert")
        elif tag == "replace":
            ot = orig_toks[i1:i2]
            ct = cur_toks[j1:j2]
            if len(ot) == 1 and len(ct) == 1 and not ot[0].isspace() and not ct[0].isspace():
                _emit_word_pair(ot[0], ct[0])
            else:
                _emit_trimmed(ot, "delete")
                if ot and ct and not ot[-1].isspace() and not ct[0].isspace():
                    out.append(("equal", " "))
                _emit_trimmed(ct, "insert")
    return out


_AR_DIACRITICS_SET = set("\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0653\u0654\u0655\u0656\u0657\u0658\u0659\u065a\u065b\u065c\u065d\u065e\u065f\u0670")
_AR_NON_LEFT_JOINERS = set("اأإآءدذرزوؤةى")


def _ar_base_char(txt: str, from_end: bool) -> str:
    it = reversed(txt) if from_end else iter(txt)
    for ch in it:
        if ch in _AR_DIACRITICS_SET:
            continue
        return ch
    return ""


def _is_ar_dual_joiner(ch: str) -> bool:
    if not ch:
        return False
    if ch == "\u0640":
        return True
    return ("\u0621" <= ch <= "\u064a") and (ch not in _AR_NON_LEFT_JOINERS)


def _is_ar_right_joiner(ch: str) -> bool:
    if not ch:
        return False
    if ch == "\u0640":
        return True
    return ("\u0622" <= ch <= "\u064a") and (ch != "\u0621")


def _join_arabic_diff_segments(segments: list) -> list:
    """إدراج رابط ZWJ عند حدود المقاطع داخل الكلمة العربية الواحدة للحفاظ على اتصال الحروف في Qt."""
    if len(segments) <= 1:
        return list(segments)
    out = [[k, t] for k, t in segments if t]
    for idx in range(len(out) - 1):
        k1, t1 = out[idx]
        k2, t2 = out[idx + 1]
        if k1 == k2:
            continue
        c_end = _ar_base_char(t1, from_end=True)
        c_start = _ar_base_char(t2, from_end=False)
        if _is_ar_dual_joiner(c_end) and _is_ar_right_joiner(c_start):
            if not t1.endswith("\u200d"):
                out[idx][1] = t1 + "\u200d"
            if not t2.startswith("\u200d"):
                out[idx + 1][1] = "\u200d" + t2
    return [(k, t) for k, t in out]


class ProofreadTextDiffDelegate(QStyledItemDelegate):
    """تمييز الكلمات أو الأحرف المعدّلة أو المضافة أو المحذوفة فقط من المدقّق داخل نص الفقاعة."""

    def __init__(self, parent=None, dialog=None):
        super().__init__(parent)
        self._dialog = dialog

    @classmethod
    def _build_diff_html(cls, orig: str, cur: str, is_sel: bool) -> str:
        base_color = "#ffffff" if is_sel else "#edf2f7"
        add_style = (
            "color:#fde047; background-color:#1e3a8a;"
            if is_sel
            else "color:#34d399; background-color:#0f3d33;"
        )
        del_style = (
            "color:#fecaca; background-color:#7f1d1d; text-decoration:line-through;"
            if is_sel
            else "color:#f87171; background-color:#3b1418; text-decoration:line-through;"
        )
        parts = []
        for kind, txt in _join_arabic_diff_segments(_compute_diff_segments(orig, cur)):
            if not txt:
                continue
            esc = html.escape(txt)
            if kind == "equal":
                parts.append(esc)
            elif kind == "insert":
                parts.append(f'<span style="{add_style}">{esc}</span>')
            elif kind == "delete":
                parts.append(f'<span style="{del_style}">{esc}</span>')
        body = "".join(parts)
        return f'<div dir="rtl" style="color:{base_color};">{body}</div>'

    def _make_doc(self, orig: str, cur: str, font: QFont, width: float, is_sel: bool) -> QTextDocument:
        doc = QTextDocument()
        doc.setDocumentMargin(0.0)
        doc.setDefaultFont(font)
        topt = QTextOption()
        topt.setTextDirection(Qt.RightToLeft)
        topt.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        topt.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(topt)
        doc.setHtml(self._build_diff_html(orig, cur, is_sel))
        doc.setTextWidth(max(24.0, width))
        return doc

    def _get_row_pair(self, index):
        dlg = self._dialog
        if dlg is None or not (0 <= index.row() < len(getattr(dlg, "_rows_meta", []))):
            return "", ""
        meta = dlg._rows_meta[index.row()]
        return meta.get("orig_flat_text", "") or "", meta.get("cur_flat_text", "") or ""

    def paint(self, painter, option, index):
        orig, cur = self._get_row_pair(index)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        is_sel = bool(opt.state & QStyle.State_Selected)

        painter.save()
        bg = QColor("#1e40af") if is_sel else QColor("#1b202e" if (index.row() % 2 == 1) else "#141822")
        painter.fillRect(opt.rect, bg)
        if not is_sel:
            painter.setPen(QPen(QColor("#262e42"), 1))
            painter.drawLine(opt.rect.bottomLeft(), opt.rect.bottomRight())

        pad_x = 9.0
        pad_y = 7.0
        avail_w = max(24.0, opt.rect.width() - pad_x * 2.0)
        if orig == cur:
            txt_show = str(index.data(Qt.DisplayRole) or "")
            doc = self._make_doc(txt_show, txt_show, opt.font, avail_w, is_sel)
        else:
            doc = self._make_doc(orig, cur, opt.font, avail_w, is_sel)
        doc_h = doc.size().height()
        ty = opt.rect.top() + max(pad_y, (opt.rect.height() - doc_h) * 0.5)
        painter.setClipRect(opt.rect.adjusted(2, 2, -2, -2))
        painter.translate(opt.rect.left() + pad_x, ty)
        doc.drawContents(painter, QRectF(0, 0, avail_w, doc_h + 2.0))
        painter.restore()

    def sizeHint(self, option, index):
        orig, cur = self._get_row_pair(index)
        table = self.parent()
        col_w = table.columnWidth(index.column()) if hasattr(table, "columnWidth") else option.rect.width()
        avail_w = max(24.0, float(col_w) - 18.0)
        if orig == cur:
            txt_show = str(index.data(Qt.DisplayRole) or "")
            doc = self._make_doc(txt_show, txt_show, option.font, avail_w, False)
        else:
            doc = self._make_doc(orig, cur, option.font, avail_w, False)
        return QSize(int(math.ceil(avail_w + 18.0)), max(38, min(280, int(math.ceil(doc.size().height() + 14.0)))))


def _docx_run_xml(text: str, *, color: str = "111827", bold: bool = False, strike: bool = False,
                  fill: str = "", size_half_pt: int = 24, italic: bool = False) -> str:
    if not text:
        return ""
    rpr = [
        '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>',
        '<w:rtl/>',
        f'<w:color w:val="{color}"/>',
        f'<w:sz w:val="{size_half_pt}"/>',
        f'<w:szCs w:val="{size_half_pt}"/>',
    ]
    if bold:
        rpr.append("<w:b/><w:bCs/>")
    if italic:
        rpr.append("<w:i/><w:iCs/>")
    if strike:
        rpr.append("<w:strike/>")
    if fill:
        rpr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>')
    esc = _xml_escape(text)
    return f'<w:r><w:rPr>{"".join(rpr)}</w:rPr><w:t xml:space="preserve">{esc}</w:t></w:r>'


def _docx_para_xml(runs_xml: str, *, space_before: int = 0, space_after: int = 80,
                   keep_next: bool = False) -> str:
    ppr = ['<w:bidi/>', '<w:jc w:val="start"/>', f'<w:spacing w:before="{space_before}" w:after="{space_after}"/>']
    if keep_next:
        ppr.append("<w:keepNext/>")
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{runs_xml}</w:p>'


def _docx_diff_runs(orig: str, cur: str) -> str:
    parts = []
    for kind, txt in _compute_diff_segments(orig, cur):
        if not txt:
            continue
        if kind == "equal":
            parts.append(_docx_run_xml(txt))
        elif kind == "delete":
            parts.append(_docx_run_xml(txt, color="DC2626", strike=True, fill="FEE2E2"))
        elif kind == "insert":
            parts.append(_docx_run_xml(txt, color="047857", fill="D1FAE5"))
    return "".join(parts)


def export_proofread_to_docx(out_path: str, rows_meta: list, chapter_title: str = "") -> tuple:
    """تصدير نصوص التدقيق فقط إلى ملف Word (.docx) عربي RTL: عنوان الصفحة ثم نصوص الفقاعات مع إبراز التعديلات."""
    if not out_path:
        return False, "مسار الملف غير صالح."
    if not out_path.lower().endswith(".docx"):
        out_path = out_path + ".docx"

    paras = []
    cur_page = None
    for m in (rows_meta or []):
        p_num = m.get("page_num")
        if p_num != cur_page:
            cur_page = p_num
            paras.append(_docx_para_xml(
                _docx_run_xml(f"الصفحة {p_num}", color="111827", bold=True, size_half_pt=28),
                space_before=(220 if paras else 0), space_after=140, keep_next=True
            ))

        orig_t = m.get("orig_flat_text", "") or ""
        cur_t = m.get("cur_flat_text", "") or ""
        diff_xml = _docx_diff_runs(orig_t, cur_t)
        paras.append(_docx_para_xml(diff_xml, space_before=0, space_after=80))

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        + "".join(paras)
        + '<w:sectPr><w:bidi/></w:sectPr>'
        '</w:body></w:document>'
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '</Relationships>'
    )
    try:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        tmp_path = out_path + ".tmp"
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))
            zf.writestr("_rels/.rels", rels_xml.encode("utf-8"))
            zf.writestr("word/document.xml", document_xml.encode("utf-8"))
        os.replace(tmp_path, out_path)
        return True, out_path
    except Exception as e:
        return False, str(e)


class QuickProofreadDialog(QDialog):
    """شاشة التدقيق السريع للفصل مع الإرساء أسفل البرنامج، نص المصدر، سطر متّصل، ملاحظات القاموس، واقتراح الترجمة."""

    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self.main_window = main_window
        self.setWindowTitle("التدقيق السريع للفصل")
        self.setWindowFlags(
            Qt.Window
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowCloseButtonHint
        )
        self.setSizeGripEnabled(True)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(780, 500)
        self.resize(1060, 660)

        self._is_docked = False
        self._saved_floating_geo = None
        self._glossary_name = get_active_glossary_name()
        self._glossary = get_active_glossary_entries()
        self.show_furigana = _load_furigana_pref()
        self._episode_furigana_map = self._load_episode_furigana_map()
        self._rows_meta = []
        self._page_img_cache = {}
        self._last_preview_pm = None
        self._active_workers = []
        self._updating_table = False
        self._resizing_cols = False

        self._dialog_layout = QVBoxLayout(self)
        self._dialog_layout.setContentsMargins(0, 0, 0, 0)
        self._dialog_layout.setSpacing(0)

        self.content_widget = QWidget(self)
        self.content_widget.setLayoutDirection(Qt.RightToLeft)
        self._dialog_layout.addWidget(self.content_widget)

        self._collect_chapter_texts()
        self._build_ui()
        self._populate_table()
        if self._rows_meta:
            self.table.setCurrentCell(0, 2)
            self._update_bubble_preview(0)
        install_rtl_button_icon_fix(self)

    def _build_chapter_source_ocr_lookup(self):
        """جمع نصوص المصدر (OCR) لكل صفحة من جدول المطابقة الحيّ أو ملفات الكاش في مجلد الفصل."""
        images_list = getattr(self.main_window, "images_list", []) or []
        by_fname = {}
        by_pnum = {}

        if not images_list:
            return by_fname, by_pnum

        first_dir = os.path.dirname(os.path.abspath(images_list[0]))

        def _add_rec(fname, pnum, text, bbox=None):
            t_clean = _flatten_single_line(text)
            if not t_clean:
                return
            rec = {"text": t_clean, "bbox": bbox}
            if fname:
                by_fname.setdefault(str(fname), []).append(rec)
            if pnum is not None:
                try:
                    by_pnum.setdefault(int(pnum), []).append(rec)
                except Exception:
                    pass

        # 1. نتائج جدول المطابقة الحيّة إن كانت لنفس الفصل
        align_dlg = getattr(self.main_window, "subtitle_align_dialog", None)
        if align_dlg is not None:
            res_dir = getattr(align_dlg, "_results_chapter_dir", "") or ""
            if not res_dir or os.path.abspath(res_dir) == first_dir:
                for r in (getattr(align_dlg, "alignment_results", None) or []):
                    if r.get("status") == "ANIME_ONLY":
                        continue
                    _add_rec(r.get("file_name") or os.path.basename(str(r.get("file_path") or "")), r.get("page"), r.get("manga_jp", ""), r.get("bbox"))

        # 2. كاش المطابقة على القرص (إن لم نجد نتائج حيّة)
        align_cache_p = os.path.join(first_dir, ".cleanmanga_sub_align_cache.json")
        if not by_fname and not by_pnum and os.path.exists(align_cache_p):
            try:
                with open(align_cache_p, "r", encoding="utf-8") as f:
                    cdata = json.load(f) or {}
                for r in (cdata.get("results") or []):
                    if r.get("status") == "ANIME_ONLY":
                        continue
                    _add_rec(r.get("file_name") or os.path.basename(str(r.get("file_path") or "")), r.get("page"), r.get("manga_jp", ""), r.get("bbox"))
            except Exception:
                pass

        # 3. كاش OCR الخام على القرص (للصفحات غير المحمّلة من المطابقة فقط حتى لا تتكرّر السجلات)
        ocr_cache_p = os.path.join(first_dir, ".cleanmanga_ocr_cache.json")
        if os.path.exists(ocr_cache_p):
            try:
                with open(ocr_cache_p, "r", encoding="utf-8") as f:
                    raw = json.load(f) or {}
                for key, pdata in raw.items():
                    if not isinstance(pdata, dict):
                        continue
                    is_num_key = str(key).isdigit()
                    if is_num_key and int(key) in by_pnum:
                        continue
                    if (not is_num_key) and str(key) in by_fname:
                        continue
                    bubbles = pdata.get("bubbles") or []
                    for b in bubbles:
                        if not isinstance(b, dict):
                            continue
                        _add_rec(
                            "" if is_num_key else key,
                            int(key) if is_num_key else None,
                            b.get("jp_text", ""),
                            b.get("box_rect") or b.get("bbox"),
                        )
            except Exception:
                pass

        return by_fname, by_pnum

    @staticmethod
    def _match_source_info_for_bubble(t_dict, b_idx_0, page_ocr_recs, page_bubble_count):
        direct = _flatten_single_line(t_dict.get("ocr_text") or t_dict.get("manga_jp") or "")
        if direct:
            return direct, None
        if not page_ocr_recs:
            return "", None
        bw = float(t_dict.get("width", 140) or 140)
        cx = float(t_dict.get("center_x", float(t_dict.get("x", 0)) + bw * 0.5))
        cy = float(t_dict.get("center_y", float(t_dict.get("y", 0)) + 30.0))
        best_txt = ""
        best_bb = None
        best_dist = float("inf")
        tol = max(160.0, bw * 1.15)
        for rec in page_ocr_recs:
            bb = rec.get("bbox")
            if isinstance(bb, (list, tuple)) and len(bb) >= 4:
                bx, by, rw, rh = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
                rcx, rcy = bx + rw * 0.5, by + rh * 0.5
                d = math.hypot(cx - rcx, cy - rcy)
                if d < best_dist and d <= max(tol, max(rw, rh) * 0.9):
                    best_dist = d
                    best_txt = rec["text"]
                    best_bb = [bx, by, rw, rh]
        if best_txt:
            return best_txt, best_bb
        if len(page_ocr_recs) == page_bubble_count and 0 <= b_idx_0 < len(page_ocr_recs):
            rec = page_ocr_recs[b_idx_0]
            return rec["text"], rec.get("bbox")
        return "", None

    @classmethod
    def _match_source_text_for_bubble(cls, t_dict, b_idx_0, page_ocr_recs, page_bubble_count):
        txt, _bb = cls._match_source_info_for_bubble(t_dict, b_idx_0, page_ocr_recs, page_bubble_count)
        return txt

    @staticmethod
    def _match_page_sources(t_list, page_ocr_recs):
        """مطابقة صارمة (واحد-لواحد) بين الفقاعات العربية وصناديق OCR لنفس الصفحة دون تكرار أو سرقة من نصوص مجاورة."""
        n = len(t_list)
        results = [("", None) for _ in range(n)]
        if n == 0 or not page_ocr_recs:
            return results

        # 1. اعتماد النص المباشر المخزّن داخل الفقاعة إن وُجد
        unmatched_b = []
        for i, t_dict in enumerate(t_list):
            direct = _flatten_single_line(t_dict.get("ocr_text") or t_dict.get("manga_jp") or "")
            if direct:
                results[i] = (direct, None)
            else:
                unmatched_b.append(i)

        if not unmatched_b:
            return results

        # 2. ربط كل فقاعة بأقرب صندوق OCR تحتويها فعليًّا (أو على مسافة حافة قريبة ≤ 28 بكسل)
        def _bubble_center(td):
            bw = float(td.get("width", 140) or 140)
            cx = float(td.get("center_x", float(td.get("x", 0)) + bw * 0.5))
            cy = float(td.get("center_y", float(td.get("y", 0)) + 30.0))
            return cx, cy

        def _box_edge_dist(px, py, bx, by, rw, rh):
            dx = max(bx - px, 0.0, px - (bx + rw))
            dy = max(by - py, 0.0, py - (by + rh))
            return math.hypot(dx, dy)

        bubble_to_ocr = {}
        for bi in unmatched_b:
            cx, cy = _bubble_center(t_list[bi])
            best_ri = None
            best_key = None
            for ri, rec in enumerate(page_ocr_recs):
                bb = rec.get("bbox")
                if not (isinstance(bb, (list, tuple)) and len(bb) >= 4):
                    continue
                bx, by, rw, rh = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
                ed = _box_edge_dist(cx, cy, bx, by, rw, rh)
                if ed > 28.0:
                    continue
                inside = (bx - 12.0 <= cx <= bx + rw + 12.0) and (by - 12.0 <= cy <= by + rh + 12.0)
                cd = math.hypot(cx - (bx + rw * 0.5), cy - (by + rh * 0.5))
                area = max(1.0, rw * rh)
                key = (0 if inside else 1, round(ed, 1), area if inside else cd, cd)
                if best_key is None or key < best_key:
                    best_key = key
                    best_ri = ri
            if best_ri is not None:
                bubble_to_ocr[bi] = best_ri

        # 3. منع تكرار نفس صندوق OCR على أكثر من فقاعة: يذهب لأول فقاعة داخله بترتيب المانغا (يمين → يسار، أعلى → أسفل)
        ocr_owners = {}
        for bi, ri in bubble_to_ocr.items():
            ocr_owners.setdefault(ri, []).append(bi)
        for ri, owners in ocr_owners.items():
            owners.sort(key=lambda idx_b: (round(_bubble_center(t_list[idx_b])[1] / 60.0), -_bubble_center(t_list[idx_b])[0]))
            winner = owners[0]
            rec = page_ocr_recs[ri]
            bb = rec.get("bbox")
            bb_list = [float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])] if (isinstance(bb, (list, tuple)) and len(bb) >= 4) else None
            results[winner] = (rec["text"], bb_list)

        return results

    def _collect_chapter_texts(self):
        self._rows_meta = []
        images_list = getattr(self.main_window, "images_list", []) or []
        texts_hist = getattr(self.main_window, "texts_history", {}) or {}
        by_fname, by_pnum = self._build_chapter_source_ocr_lookup()

        for p_idx, fp in enumerate(images_list, start=1):
            raw_list = texts_hist.get(fp, []) or []
            # استبعاد شعار الفريق (العلامة المائية) من جدول التدقيق والتصدير تمامًا
            t_list = [td for td in raw_list if isinstance(td, dict) and not td.get("is_watermark")]
            fname = os.path.basename(fp)
            stem_nums = re.findall(r"\d+", os.path.splitext(fname)[0])
            file_pnum = int(stem_nums[-1]) if stem_nums else p_idx
            page_recs = by_fname.get(fname) or by_pnum.get(p_idx) or by_pnum.get(file_pnum) or []
            matched_sources = self._match_page_sources(t_list, page_recs)

            for b_idx, t_dict in enumerate(t_list, start=1):
                raw_txt = str(t_dict.get("text", "") or "")
                flat_txt = _flatten_single_line(raw_txt)
                has_saved_orig = ("proofread_orig_text" in t_dict and t_dict.get("proofread_orig_text") is not None)
                orig_flat = _flatten_single_line(t_dict.get("proofread_orig_text", "")) if has_saved_orig else flat_txt
                src_txt, src_bb = matched_sources[b_idx - 1]
                note_txt = str(t_dict.get("proofread_note", "") or "").strip()
                self._rows_meta.append({
                    "fp": fp,
                    "page_num": p_idx,
                    "bubble_num": b_idx,
                    "bubble_code": f"P{p_idx}-B{b_idx}",
                    "t_dict": t_dict,
                    "source_text": src_txt,
                    "ocr_bbox": src_bb,
                    "orig_raw_text": raw_txt,
                    "applied_raw_text": raw_txt,
                    "applied_flat_text": flat_txt,
                    "orig_flat_text": orig_flat,
                    "cur_flat_text": flat_txt,
                    "orig_note": note_txt,
                    "cur_note": note_txt,
                })

    def refresh_from_chapter(self):
        self._glossary_name = get_active_glossary_name()
        self._glossary = get_active_glossary_entries()
        if hasattr(self, "btn_glossary") and self.btn_glossary is not None:
            self.btn_glossary.setText(f"القاموس: {self._glossary_name}")
        self._collect_chapter_texts()
        self._populate_table()
        if self._rows_meta:
            self.table.setCurrentCell(0, 2)
            self._update_bubble_preview(0)
        self._fit_table_columns()

    def _compute_row_warnings(self, text: str, source_text: str = "") -> str:
        warns = []
        for bad, ar in find_glossary_issues(text, self._glossary, source_text=source_text):
            if str(bad).startswith("الأصل "):
                warns.append(f"{bad} ← «{ar}»")
            else:
                warns.append(f"«{bad}» ← «{ar}»")
        return " | ".join(warns)

    def _format_note_cell(self, meta):
        user_note = (meta.get("cur_note") or "").strip()
        w_str = self._compute_row_warnings(meta.get("cur_flat_text", ""), meta.get("source_text", ""))
        if user_note:
            return user_note, QColor("#67e8f9"), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, bool(w_str)
        if w_str:
            return w_str, QColor("#fbbf24"), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, True
        return "—", QColor("#475569"), Qt.AlignCenter, False

    def _apply_row_edit_highlight(self, r: int):
        if not (0 <= r < len(self._rows_meta)):
            return
        meta = self._rows_meta[r]
        text_mod = (meta.get("cur_flat_text", "") != meta.get("orig_flat_text", ""))
        note_mod = (meta.get("cur_note", "") != meta.get("orig_note", ""))
        it_code = self.table.item(r, 0)
        it_txt = self.table.item(r, 2)
        it_note = self.table.item(r, 3)
        prev_was_new_page = (r == 0) or (self._rows_meta[r - 1].get("page_num") != meta.get("page_num"))
        prev_updating = self._updating_table
        self._updating_table = True
        try:
            if it_txt is not None:
                # إبراز الكلمات المعدّلة فقط عبر ProofreadTextDiffDelegate دون تلوين كامل الخلية
                it_txt.setBackground(QBrush())
                it_txt.setForeground(QColor("#edf2f7"))
                f_t = QFont(it_txt.font())
                f_t.setBold(False)
                it_txt.setFont(f_t)
            if it_note is not None:
                it_note.setBackground(QBrush())
                if note_mod:
                    it_note.setForeground(QColor("#67e8f9"))
            if it_code is not None:
                it_code.setBackground(QColor("#1e293b") if prev_was_new_page else QBrush())
                it_code.setForeground(QColor("#34d399") if (text_mod or note_mod) else QColor("#90caf9"))
        finally:
            self._updating_table = prev_updating
        if not prev_updating:
            self.table.viewport().update()

    def _build_ui(self):
        self.root_layout = QVBoxLayout(self.content_widget)
        self.root_layout.setContentsMargins(12, 10, 12, 10)
        self.root_layout.setSpacing(8)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        self.search_edit = QLineEdit()
        self.search_edit.setFixedHeight(30)
        self.search_edit.setPlaceholderText("ابحث في المصدر أو النص أو الملاحظات...")
        self.search_edit.textChanged.connect(self._apply_filters)
        top_bar.addWidget(self.search_edit, 1)

        self._col_filters = {}
        self._col_text_filters = {}

        self.btn_clear_col_filters = QPushButton("مسح الفلاتر")
        self.btn_clear_col_filters.setFixedHeight(30)
        self.btn_clear_col_filters.setVisible(False)
        self.btn_clear_col_filters.setToolTip("إلغاء جميع فلاتر الأعمدة النشطة")
        self.btn_clear_col_filters.setStyleSheet("""
            QPushButton {
                background-color: #0c3547;
                color: #7dd3fc;
                font-weight: bold;
                font-size: 11px;
                border: 1px solid #38bdf8;
                border-radius: 5px;
                padding: 0 9px;
            }
            QPushButton:hover {
                background-color: #0369a1;
                color: #ffffff;
            }
        """)
        self.btn_clear_col_filters.clicked.connect(self._clear_all_column_filters)
        top_bar.addWidget(self.btn_clear_col_filters)

        self.btn_glossary = QPushButton(f"القاموس: {self._glossary_name}")
        self.btn_glossary.setIcon(svg_icon("book-open", "#d8b4fe", 13))
        self.btn_glossary.setIconSize(QSize(13, 13))
        self.btn_glossary.setFixedHeight(30)
        set_widget_variant(self.btn_glossary, "secondary")
        self.btn_glossary.setToolTip("فتح القاموس العام أو التبديل إلى قاموس مخصّص وتحديث التنبيهات فورًا")
        self.btn_glossary.clicked.connect(self._open_glossary_shortcut)
        top_bar.addWidget(self.btn_glossary)

        self.btn_furigana = QPushButton("فوريغانا")
        self.btn_furigana.setIcon(svg_icon("type", "#38bdf8", 13))
        self.btn_furigana.setIconSize(QSize(13, 13))
        self.btn_furigana.setCheckable(True)
        self.btn_furigana.setChecked(bool(self.show_furigana))
        self.btn_furigana.setFixedHeight(30)
        self.btn_furigana.setToolTip("إظهار أو إخفاء الفوريغانا (نطق الكانجي) فوق نص المصدر")
        self.btn_furigana.setStyleSheet("""
            QPushButton { background-color: #263238; color: #cbd5e1; border: 1px solid #37474f; border-radius: 5px; padding: 0 9px; font-size: 12px; font-weight: bold; }
            QPushButton:checked { background-color: #0c3547; color: #7dd3fc; border-color: #38bdf8; }
            QPushButton:hover { background-color: #37474f; border-color: #546e7a; }
        """)
        self.btn_furigana.toggled.connect(self._on_furigana_toggled)
        top_bar.addWidget(self.btn_furigana)

        self.lbl_summary = QLabel("")
        self.lbl_summary.setStyleSheet(
            "background-color: #1e293b; border: 1px solid #334155; border-radius: 12px; "
            "padding: 3px 11px; color: #7dd3fc; font-weight: 700; font-size: 12px;"
        )
        top_bar.addWidget(self.lbl_summary)

        # أزرار الإرساء أسفل البرنامج / الفصل في نافذة مستقلة / الإغلاق
        self.btn_dock_bottom = QPushButton("")
        self.btn_dock_bottom.setIcon(svg_icon("panel-bottom", "#90caf9", 15))
        self.btn_dock_bottom.setIconSize(QSize(15, 15))
        self.btn_dock_bottom.setFixedSize(30, 30)
        set_widget_variant(self.btn_dock_bottom, "secondary")
        self.btn_dock_bottom.setToolTip("تصغير وإرساء أسفل الشاشة الرئيسية")
        self.btn_dock_bottom.clicked.connect(lambda: self.set_docked_mode(True))
        top_bar.addWidget(self.btn_dock_bottom)

        self.btn_undock = QPushButton("")
        self.btn_undock.setIcon(svg_icon("external-link", "#ffffff", 14))
        self.btn_undock.setIconSize(QSize(14, 14))
        self.btn_undock.setFixedSize(30, 30)
        set_widget_variant(self.btn_undock, "secondary")
        self.btn_undock.setToolTip("فصل وتكبير في نافذة مستقلة")
        self.btn_undock.clicked.connect(lambda: self.set_docked_mode(False))
        self.btn_undock.setVisible(False)
        top_bar.addWidget(self.btn_undock)

        self.btn_close_dock = QPushButton("")
        self.btn_close_dock.setIcon(svg_icon("x", "#fca5a5", 14))
        self.btn_close_dock.setIconSize(QSize(14, 14))
        self.btn_close_dock.setFixedSize(30, 30)
        set_widget_variant(self.btn_close_dock, "danger-ghost")
        self.btn_close_dock.setToolTip("إغلاق شريط التدقيق السريع")
        self.btn_close_dock.clicked.connect(self.hide_docked_panel)
        self.btn_close_dock.setVisible(False)
        top_bar.addWidget(self.btn_close_dock)

        self.root_layout.addLayout(top_bar)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #262e42;
                border-radius: 3px;
                margin: 2px 1px;
            }
            QSplitter::handle:hover {
                background-color: #3b82f6;
            }
        """)

        # جدول التدقيق (4 أعمدة مدمجة ومقيدة داخل عرض الجدول)
        self.table = QTableWidget(0, 4)
        self.table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.table.setHorizontalHeaderLabels(["الفقاعة", "نص المصدر", "نص الفقاعة", "الملاحظات والقاموس"])
        self.table.setLayoutDirection(Qt.RightToLeft)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(True)
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.ElideNone)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #141822;
                alternate-background-color: #1b202e;
                gridline-color: #2b3448;
                border: 1px solid #2d364d;
                border-radius: 7px;
                font-size: 13px;
                color: #edf2f7;
            }
            QTableWidget::item {
                padding: 7px 9px;
                border-bottom: 1px solid #262e42;
            }
            QTableWidget::item:selected {
                background-color: #1e40af;
                color: #ffffff;
            }
            QHeaderView::section {
                background-color: #222839;
                color: #93c5fd;
                font-weight: 700;
                font-size: 12px;
                padding: 7px 8px;
                border: none;
                border-bottom: 1px solid #35405c;
                border-left: 1px solid #2b3448;
            }
        """)
        hdr = FilterableHeaderView([0, 1, 2, 3], self.table)
        self.table.setHorizontalHeader(hdr)
        hdr.setDefaultAlignment(Qt.AlignCenter)
        hdr.setMinimumSectionSize(44)
        hdr.setSectionResizeMode(0, QHeaderView.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.Interactive)
        hdr.setSectionResizeMode(3, QHeaderView.Interactive)
        hdr.setStretchLastSection(False)
        _cmins = self._col_min_widths()
        self.table.setMinimumWidth(self._min_table_width())
        self.setMinimumWidth(max(780, self._min_table_width() + 216))
        self.table.setColumnWidth(0, max(_cmins[0], 92))
        self.table.setColumnWidth(1, max(_cmins[1], 170))
        self.table.setColumnWidth(2, max(_cmins[2], 275))
        self.table.setColumnWidth(3, max(_cmins[3], 172))
        self.table.setItemDelegateForColumn(1, FuriganaSourceDelegate(self.table, dialog=self))
        self.table.setItemDelegateForColumn(2, ProofreadTextDiffDelegate(self.table, dialog=self))
        self.table.setItemDelegateForColumn(3, ProofreadWrapNoteDelegate(self.table))
        hdr.sectionResized.connect(self._on_header_section_resized)
        hdr.filter_clicked.connect(self._open_column_filter_menu)
        self.table.itemChanged.connect(self._on_cell_edited)
        self.table.currentCellChanged.connect(self._on_row_selected)
        self.splitter.addWidget(self.table)
        self.splitter.splitterMoved.connect(lambda _p, _i: (self._fit_table_columns(), self._rescale_preview()))

        # لوحة المعاينة الجانبية (قابلة للتوسيع بحرية في المساحة المتاحة دون التغطية على الجدول)
        self.prev_grp = QGroupBox("معاينة اللوحة والفقاعة")
        self.prev_grp.setMinimumWidth(180)
        self.prev_grp.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        prev_l = QVBoxLayout(self.prev_grp)
        prev_l.setContentsMargins(8, 12, 8, 8)
        prev_l.setSpacing(8)
        self.preview_lbl = QLabel("اختر صفًّا من الجدول لمعاينة موضعه في اللوحة.")
        self.preview_lbl.setAlignment(Qt.AlignCenter)
        self.preview_lbl.setMinimumSize(140, 140)
        self.preview_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.preview_lbl.setWordWrap(True)
        self.preview_lbl.setStyleSheet(
            "background-color: #0d1119; border: 1px solid #2d364d; border-radius: 7px; "
            "color: #94a3b8; padding: 6px;"
        )
        prev_l.addWidget(self.preview_lbl, 1)

        btn_jump = QPushButton("فتح الصفحة وتحديد الفقاعة")
        btn_jump.setIcon(svg_icon("external-link", "#e2e8f0", 13))
        btn_jump.setIconSize(QSize(13, 13))
        btn_jump.setFixedHeight(30)
        set_widget_variant(btn_jump, "secondary")
        btn_jump.clicked.connect(self._jump_to_selected_bubble)
        prev_l.addWidget(btn_jump)
        self.splitter.addWidget(self.prev_grp)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([690, 340])
        self.root_layout.addWidget(self.splitter, 1)

        self.bot_bar_widget = QWidget()
        bot = QHBoxLayout(self.bot_bar_widget)
        bot.setContentsMargins(0, 0, 0, 0)
        bot.setSpacing(8)

        hint_lbl = QLabel("انقر بالزر الأيمن على أي صف لاقتراح ترجمة أو نسخ المصدر، واكتب ملاحظاتك مباشرةً في العمود الأخير.")
        hint_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")
        bot.addWidget(hint_lbl)
        bot.addStretch()

        self.btn_export_word = QPushButton("تصدير Word")
        self.btn_export_word.setIcon(svg_icon("file-text", "#93c5fd", 13))
        self.btn_export_word.setIconSize(QSize(13, 13))
        self.btn_export_word.setFixedHeight(30)
        set_widget_variant(self.btn_export_word, "secondary")
        self.btn_export_word.setToolTip("تصدير جميع الصفحات والفقاعات إلى ملف Word مع إبراز الإضافات والمحذوفات")
        self.btn_export_word.clicked.connect(self._export_to_word)

        self.btn_save = QPushButton("حفظ وتطبيق التعديلات")
        self.btn_save.setIcon(svg_icon("save", "#ffffff", 13))
        self.btn_save.setIconSize(QSize(13, 13))
        self.btn_save.setFixedHeight(30)
        set_widget_variant(self.btn_save, "primary")
        self.btn_save.clicked.connect(self._save_and_apply)

        self.btn_close = QPushButton("إغلاق")
        self.btn_close.setFixedHeight(30)
        set_widget_variant(self.btn_close, "secondary")
        self.btn_close.clicked.connect(self._on_close_clicked)

        bot.addWidget(self.btn_export_word)
        bot.addWidget(self.btn_save)
        bot.addWidget(self.btn_close)
        self.root_layout.addWidget(self.bot_bar_widget)

    def _on_row_selected(self, r, _c, _pr, _pc):
        self._update_bubble_preview(r)
        if self._is_docked and 0 <= r < len(self._rows_meta):
            self._jump_to_selected_bubble(row_override=r)

    def _open_glossary_shortcut(self):
        dlg = SeriesGlossaryDialog(self.main_window, parent=self)
        dlg.exec_()
        self._glossary_name = get_active_glossary_name()
        self._glossary = get_active_glossary_entries()
        self.btn_glossary.setText(f"القاموس: {self._glossary_name}")
        self._refresh_note_warnings()

    def _refresh_note_warnings(self):
        self._updating_table = True
        warn_count = 0
        for r, meta in enumerate(self._rows_meta):
            txt, fg, align, has_w = self._format_note_cell(meta)
            it_w = self.table.item(r, 3)
            if it_w is not None:
                it_w.setText(txt)
                it_w.setForeground(fg)
                it_w.setTextAlignment(align)
            if has_w or (meta.get("cur_note") or "").strip():
                warn_count += 1
        self._updating_table = False
        self.lbl_summary.setText(f"{len(self._rows_meta)} فقاعة | {warn_count} تنبيه/ملاحظة")
        self._apply_filters()

    def is_docked(self) -> bool:
        return bool(self._is_docked)

    def set_docked_mode(self, docked: bool):
        docked = bool(docked)
        dock_host = getattr(self.main_window, "align_dock_host", None)
        dock_layout = getattr(self.main_window, "align_dock_layout", None)
        if docked and (dock_host is None or dock_layout is None):
            return
        if docked == self._is_docked:
            self.show_in_current_mode()
            return

        self._is_docked = docked
        if docked:
            # إخفاء جدول المطابقة إن كان مرسىً في نفس المكان
            align_dlg = getattr(self.main_window, "subtitle_align_dialog", None)
            if align_dlg is not None and hasattr(align_dlg, "is_docked") and align_dlg.is_docked():
                align_dlg.hide_docked_panel()
            while dock_layout.count():
                old_it = dock_layout.takeAt(0)
                if old_it and old_it.widget() is not None and old_it.widget() is not self.content_widget:
                    dock_layout.removeWidget(old_it.widget())
            self._saved_floating_geo = self.saveGeometry()
            self._dialog_layout.removeWidget(self.content_widget)
            self.hide()
            dock_layout.addWidget(self.content_widget)
            self.root_layout.setContentsMargins(6, 4, 6, 4)
            self.root_layout.setSpacing(4)
            self.prev_grp.setVisible(False)
            self.btn_dock_bottom.setVisible(False)
            self.btn_undock.setVisible(True)
            self.btn_close_dock.setVisible(True)
            self.btn_close.setVisible(False)
            dock_host.setVisible(True)
            v_split = getattr(self.main_window, "outer_v_splitter", None)
            if v_split is not None:
                total_h = max(540, v_split.height())
                dock_h = max(210, min(320, int(total_h * 0.34)))
                v_split.setSizes([max(260, total_h - dock_h), dock_h])
        else:
            dock_layout.removeWidget(self.content_widget)
            dock_host.setVisible(False)
            self._dialog_layout.addWidget(self.content_widget)
            self.root_layout.setContentsMargins(12, 10, 12, 10)
            self.root_layout.setSpacing(8)
            self.prev_grp.setVisible(True)
            self.btn_dock_bottom.setVisible(True)
            self.btn_undock.setVisible(False)
            self.btn_close_dock.setVisible(False)
            self.btn_close.setVisible(True)
            if self._saved_floating_geo is not None:
                self.restoreGeometry(self._saved_floating_geo)
            self.show()
            self.raise_()
            self.activateWindow()
            QTimer.singleShot(0, self._clamp_splitter_and_fit)
        self._fit_table_columns()

    def _clamp_splitter_and_fit(self):
        if not hasattr(self, 'splitter') or not self.splitter.isVisible():
            return
        min_table = self._min_table_width()
        total = max(min_table + 180, self.splitter.width())
        sizes = self.splitter.sizes()
        if len(sizes) >= 2:
            if sizes[0] < min_table:
                self.splitter.setSizes([min_table, max(180, total - min_table)])
        self._fit_table_columns()
        self._rescale_preview()

    def hide_docked_panel(self):
        dock_host = getattr(self.main_window, "align_dock_host", None)
        dock_layout = getattr(self.main_window, "align_dock_layout", None)
        if dock_layout is not None:
            dock_layout.removeWidget(self.content_widget)
        if dock_host is not None:
            dock_host.setVisible(False)
        self._is_docked = False
        self._dialog_layout.addWidget(self.content_widget)
        self.prev_grp.setVisible(True)
        self.btn_dock_bottom.setVisible(True)
        self.btn_undock.setVisible(False)
        self.btn_close_dock.setVisible(False)
        self.btn_close.setVisible(True)

    def show_in_current_mode(self):
        if self._is_docked:
            dock_host = getattr(self.main_window, "align_dock_host", None)
            if dock_host is not None:
                dock_host.setVisible(True)
                v_split = getattr(self.main_window, "outer_v_splitter", None)
                if v_split is not None:
                    sizes = v_split.sizes()
                    if len(sizes) >= 2 and sizes[1] < 175:
                        total_h = max(540, sum(sizes))
                        dock_h = max(210, min(320, int(total_h * 0.34)))
                        v_split.setSizes([max(260, total_h - dock_h), dock_h])
        else:
            self.show()
            self.raise_()
            self.activateWindow()
        self._fit_table_columns()

    def _on_close_clicked(self):
        self._cancel_workers()
        if self._is_docked:
            self.hide_docked_panel()
        else:
            self.reject()

    def closeEvent(self, event):
        self._cancel_workers()
        super().closeEvent(event)

    def _cancel_workers(self):
        for w in list(self._active_workers):
            try:
                if w.isRunning():
                    w.wait(250)
            except Exception:
                pass
        self._active_workers.clear()

    def _col_min_widths(self):
        """الحد الأدنى لكل عمود = عرض اسم العمود الفعلي + مساحة صغيرة لسهم الفلتر والحاشية."""
        hdr_font = QFont(self.table.horizontalHeader().font())
        hdr_font.setPixelSize(12)
        hdr_font.setBold(True)
        fm = QFontMetrics(hdr_font)
        arrow_and_pad = 46
        mins = []
        for c in range(self.table.columnCount()):
            it = self.table.horizontalHeaderItem(c)
            lbl = it.text() if it is not None else ""
            mins.append(max(54, int(fm.horizontalAdvance(lbl)) + arrow_and_pad))
        return tuple(mins)

    def _min_table_width(self):
        """أقل عرض مسموح للجدول = مجموع الحدود الدنيا لرؤوس الأعمدة + هامش الإطار وشريط التمرير."""
        return sum(self._col_min_widths()) + 22

    def _fit_table_columns(self):
        """إبقاء مجموع عروض الأعمدة مطابقًا لعرض الجدول المرئي كي لا يخرج أي عمود من الشاشة."""
        if getattr(self, "_resizing_cols", False):
            return
        mins = self._col_min_widths()
        min_sum = sum(mins)
        vp_w = self.table.viewport().width()
        if vp_w < min_sum:
            return
        cur = [max(mins[i], self.table.columnWidth(i)) for i in range(4)]
        total = sum(cur)
        diff = vp_w - total
        if abs(diff) <= 1:
            return
        self._resizing_cols = True
        try:
            order = (2, 1, 3, 0)
            for idx in order:
                if diff == 0:
                    break
                if diff > 0:
                    cur[idx] += diff
                    diff = 0
                else:
                    room = cur[idx] - mins[idx]
                    take = min(room, -diff)
                    cur[idx] -= take
                    diff += take
            for i, w in enumerate(cur):
                self.table.setColumnWidth(i, int(w))
        finally:
            self._resizing_cols = False
        self._refresh_proofread_row_heights()

    def _on_header_section_resized(self, logical_idx, old_sz, new_sz):
        if getattr(self, "_resizing_cols", False):
            return
        mins = self._col_min_widths()
        vp_w = self.table.viewport().width()
        if vp_w < sum(mins):
            return
        neighbor = logical_idx + 1 if logical_idx < 3 else logical_idx - 1
        delta = new_sz - old_sz
        if delta == 0:
            return
        self._resizing_cols = True
        try:
            if new_sz < mins[logical_idx]:
                new_sz = mins[logical_idx]
                delta = new_sz - old_sz
                self.table.setColumnWidth(logical_idx, new_sz)
            cur = [self.table.columnWidth(i) for i in range(4)]
            target_n = cur[neighbor] - delta
            if target_n < mins[neighbor]:
                overflow = mins[neighbor] - target_n
                target_n = mins[neighbor]
                new_sz = max(mins[logical_idx], new_sz - overflow)
                self.table.setColumnWidth(logical_idx, new_sz)
            self.table.setColumnWidth(neighbor, target_n)
            total_now = sum(self.table.columnWidth(i) for i in range(4))
            rem = vp_w - total_now
            if rem != 0:
                adj = 2 if logical_idx != 2 else 1
                self.table.setColumnWidth(adj, max(mins[adj], self.table.columnWidth(adj) + rem))
        finally:
            self._resizing_cols = False
        self._refresh_proofread_row_heights()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_table_columns()
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(0, self._refresh_proofread_row_heights)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_table_columns()
        self._rescale_preview()

    def _load_episode_furigana_map(self):
        align_dlg = getattr(self.main_window, "subtitle_align_dialog", None)
        if align_dlg is not None and getattr(align_dlg, "_episode_furigana_map", None):
            return dict(align_dlg._episode_furigana_map)
        try:
            if os.path.exists(_SUB_ALIGN_CFG_PATH):
                with open(_SUB_ALIGN_CFG_PATH, "r", encoding="utf-8") as f:
                    jp_p = str((json.load(f) or {}).get("jp_path") or "").strip()
                if jp_p and os.path.exists(jp_p):
                    from subtitle_aligner import extract_episode_furigana_map
                    return extract_episode_furigana_map(jp_p)
        except Exception:
            pass
        return {}

    def _on_furigana_toggled(self, checked):
        self.show_furigana = bool(checked)
        if self.show_furigana and not self._episode_furigana_map:
            self._episode_furigana_map = self._load_episode_furigana_map()
        _save_furigana_pref(self.show_furigana)
        self._refresh_proofread_row_heights()
        self.table.viewport().update()

    def _update_single_row_height(self, r: int):
        if not hasattr(self, "table") or not (0 <= r < self.table.rowCount()):
            return
        from PyQt5.QtWidgets import QStyleOptionViewItem
        h_max = 38
        opt = QStyleOptionViewItem()
        opt.font = self.table.font()
        model = self.table.model()
        for c in (1, 2, 3):
            idx = model.index(r, c)
            delg = self.table.itemDelegateForColumn(c)
            if delg is not None:
                sh = delg.sizeHint(opt, idx)
                if sh.isValid():
                    h_max = max(h_max, sh.height())
        self.table.setRowHeight(r, min(280, max(38, int(h_max))))

    def _refresh_proofread_row_heights(self):
        if not hasattr(self, "table"):
            return
        self.table.setUpdatesEnabled(False)
        try:
            for r in range(self.table.rowCount()):
                self._update_single_row_height(r)
        finally:
            self.table.setUpdatesEnabled(True)

    def _populate_table(self):
        self._updating_table = True
        self.table.blockSignals(True)
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(self._rows_meta))
            warn_count = 0
            prev_page = None
            f_c = QFont("Arial", 10, QFont.Bold)
            jp_font = make_japanese_font(14)
            for r, meta in enumerate(self._rows_meta):
                p_num = meta["page_num"]

                # 0. الفقاعة (مطابق لجدول المطابقة P1-B1)
                it_code = QTableWidgetItem(meta["bubble_code"])
                it_code.setFlags(it_code.flags() & ~Qt.ItemIsEditable)
                it_code.setTextAlignment(Qt.AlignCenter)
                it_code.setFont(f_c)
                it_code.setForeground(QColor("#90caf9"))
                if p_num != prev_page:
                    it_code.setBackground(QColor("#1e293b"))
                    prev_page = p_num

                # 1. نص المصدر (للقراءة فقط، محاذاة يسار LTR بخط ياباني واضح)
                src_txt = meta.get("source_text") or ""
                it_src = QTableWidgetItem(src_txt if src_txt else "—")
                it_src.setFlags(it_src.flags() & ~Qt.ItemIsEditable)
                it_src.setTextAlignment(Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignVCenter if src_txt else Qt.AlignCenter)
                if src_txt:
                    it_src.setFont(jp_font)
                it_src.setForeground(QColor("#cbd5e1") if src_txt else QColor("#475569"))

                # 2. نص الفقاعة (قابل للتعديل، معروض كسطر متّصل بلا تقطيع أسطر)
                it_t = QTableWidgetItem(meta["cur_flat_text"])
                it_t.setTextAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)

                # 3. الملاحظات والقاموس (قابل للتحرير من المدقّق)
                note_disp, note_fg, note_align, has_w = self._format_note_cell(meta)
                it_w = QTableWidgetItem(note_disp)
                it_w.setTextAlignment(note_align)
                it_w.setForeground(note_fg)
                if has_w or (meta.get("cur_note") or "").strip():
                    warn_count += 1

                self.table.setItem(r, 0, it_code)
                self.table.setItem(r, 1, it_src)
                self.table.setItem(r, 2, it_t)
                self.table.setItem(r, 3, it_w)
                self._apply_row_edit_highlight(r)
            self._refresh_proofread_row_heights()
        finally:
            self.table.blockSignals(False)
            self.table.setUpdatesEnabled(True)
            self._updating_table = False
        self.lbl_summary.setText(f"{len(self._rows_meta)} فقاعة | {warn_count} تنبيه/ملاحظة")
        self._apply_filters()

    def _on_cell_edited(self, item):
        if self._updating_table:
            return
        r = item.row()
        col = item.column()
        if not (0 <= r < len(self._rows_meta)):
            return
        meta = self._rows_meta[r]
        if col == 2:
            new_flat = _flatten_single_line(item.text())
            meta["cur_flat_text"] = new_flat
            self._updating_table = True
            if item.text() != new_flat:
                item.setText(new_flat)
            n_disp, n_fg, n_align, _ = self._format_note_cell(meta)
            w_item = self.table.item(r, 3)
            if w_item is not None and not (meta.get("cur_note") or "").strip():
                w_item.setText(n_disp)
                w_item.setTextAlignment(n_align)
                w_item.setForeground(n_fg)
            self._updating_table = False
        elif col == 3:
            raw_note = item.text().strip()
            if raw_note == "—":
                raw_note = ""
            # تجنّب تحويل نص التنبيه التلقائي إلى ملاحظة مخصّصة إن لم يتغيّر عن التنبيه
            auto_w = self._compute_row_warnings(meta.get("cur_flat_text", ""), meta.get("source_text", ""))
            meta["cur_note"] = "" if (raw_note == auto_w and not meta.get("cur_note")) else raw_note
            self._updating_table = True
            n_disp, n_fg, n_align, _ = self._format_note_cell(meta)
            item.setText(n_disp)
            item.setTextAlignment(n_align)
            item.setForeground(n_fg)
            self._updating_table = False
        else:
            return

        self._apply_row_edit_highlight(r)
        self._update_single_row_height(r)
        warn_count = sum(
            1 for m in self._rows_meta
            if self._compute_row_warnings(m["cur_flat_text"], m.get("source_text", "")) or (m.get("cur_note") or "").strip()
        )
        self.lbl_summary.setText(f"{len(self._rows_meta)} فقاعة | {warn_count} تنبيه/ملاحظة")

    def _clear_all_column_filters(self):
        self._col_filters.clear()
        self._col_text_filters.clear()
        self._apply_filters()

    def _set_col_filter(self, col_idx, val):
        if not val or val == "ALL":
            self._col_filters.pop(col_idx, None)
        else:
            self._col_filters[col_idx] = val
        self._apply_filters()

    def _set_col_text_filter(self, col_idx, text):
        t = (text or "").strip()
        if not t:
            self._col_text_filters.pop(col_idx, None)
        else:
            self._col_text_filters[col_idx] = t
        self._apply_filters()

    def _row_matches_col_filter(self, meta, col_idx, val):
        if not val or val == "ALL":
            return True
        src_t = (meta.get("source_text") or "").strip()
        cur_t = meta.get("cur_flat_text") or ""
        orig_t = meta.get("orig_flat_text") or ""
        note_t = (meta.get("cur_note") or "").strip()
        w_str = self._compute_row_warnings(cur_t, src_t)

        if col_idx == 0:
            if val.startswith("PAGE:"):
                return str(meta.get("page_num")) == val[5:]
        elif col_idx == 1:
            if val == "HAS_SRC":
                return bool(src_t)
            if val == "NO_SRC":
                return not src_t
        elif col_idx == 2:
            if val == "MODIFIED":
                return cur_t != orig_t
            if val == "UNMODIFIED":
                return cur_t == orig_t
            if val == "LONG":
                return len(cur_t) > 60
        elif col_idx == 3:
            if val == "ANY_WARN_OR_NOTE":
                return bool(w_str) or bool(note_t)
            if val == "GLOSSARY_WARN":
                return bool(w_str)
            if val == "USER_NOTE":
                return bool(note_t)
            if val == "CLEAN":
                return (not w_str) and (not note_t)
        return True

    def _get_col_filter_label(self, col_idx, val):
        if col_idx == 0 and val.startswith("PAGE:"):
            return f"صفحة {val[5:]}"
        labels = {
            1: {"HAS_SRC": "بها مصدر", "NO_SRC": "بلا مصدر"},
            2: {"MODIFIED": "معدّلة", "UNMODIFIED": "غير معدّلة", "LONG": "طويلة"},
            3: {
                "ANY_WARN_OR_NOTE": "تنبيه/ملاحظة",
                "GLOSSARY_WARN": "تعارض قاموس",
                "USER_NOTE": "ملاحظة مدقّق",
                "CLEAN": "بلا تنبيهات",
            },
        }
        return labels.get(col_idx, {}).get(val, str(val))

    def _open_column_filter_menu(self, col_idx, anchor):
        cur_val = self._col_filters.get(col_idx, "ALL")
        cur_txt = self._col_text_filters.get(col_idx, "")

        def _cnt(v):
            return sum(1 for m in self._rows_meta if self._row_matches_col_filter(m, col_idx, v))

        if col_idx == 0:
            pages = sorted({m.get("page_num") for m in self._rows_meta if m.get("page_num") is not None})
            options = [("ALL", "كل الصفحات", len(self._rows_meta))]
            for pn in pages:
                key = f"PAGE:{pn}"
                options.append((key, f"صفحة {pn}", _cnt(key)))
            title, has_text = "تصفية: الفقاعة / الصفحة", False
        elif col_idx == 1:
            options = [
                ("ALL", "الكل", len(self._rows_meta)),
                ("HAS_SRC", "يحتوي على نص مصدر", _cnt("HAS_SRC")),
                ("NO_SRC", "بدون نص مصدر", _cnt("NO_SRC")),
            ]
            title, has_text = "تصفية: نص المصدر", True
        elif col_idx == 2:
            options = [
                ("ALL", "الكل", len(self._rows_meta)),
                ("MODIFIED", "معدّلة في هذه الجلسة", _cnt("MODIFIED")),
                ("UNMODIFIED", "غير معدّلة", _cnt("UNMODIFIED")),
                ("LONG", "طويلة (أكثر من 60 حرفًا)", _cnt("LONG")),
            ]
            title, has_text = "تصفية: نص الفقاعة", True
        elif col_idx == 3:
            options = [
                ("ALL", "الكل", len(self._rows_meta)),
                ("ANY_WARN_OR_NOTE", "التنبيهات والملاحظات فقط", _cnt("ANY_WARN_OR_NOTE")),
                ("GLOSSARY_WARN", "تعارضات القاموس فقط", _cnt("GLOSSARY_WARN")),
                ("USER_NOTE", "ملاحظات المدقّق فقط", _cnt("USER_NOTE")),
                ("CLEAN", "بلا تنبيهات أو ملاحظات", _cnt("CLEAN")),
            ]
            title, has_text = "تصفية: الملاحظات والقاموس", True
        else:
            return

        show_column_filter_menu(
            self,
            anchor,
            title=title,
            options=options,
            current_value=cur_val,
            on_select=lambda v, c=col_idx: self._set_col_filter(c, v),
            text_filter=cur_txt if has_text else None,
            on_text_change=(lambda t, c=col_idx: self._set_col_text_filter(c, t)) if has_text else None,
            show_reset_all=bool(self._col_filters or self._col_text_filters),
            on_reset_all=self._clear_all_column_filters,
        )

    def _apply_filters(self):
        q = self.search_edit.text().strip().lower()
        hdr = self.table.horizontalHeader()
        active_cnt = 0
        if isinstance(hdr, FilterableHeaderView):
            for c_idx in range(4):
                c_val = self._col_filters.get(c_idx, "ALL")
                c_txt = self._col_text_filters.get(c_idx, "")
                parts = []
                if c_val and c_val != "ALL":
                    parts.append(self._get_col_filter_label(c_idx, c_val))
                if c_txt:
                    parts.append(f"«{c_txt}»")
                is_act = bool(parts)
                if is_act:
                    active_cnt += 1
                hdr.set_column_filter_active(c_idx, is_act, " + ".join(parts))
        if hasattr(self, "btn_clear_col_filters"):
            self.btn_clear_col_filters.setVisible(active_cnt > 0)
            if active_cnt > 0:
                self.btn_clear_col_filters.setText(f"مسح الفلاتر ({active_cnt})")

        for r, meta in enumerate(self._rows_meta):
            txt_l = meta["cur_flat_text"].lower()
            src_l = (meta.get("source_text") or "").lower()
            note_l = (meta.get("cur_note") or "").lower()
            code_l = meta.get("bubble_code", "").lower()
            w_str = self._compute_row_warnings(meta["cur_flat_text"], meta.get("source_text", ""))
            hide = False
            if q and q not in txt_l and q not in src_l and q not in note_l and q not in code_l and q not in w_str.lower():
                hide = True
            if not hide and self._col_filters:
                for c_idx, c_val in self._col_filters.items():
                    if not self._row_matches_col_filter(meta, c_idx, c_val):
                        hide = True
                        break
            if not hide and self._col_text_filters:
                for c_idx, c_txt in self._col_text_filters.items():
                    tl = c_txt.lower()
                    if c_idx == 1 and tl not in src_l:
                        hide = True
                    elif c_idx == 2 and tl not in txt_l:
                        hide = True
                    elif c_idx == 3 and tl not in note_l and tl not in w_str.lower():
                        hide = True
            self.table.setRowHidden(r, hide)

    def _show_context_menu(self, pos):
        item = self.table.itemAt(pos)
        if not item:
            return
        row = item.row()
        if not (0 <= row < len(self._rows_meta)):
            return
        self.table.selectRow(row)
        meta = self._rows_meta[row]

        menu = QMenu(self)
        menu.setLayoutDirection(Qt.RightToLeft)
        act_suggest = menu.addAction(svg_icon("sparkles", "#fde68a", 14), "اقتراح ترجمة")
        act_jump = menu.addAction(svg_icon("external-link", "#93c5fd", 14), "فتح الصفحة وتحديد الفقاعة")
        act_copy_src = None
        if meta.get("source_text"):
            act_copy_src = menu.addAction(svg_icon("copy", "#cbd5e1", 14), "نسخ نص المصدر")
        act_accept_diff = None
        if (meta.get("cur_flat_text", "") or "") != (meta.get("orig_flat_text", "") or ""):
            act_accept_diff = menu.addAction(svg_icon("check", "#34d399", 14), "اعتماد التعديل وإزالة التلوين")

        chosen = menu.exec_(self.table.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == act_suggest:
            self._suggest_translation_for_row(row)
        elif chosen == act_jump:
            self._jump_to_selected_bubble(row_override=row)
        elif act_copy_src is not None and chosen == act_copy_src:
            QApplication.clipboard().setText(meta["source_text"])
        elif act_accept_diff is not None and chosen == act_accept_diff:
            meta["orig_flat_text"] = meta["cur_flat_text"]
            meta["t_dict"].pop("proofread_orig_text", None)
            self._apply_row_edit_highlight(row)
            if hasattr(self.main_window, "queue_session_save"):
                self.main_window.queue_session_save()
            if hasattr(self.main_window, "save_current_project"):
                self.main_window.save_current_project(show_msg=False)

    def _suggest_translation_for_row(self, row: int):
        if not (0 <= row < len(self._rows_meta)):
            return
        meta = self._rows_meta[row]
        src_txt = (meta.get("source_text") or "").strip()
        if not src_txt:
            QMessageBox.information(self, "اقتراح ترجمة", "لا يوجد نص مصدر مستخرج لهذه الفقاعة بعد.")
            return
        if not confirm_ai_first_use("ai_translation", parent=self):
            return
        cm = _get_cleaner_module()
        if cm is None:
            QMessageBox.warning(self, "اقتراح ترجمة", "تعذّر الوصول إلى خدمة اقتراح الترجمة.")
            return

        prev_lines = [m["source_text"] for m in self._rows_meta[max(0, row - 4):row] if m.get("source_text")]
        next_lines = [m["source_text"] for m in self._rows_meta[row + 1:row + 5] if m.get("source_text")]
        api_cfg = None
        try:
            api_mod = getattr(cm, "api_translator", None)
            if api_mod is not None:
                api_cfg = api_mod.load_api_translation_config()
        except Exception:
            api_cfg = None

        session_key = ""
        try:
            imgs = getattr(self.main_window, "images_list", None) or []
            if imgs:
                session_key = os.path.dirname(os.path.abspath(imgs[0]))
        except Exception:
            session_key = ""

        if hasattr(self.main_window, "status_bar") and self.main_window.status_bar:
            self.main_window.status_bar.showMessage("جارٍ اقتراح الترجمة للفقاعة...", 4000)

        worker = cm.TranslationSuggestionWorker(
            row, src_txt,
            prev_lines=prev_lines,
            next_lines=next_lines,
            api_cfg=api_cfg,
            session_key=session_key,
            parent=self,
        )
        worker.suggestion_ready.connect(self._on_suggestion_ready)
        worker.finished.connect(lambda w=worker: self._active_workers.remove(w) if w in self._active_workers else None)
        self._active_workers.append(worker)
        worker.start()

    def _on_suggestion_ready(self, row_idx: int, trans_text: str, err_msg: str):
        if not (0 <= row_idx < len(self._rows_meta)):
            return
        if err_msg and not trans_text:
            QMessageBox.warning(self, "اقتراح ترجمة", f"تعذّر جلب اقتراح الترجمة:\n{err_msg}")
            return
        if not trans_text:
            return
        flat_tr = _flatten_single_line(trans_text)
        meta = self._rows_meta[row_idx]
        meta["cur_flat_text"] = flat_tr
        self._updating_table = True
        it_t = self.table.item(row_idx, 2)
        if it_t is not None:
            it_t.setText(flat_tr)
        self._updating_table = False
        self._apply_row_edit_highlight(row_idx)
        self._refresh_note_warnings()
        self._refresh_proofread_row_heights()
        if hasattr(self.main_window, "status_bar") and self.main_window.status_bar:
            self.main_window.status_bar.showMessage(f"أُدرج اقتراح الترجمة في {meta['bubble_code']} — راجعه قبل الحفظ.", 4500)

    def _rescale_preview(self):
        if self._last_preview_pm is not None and not self._last_preview_pm.isNull():
            sz = self.preview_lbl.contentsRect().adjusted(4, 4, -4, -4).size()
            if sz.width() > 20 and sz.height() > 20:
                self.preview_lbl.setPixmap(self._last_preview_pm.scaled(sz, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _update_bubble_preview(self, row: int):
        if not (0 <= row < len(self._rows_meta)):
            return
        meta = self._rows_meta[row]
        fp = meta["fp"]
        t_dict = meta["t_dict"]
        if fp not in self._page_img_cache:
            self._page_img_cache[fp] = _read_bgr_unicode(fp)
        img = self._page_img_cache.get(fp)
        if img is None:
            self._last_preview_pm = None
            self.preview_lbl.setText("تعذّر تحميل معاينة الصفحة.")
            return
        h, w = img.shape[:2]
        bx1 = by1 = bx2 = by2 = None

        # 1. أولوية لمضلع الفقاعة الكامل
        poly = t_dict.get("bubble_poly") or t_dict.get("src_bubble_poly")
        if isinstance(poly, (list, tuple)) and len(poly) >= 3:
            xs, ys = [], []
            for pt in poly:
                try:
                    xs.append(float(pt[0]))
                    ys.append(float(pt[1]))
                except Exception:
                    pass
            if xs and ys and (max(xs) - min(xs) > 4.0) and (max(ys) - min(ys) > 4.0):
                bx1, by1, bx2, by2 = min(xs), min(ys), max(xs), max(ys)

        # 2. المستطيل الأصلي للفقاعة
        if bx1 is None:
            obr = t_dict.get("orig_bubble_rect")
            if isinstance(obr, (list, tuple)) and len(obr) >= 4:
                ox, oy, ow, oh = float(obr[0]), float(obr[1]), float(obr[2]), float(obr[3])
                if ow > 4.0 and oh > 4.0:
                    bx1, by1, bx2, by2 = ox, oy, ox + ow, oy + oh

        # 3. صندوق OCR المطابق
        if bx1 is None:
            obb = meta.get("ocr_bbox")
            if isinstance(obb, (list, tuple)) and len(obb) >= 4:
                ox, oy, ow, oh = float(obb[0]), float(obb[1]), float(obb[2]), float(obb[3])
                if ow > 4.0 and oh > 4.0:
                    bx1, by1, bx2, by2 = ox, oy, ox + ow, oy + oh

        # 4. حدود عنصر النص الحيّ في المشهد
        if bx1 is None:
            t_item = t_dict.get("item")
            if t_item is not None:
                try:
                    sr = t_item.sceneBoundingRect()
                    if sr.width() > 4.0 and sr.height() > 4.0:
                        bx1, by1, bx2, by2 = float(sr.left()), float(sr.top()), float(sr.right()), float(sr.bottom())
                except RuntimeError:
                    pass

        # 5. احتياط من الأبعاد المحفوظة
        if bx1 is None:
            bw_fb = float(t_dict.get("width", 140) or 140)
            bh_fb = float(t_dict.get("target_h", 0) or 0) or max(60.0, min(280.0, bw_fb * 0.95))
            cx_fb = float(t_dict.get("center_x", float(t_dict.get("x", w * 0.5)) + bw_fb * 0.5))
            cy_fb = float(t_dict.get("center_y", float(t_dict.get("y", h * 0.5)) + bh_fb * 0.5))
            bx1, by1, bx2, by2 = cx_fb - bw_fb * 0.5, cy_fb - bh_fb * 0.5, cx_fb + bw_fb * 0.5, cy_fb + bh_fb * 0.5

        margin_b = 6.0
        bx1 = max(0.0, bx1 - margin_b)
        by1 = max(0.0, by1 - margin_b)
        bx2 = min(float(w - 1), bx2 + margin_b)
        by2 = min(float(h - 1), by2 + margin_b)
        bw = max(12.0, bx2 - bx1)
        bh = max(12.0, by2 - by1)
        cx = (bx1 + bx2) * 0.5
        cy = (by1 + by2) * 0.5

        # مشهد أوسع ليظهر سياق اللوحة كاملًا حول الفقاعة مع بقاء الإطار الأزرق كاملًا داخل القصّ
        pad_x = max(320.0, bw * 1.8, w * 0.28)
        pad_y = max(300.0, bh * 1.8, h * 0.24)
        x1 = max(0, int(min(bx1 - 12.0, cx - pad_x)))
        y1 = max(0, int(min(by1 - 12.0, cy - pad_y)))
        x2 = min(w, int(max(bx2 + 12.0, cx + pad_x)))
        y2 = min(h, int(max(by2 + 12.0, cy + pad_y)))
        crop = img[y1:y2, x1:x2].copy()

        rx1 = max(0, int(round(bx1)) - x1)
        rx2 = min(crop.shape[1] - 1, int(round(bx2)) - x1)
        ry1 = max(0, int(round(by1)) - y1)
        ry2 = min(crop.shape[0] - 1, int(round(by2)) - y1)
        thick = max(2, int(round(max(crop.shape[:2]) / 260.0)))
        cv2.rectangle(crop, (rx1, ry1), (rx2, ry2), (238, 211, 34), thick)
        self._last_preview_pm = _bgr_to_qpixmap(crop)
        self._rescale_preview()

    def _jump_to_selected_bubble(self, _checked=False, row_override=None):
        r = row_override if row_override is not None else self.table.currentRow()
        if not (0 <= r < len(self._rows_meta)):
            return
        meta = self._rows_meta[r]
        fp = meta["fp"]
        t_dict = meta["t_dict"]
        images_list = getattr(self.main_window, "images_list", []) or []
        if fp in images_list and hasattr(self.main_window, "list_widget"):
            if self.main_window.current_index != images_list.index(fp):
                self.main_window.list_widget.setCurrentRow(images_list.index(fp))
        t_item = t_dict.get("item")
        if t_item is not None and hasattr(self.main_window, "scene"):
            try:
                self.main_window.scene.clearSelection()
                t_item.setSelected(True)
                self.main_window.view.centerOn(t_item)
            except RuntimeError:
                pass

    def _export_to_word(self):
        if not self._rows_meta:
            QMessageBox.information(self, "تصدير Word", "لا توجد فقاعات لتصديرها.")
            return
        ch_dir = ""
        ch_name = ""
        imgs = getattr(self.main_window, "images_list", None) or []
        if imgs:
            ch_dir = os.path.dirname(os.path.abspath(imgs[0]))
            ch_name = os.path.basename(ch_dir)
        default_name = f"تدقيق_{ch_name}.docx" if ch_name else "تدقيق_الفصل.docx"
        start_dir = ch_dir or get_last_dialog_dir("proofread_export", os.path.expanduser("~"))
        from ui_theme import pick_save_file
        out_path = pick_save_file(
            self,
            title="تصدير تقرير التدقيق (Word)",
            start_dir=start_dir,
            default_name=default_name,
            extensions=(".docx",),
            filter_str="ملف Word (*.docx)",
        )
        if not out_path:
            return
        remember_dialog_dir("proofread_export", out_path)
        ok, res = export_proofread_to_docx(out_path, self._rows_meta, chapter_title=ch_name)
        if ok:
            if hasattr(self.main_window, "status_bar") and self.main_window.status_bar:
                self.main_window.status_bar.showMessage(f"حُفظ ملف التدقيق: {res}", 5000)
            QMessageBox.information(self, "تصدير Word", f"حُفظ ملف التدقيق بنجاح في:\n{res}")
        else:
            QMessageBox.warning(self, "تصدير Word", f"تعذّر تصدير ملف Word:\n{res}")

    def _save_and_apply(self):
        changes = []
        notes_changed = False
        meta_changed = False
        for m in self._rows_meta:
            cur_flat = m["cur_flat_text"]
            orig_flat = m["orig_flat_text"]
            applied_flat = m.get("applied_flat_text", orig_flat)
            if cur_flat != orig_flat:
                if m["t_dict"].get("proofread_orig_text") != orig_flat:
                    m["t_dict"]["proofread_orig_text"] = orig_flat
                    meta_changed = True
            else:
                if "proofread_orig_text" in m["t_dict"]:
                    m["t_dict"].pop("proofread_orig_text", None)
                    meta_changed = True
            if cur_flat != applied_flat:
                changes.append((m["fp"], m["t_dict"], m.get("applied_raw_text", m["orig_raw_text"]), cur_flat))
                m["applied_raw_text"] = cur_flat
                m["applied_flat_text"] = cur_flat
            if m["cur_note"] != m["orig_note"]:
                if m["cur_note"]:
                    m["t_dict"]["proofread_note"] = m["cur_note"]
                else:
                    m["t_dict"].pop("proofread_note", None)
                m["orig_note"] = m["cur_note"]
                notes_changed = True
        if changes and hasattr(self.main_window, "apply_bulk_text_replacements"):
            self.main_window.apply_bulk_text_replacements(changes, "تعديلات التدقيق السريع للفصل")
        elif (notes_changed or meta_changed) and hasattr(self.main_window, "queue_session_save"):
            self.main_window.queue_session_save()
            if hasattr(self.main_window, "status_bar") and self.main_window.status_bar:
                self.main_window.status_bar.showMessage("حُفظت تعديلات وملاحظات التدقيق.", 3000)
        if (changes or notes_changed or meta_changed) and hasattr(self.main_window, "save_current_project"):
            self.main_window.save_current_project(show_msg=False)
        if not self._is_docked:
            self.accept()


# ===========================================================================
# 4. حزمة إعدادات الفريق (Team Settings Pack)
# ===========================================================================

def export_team_pack(out_path: str, payload: dict) -> bool:
    doc = {
        "format": "Mutarris_Team_Pack",
        "version": "1.0",
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "data": payload or {},
    }
    try:
        _atomic_write_json(out_path, doc)
        return True
    except Exception:
        return False


def load_team_pack(in_path: str):
    if not in_path or not os.path.exists(in_path):
        return None, "ملف الحزمة غير موجود."
    try:
        with open(in_path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        if not isinstance(doc, dict) or doc.get("format") != "Mutarris_Team_Pack":
            return None, "هذا الملف ليس حزمة إعدادات صالحة لبرنامج المُطَرِّس."
        return doc.get("data", {}) or {}, ""
    except Exception as e:
        return None, f"تعذّرت قراءة ملف الحزمة: {e}"


class TeamPackDialog(QDialog):
    """نافذة تصدير واستيراد حزمة إعدادات الفريق في ملف واحد."""

    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self.main_window = main_window
        self.setWindowTitle("حزمة إعدادات الفريق")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(540)
        self.setSizeGripEnabled(False)
        self._loaded_pack_data = None
        self._build_ui()
        install_rtl_button_icon_fix(self)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSizeConstraint(QLayout.SetFixedSize)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        desc = QLabel(
            "شارك إعدادات فريقك في ملف واحد يشمل القوالب الجاهزة وقائمة الخطوط وإعدادات الشعار "
            "وقاموس مصطلحات العمل وترتيب الشريط العلوي."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        root.addWidget(desc)

        tabs = QTabWidget()

        # تبويب التصدير
        exp_tab = QWidget()
        exp_l = QVBoxLayout(exp_tab)
        exp_l.setSpacing(8)
        exp_grp = QGroupBox("اختر ما تريد تضمينه في الحزمة")
        eg_l = QVBoxLayout(exp_grp)
        self.cb_exp_presets = QCheckBox("القوالب الجاهزة لتنسيق النصوص")
        self.cb_exp_presets.setChecked(True)
        self.cb_exp_fonts = QCheckBox("قائمة خطوط المانغا المعتمدة")
        self.cb_exp_fonts.setChecked(True)
        self.cb_exp_watermark = QCheckBox("إعدادات الشعار النصي وموضعه (دون مسار الصور المحلية)")
        self.cb_exp_watermark.setChecked(True)
        self.cb_exp_glossary = QCheckBox("قاموس مصطلحات وأسماء العمل الحالي")
        self.cb_exp_glossary.setChecked(True)
        self.cb_exp_toolbar = QCheckBox("ترتيب وتخصيص أدوات الشريط العلوي")
        self.cb_exp_toolbar.setChecked(True)
        for cb in (self.cb_exp_presets, self.cb_exp_fonts, self.cb_exp_watermark, self.cb_exp_glossary, self.cb_exp_toolbar):
            eg_l.addWidget(cb)
        exp_l.addWidget(exp_grp)

        btn_export = QPushButton("تصدير حزمة الفريق...")
        btn_export.setIcon(svg_icon("download", "#ffffff", 14))
        btn_export.setIconSize(QSize(14, 14))
        btn_export.setFixedHeight(30)
        set_widget_variant(btn_export, "primary")
        btn_export.clicked.connect(self._do_export)
        exp_l.addWidget(btn_export)
        exp_l.addStretch()
        tabs.addTab(exp_tab, "تصدير حزمة")

        # تبويب الاستيراد
        imp_tab = QWidget()
        imp_l = QVBoxLayout(imp_tab)
        imp_l.setSpacing(8)
        btn_pick = QPushButton("اختيار ملف حزمة الفريق...")
        btn_pick.setIcon(svg_icon("folder", "#e2e8f0", 14))
        btn_pick.setIconSize(QSize(14, 14))
        btn_pick.setFixedHeight(30)
        set_widget_variant(btn_pick, "secondary")
        btn_pick.clicked.connect(self._pick_import_file)
        imp_l.addWidget(btn_pick)

        self.lbl_pack_summary = QLabel("لم يُختر ملف بعد.")
        self.lbl_pack_summary.setWordWrap(True)
        self.lbl_pack_summary.setStyleSheet(
            "background-color: #14161c; border: 1px solid #2c2f3e; border-radius: 6px; padding: 10px; color: #cbd5e1;"
        )
        imp_l.addWidget(self.lbl_pack_summary)

        imp_btns = QHBoxLayout()
        self.btn_imp_merge = QPushButton("دمج مع إعداداتي")
        self.btn_imp_merge.setFixedHeight(30)
        self.btn_imp_merge.setEnabled(False)
        set_widget_variant(self.btn_imp_merge, "teal")
        self.btn_imp_merge.clicked.connect(lambda: self._do_import(replace=False))

        self.btn_imp_replace = QPushButton("استبدال الإعدادات")
        self.btn_imp_replace.setFixedHeight(30)
        self.btn_imp_replace.setEnabled(False)
        set_widget_variant(self.btn_imp_replace, "primary")
        self.btn_imp_replace.clicked.connect(lambda: self._do_import(replace=True))

        imp_btns.addWidget(self.btn_imp_merge)
        imp_btns.addWidget(self.btn_imp_replace)
        imp_l.addLayout(imp_btns)
        imp_l.addStretch()
        tabs.addTab(imp_tab, "استيراد حزمة")

        root.addWidget(tabs, 1)

        close_row = QHBoxLayout()
        close_row.addStretch()
        btn_close = QPushButton("إغلاق")
        btn_close.setFixedHeight(30)
        set_widget_variant(btn_close, "secondary")
        btn_close.clicked.connect(self.reject)
        close_row.addWidget(btn_close)
        root.addLayout(close_row)

    def _do_export(self):
        from ui_theme import pick_save_file
        out_path = pick_save_file(
            self,
            "حفظ حزمة إعدادات الفريق",
            get_last_dialog_dir("team_pack"),
            default_name="حزمة_فريق_المطرس.json",
            extensions=(".json",),
        )
        if not out_path:
            return
        remember_dialog_dir("team_pack", out_path)
        payload = {}
        if self.cb_exp_presets.isChecked() and hasattr(self.main_window, "presets"):
            payload["presets"] = list(self.main_window.presets)
        if self.cb_exp_fonts.isChecked() and hasattr(self.main_window, "manga_fonts"):
            payload["fonts"] = list(self.main_window.manga_fonts)
        if self.cb_exp_watermark.isChecked() and hasattr(self.main_window, "watermark_config"):
            wm_copy = dict(self.main_window.watermark_config)
            wm_copy.pop("image_path", None)
            payload["watermark"] = wm_copy
        if self.cb_exp_glossary.isChecked():
            payload["glossaries"] = load_glossaries_store()
            payload["glossary"] = get_active_glossary_entries()
        if self.cb_exp_toolbar.isChecked():
            payload["toolbar_config"] = load_toolbar_config()

        if export_team_pack(out_path, payload):
            QMessageBox.information(self, "تصدير الحزمة", "حُفظت حزمة إعدادات الفريق بنجاح.")
        else:
            QMessageBox.warning(self, "خطأ", "تعذّر حفظ ملف حزمة إعدادات الفريق.")

    def _pick_import_file(self):
        from ui_theme import pick_open_file
        start_dir = get_last_dialog_dir("team_pack")
        in_path = pick_open_file(
            self,
            "اختيار حزمة إعدادات الفريق",
            start_dir,
            extensions=(".json",),
        )
        if not in_path:
            return
        remember_dialog_dir("team_pack", in_path)
        data, err = load_team_pack(in_path)
        if err:
            QMessageBox.warning(self, "حزمة غير صالحة", err)
            return
        self._loaded_pack_data = data
        parts = []
        if "presets" in data:
            parts.append(f"• القوالب الجاهزة: {len(data['presets'])}")
        if "fonts" in data:
            parts.append(f"• قائمة الخطوط: {len(data['fonts'])}")
        if "watermark" in data:
            parts.append("• إعدادات الشعار النصي وموضعه")
        if "glossaries" in data and isinstance(data["glossaries"], dict):
            d_map = data["glossaries"].get("dictionaries", {}) or {}
            total_terms = sum(len(v) for v in d_map.values() if isinstance(v, list))
            parts.append(f"• القواميس: {len(d_map)} ({total_terms} مصطلح)")
        elif "glossary" in data:
            parts.append(f"• مصطلحات القاموس: {len(data['glossary'])}")
        if "toolbar_config" in data:
            parts.append("• ترتيب أدوات الشريط العلوي")
        self.lbl_pack_summary.setText("محتويات الحزمة:\n" + ("\n".join(parts) if parts else "الحزمة فارغة."))
        self.btn_imp_merge.setEnabled(bool(parts))
        self.btn_imp_replace.setEnabled(bool(parts))

    def _do_import(self, replace: bool):
        if not self._loaded_pack_data:
            return
        if hasattr(self.main_window, "apply_team_pack_data"):
            self.main_window.apply_team_pack_data(self._loaded_pack_data, replace=replace)
        QMessageBox.information(
            self,
            "استيراد الحزمة",
            "استوردنا إعدادات الفريق وحدّثنا الواجهة فورًا.",
        )
        self.accept()


# ===========================================================================
# 5. تخصيص وترتيب أدوات الشريط العلوي وقائمة «متقدم»
# ===========================================================================

def _default_toolbar_config() -> list:
    return [
        {"id": it["id"], "pinned": bool(it["default_pinned"])}
        for it in TOOLBAR_DEFAULT_ITEMS
    ]


def normalize_toolbar_config(raw_cfg) -> list:
    seen = set()
    result = []
    if isinstance(raw_cfg, list):
        for entry in raw_cfg:
            if not isinstance(entry, dict):
                continue
            tid = str(entry.get("id", "") or "").strip()
            if tid in _TOOLBAR_ITEMS_MAP and tid not in seen:
                result.append({"id": tid, "pinned": bool(entry.get("pinned", _TOOLBAR_ITEMS_MAP[tid]["default_pinned"]))})
                seen.add(tid)
    for it in TOOLBAR_DEFAULT_ITEMS:
        if it["id"] not in seen:
            result.append({"id": it["id"], "pinned": bool(it["default_pinned"])})
    return result


def load_toolbar_config(config_path: str = None) -> list:
    p = config_path or TOOLBAR_CONFIG_PATH
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            return normalize_toolbar_config(data)
        except Exception:
            pass
    return _default_toolbar_config()


def save_toolbar_config(cfg: list, config_path: str = None) -> bool:
    p = config_path or TOOLBAR_CONFIG_PATH
    try:
        _atomic_write_json(p, normalize_toolbar_config(cfg))
        return True
    except Exception:
        return False


class ToolbarCustomizerDialog(QDialog):
    """نافذة اختيار الأدوات الظاهرة في الشريط العلوي وترتيبها مع أدوات قائمة «متقدم»."""

    def __init__(self, current_config, on_apply=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ترتيب وتخصيص أدوات الشريط العلوي")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(460, 440)
        self.resize(520, 520)
        self._on_apply = on_apply
        self._cfg = normalize_toolbar_config(current_config)
        self._build_ui()
        self._populate_list()
        install_rtl_button_icon_fix(self)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        hint = QLabel(
            "فعّل المربع لإظهار الأداة مباشرةً في الشريط العلوي، وألغِ التحديد لطيّها خلف السهم في بداية الشريط. "
            "استخدم زري «تقديم» و«تأخير» لتغيير ترتيب الأدوات."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        root.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(8)

        self.list_widget = QListWidget()
        self.list_widget.setLayoutDirection(Qt.RightToLeft)
        self.list_widget.setDragDropMode(QListWidget.InternalMove)
        self.list_widget.setDefaultDropAction(Qt.MoveAction)
        body.addWidget(self.list_widget, 1)

        order_col = QVBoxLayout()
        order_col.setSpacing(6)
        btn_up = QPushButton("تقديم")
        btn_up.setIcon(svg_icon("arrow-up", "#e2e8f0", 13))
        btn_up.setIconSize(QSize(13, 13))
        btn_up.setFixedHeight(30)
        set_widget_variant(btn_up, "secondary")
        btn_up.clicked.connect(lambda: self._move_current(-1))

        btn_down = QPushButton("تأخير")
        btn_down.setIcon(svg_icon("arrow-down", "#e2e8f0", 13))
        btn_down.setIconSize(QSize(13, 13))
        btn_down.setFixedHeight(30)
        set_widget_variant(btn_down, "secondary")
        btn_down.clicked.connect(lambda: self._move_current(1))

        btn_reset = QPushButton("الافتراضي")
        btn_reset.setIcon(svg_icon("rotate-ccw", "#e2e8f0", 13))
        btn_reset.setIconSize(QSize(13, 13))
        btn_reset.setFixedHeight(30)
        set_widget_variant(btn_reset, "secondary")
        btn_reset.clicked.connect(self._reset_defaults)

        order_col.addWidget(btn_up)
        order_col.addWidget(btn_down)
        order_col.addSpacing(8)
        order_col.addWidget(btn_reset)
        order_col.addStretch()
        body.addLayout(order_col)
        root.addLayout(body, 1)

        bot = QHBoxLayout()
        bot.addStretch()
        btn_save = QPushButton("حفظ وتطبيق")
        btn_save.setIcon(svg_icon("check", "#ffffff", 13))
        btn_save.setIconSize(QSize(13, 13))
        btn_save.setFixedHeight(30)
        set_widget_variant(btn_save, "primary")
        btn_save.clicked.connect(self._save_and_apply)

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.setFixedHeight(30)
        set_widget_variant(btn_cancel, "secondary")
        btn_cancel.clicked.connect(self.reject)

        bot.addWidget(btn_save)
        bot.addWidget(btn_cancel)
        root.addLayout(bot)

    def _populate_list(self):
        self.list_widget.clear()
        for entry in self._cfg:
            tid = entry["id"]
            meta = _TOOLBAR_ITEMS_MAP[tid]
            label = meta["label"]
            if meta["shortcut"]:
                label = f"{label} ({meta['shortcut']})"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, tid)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            item.setCheckState(Qt.Checked if entry["pinned"] else Qt.Unchecked)
            self.list_widget.addItem(item)

    def _move_current(self, delta: int):
        row = self.list_widget.currentRow()
        if row < 0:
            return
        target = row + delta
        if not (0 <= target < self.list_widget.count()):
            return
        cur = self.list_widget.item(row)
        chk = cur.checkState()
        tid = cur.data(Qt.UserRole)
        item = self.list_widget.takeItem(row)
        item.setData(Qt.UserRole, tid)
        item.setCheckState(chk)
        self.list_widget.insertItem(target, item)
        self.list_widget.setCurrentRow(target)

    def _reset_defaults(self):
        self._cfg = _default_toolbar_config()
        self._populate_list()

    def get_config(self) -> list:
        out = []
        for i in range(self.list_widget.count()):
            it = self.list_widget.item(i)
            out.append({
                "id": it.data(Qt.UserRole),
                "pinned": it.checkState() == Qt.Checked,
            })
        return normalize_toolbar_config(out)

    def _save_and_apply(self):
        cfg = self.get_config()
        self._cfg = cfg
        save_toolbar_config(cfg)
        if callable(self._on_apply):
            self._on_apply(cfg)
        self.accept()


# ==============================================================================
# مشاركة وتسليم الفصل بين أعضاء الفريق (مبيّض ← مترجم ← منسّق ← مدقّق)
# ==============================================================================

HANDOFF_META_FILENAME = "handoff_meta.json"
HANDOFF_PROJECT_FILES = (
    "project.mutarris",
    ".cleanmanga_sub_align_cache.json",
    ".cleanmanga_ocr_cache.json",
    ".mutarris_glossary.json",
)
HANDOFF_MASKS_DIR = ".mutarris_masks"
HANDOFF_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")


def _is_safe_zip_member(name: str, target_root: str) -> bool:
    if not name or name.startswith("/") or name.startswith("\\"):
        return False
    norm = name.replace("\\", "/")
    if norm.startswith("../") or "/../" in norm or norm == ".." or ":" in norm.split("/")[0]:
        return False
    dest = os.path.realpath(os.path.join(target_root, *norm.split("/")))
    root_real = os.path.realpath(target_root)
    return dest == root_real or dest.startswith(root_real + os.sep)


def _format_bytes_human(num_bytes: int) -> str:
    n = float(max(0, num_bytes))
    for unit in ("بايت", "ك.ب", "م.ب", "ج.ب"):
        if n < 1024.0 or unit == "ج.ب":
            return f"{n:.1f} {unit}" if unit != "بايت" else f"{int(n)} {unit}"
        n /= 1024.0
    return f"{int(num_bytes)} بايت"


def export_chapter_handoff_zip(
    chapter_dir: str,
    out_zip_path: str,
    include_images: bool = True,
    sender_role: str = "",
    note: str = "",
) -> dict:
    if not chapter_dir or not os.path.isdir(chapter_dir):
        raise ValueError("مجلد الفصل غير موجود.")
    out_zip_path = os.path.abspath(out_zip_path)
    os.makedirs(os.path.dirname(out_zip_path) or ".", exist_ok=True)

    chapter_name = os.path.basename(os.path.abspath(chapter_dir)) or "chapter"
    files_to_add = []
    image_count = 0

    for fname in HANDOFF_PROJECT_FILES:
        fpath = os.path.join(chapter_dir, fname)
        if os.path.isfile(fpath):
            files_to_add.append((fpath, fname))

    masks_dir = os.path.join(chapter_dir, HANDOFF_MASKS_DIR)
    if os.path.isdir(masks_dir):
        for root, _dirs, fnames in os.walk(masks_dir):
            for fn in sorted(fnames):
                fp = os.path.join(root, fn)
                rel = os.path.relpath(fp, chapter_dir).replace("\\", "/")
                files_to_add.append((fp, rel))

    if include_images:
        for fn in sorted(os.listdir(chapter_dir)):
            fp = os.path.join(chapter_dir, fn)
            if os.path.isfile(fp) and fn.lower().endswith(HANDOFF_IMAGE_EXTS):
                files_to_add.append((fp, fn))
                image_count += 1

    meta = {
        "format_version": 1,
        "chapter_name": chapter_name,
        "include_images": bool(include_images),
        "sender_role": str(sender_role or "").strip(),
        "note": str(note or "").strip(),
        "exported_at": time.strftime("%Y-%m-%d %H:%M"),
        "image_count": image_count,
        "files_count": len(files_to_add),
    }

    with zipfile.ZipFile(out_zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.writestr(HANDOFF_META_FILENAME, json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"))
        for src_path, arc_name in files_to_add:
            zf.write(src_path, arcname=arc_name)

    return {
        "files_count": len(files_to_add),
        "image_count": image_count,
        "include_images": bool(include_images),
        "zip_size_bytes": os.path.getsize(out_zip_path),
        "meta": meta,
    }


def inspect_chapter_handoff_zip(zip_path: str) -> dict:
    if not zip_path or not os.path.isfile(zip_path):
        raise ValueError("ملف الحزمة غير موجود.")
    meta = {}
    has_project = False
    has_masks = False
    image_count = 0
    members = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or name.startswith("..") or "/../" in name or ":" in name.split("/")[0]:
                raise ValueError(f"مسار غير آمن داخل الحزمة: {name}")
            members.append(name)
            if name == HANDOFF_META_FILENAME:
                try:
                    meta = json.loads(zf.read(info).decode("utf-8"))
                except Exception:
                    meta = {}
            elif name == "project.mutarris":
                has_project = True
            elif name.startswith(HANDOFF_MASKS_DIR + "/"):
                has_masks = True
            elif "/" not in name and name.lower().endswith(HANDOFF_IMAGE_EXTS):
                image_count += 1
    if not (has_project or has_masks or image_count > 0):
        raise ValueError("هذا الملف لا يبدو كحزمة فصل صالحة للمُطَرِّس.")
    return {
        "meta": meta,
        "has_project": has_project,
        "has_masks": has_masks,
        "has_images": image_count > 0,
        "image_count": image_count,
        "members_count": len(members),
    }


def import_chapter_handoff_zip(zip_path: str, target_dir: str) -> dict:
    info = inspect_chapter_handoff_zip(zip_path)
    target_dir = os.path.abspath(target_dir)
    os.makedirs(target_dir, exist_ok=True)
    extracted = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            norm = member.filename.replace("\\", "/")
            if norm == HANDOFF_META_FILENAME:
                continue
            if not _is_safe_zip_member(norm, target_dir):
                raise ValueError(f"رُفض مسار غير آمن داخل الحزمة: {member.filename}")
            dest_path = os.path.join(target_dir, *norm.split("/"))
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            with zf.open(member, "r") as src, open(dest_path, "wb") as dst:
                dst.write(src.read())
            extracted += 1
    return {
        "target_dir": target_dir,
        "meta": info["meta"],
        "extracted_count": extracted,
        "has_images": info["has_images"],
        "image_count": info["image_count"],
    }


class ChapterHandoffDialog(QDialog):
    """نافذة مشاركة وتسليم الفصل بين أعضاء الفريق بملف واحد."""

    ROLES = ("المبيّض", "المترجم", "المنسّق", "المدقّق", "أخرى")

    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self._main = main_window
        self.setWindowTitle("مشاركة وتسليم الفصل")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(520)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # شريط مسار الفريق
        flow_box = QWidget()
        flow_box.setStyleSheet(
            "background: #0f172a; border: 1px solid #334155; border-radius: 8px;"
        )
        flow_l = QHBoxLayout(flow_box)
        flow_l.setContentsMargins(10, 8, 10, 8)
        flow_l.setSpacing(6)
        steps = ("1. المبيّض", "←", "2. المترجم", "←", "3. المنسّق", "←", "4. المدقّق")
        for s in steps:
            lbl = QLabel(s)
            lbl.setAlignment(Qt.AlignCenter)
            if s == "←":
                lbl.setStyleSheet("color: #64748b; font-weight: 700; border: none;")
            else:
                lbl.setStyleSheet("color: #7dd3fc; font-weight: 700; font-size: 12px; border: none;")
            flow_l.addWidget(lbl)
        root.addWidget(flow_box)

        # قسم الإرسال
        exp_grp = QGroupBox("إرسال الفصل الحالي لزميلك")
        exp_l = QVBoxLayout(exp_grp)
        exp_l.setSpacing(8)

        cur_ch = getattr(self._main, "active_chapter_dir", "") or ""
        if cur_ch and os.path.isdir(cur_ch):
            ch_txt = f"الفصل المفتوح: {os.path.basename(cur_ch)}"
            ch_col = "#86efac"
        else:
            ch_txt = "لا يوجد مجلد فصل مفتوح حاليًّا (افتح فصلًا لتصديره)."
            ch_col = "#fca5a5"
        self.lbl_cur_ch = QLabel(ch_txt)
        self.lbl_cur_ch.setStyleSheet(f"color: {ch_col}; font-size: 12px; font-weight: 600;")
        exp_l.addWidget(self.lbl_cur_ch)

        form = QFormLayout()
        form.setSpacing(6)
        self.cmb_role = QComboBox()
        self.cmb_role.addItems(list(self.ROLES))
        form.addRow("دورك الحالي:", self.cmb_role)

        self.edt_note = QLineEdit()
        self.edt_note.setPlaceholderText("ملاحظة قصيرة لزميلك (مثال: انتهى التبييض، جاهز للتنسيق)")
        form.addRow("ملاحظة:", self.edt_note)
        exp_l.addLayout(form)

        self.rb_full = QRadioButton("حزمة كاملة بالصور — للطرف الذي لا يملك صور الفصل")
        self.rb_light = QRadioButton("حزمة خفيفة بدون الصور — حجم صغير جدًّا لمن يملك الصور الخام")
        self.rb_full.setChecked(True)
        exp_l.addWidget(self.rb_full)
        exp_l.addWidget(self.rb_light)

        self.btn_export_zip = QPushButton("تصدير حزمة الفصل (.zip)...")
        self.btn_export_zip.setIcon(svg_icon("export", "#ffffff", 14))
        self.btn_export_zip.setIconSize(QSize(14, 14))
        self.btn_export_zip.setFixedHeight(32)
        set_widget_variant(self.btn_export_zip, "primary")
        self.btn_export_zip.setEnabled(bool(cur_ch and os.path.isdir(cur_ch)))
        self.btn_export_zip.clicked.connect(self._do_export)
        exp_l.addWidget(self.btn_export_zip)

        # أزرار سريعة مساندة
        extra_row = QHBoxLayout()
        extra_row.setSpacing(6)
        btn_team = QPushButton("حزمة إعدادات الفريق (الخطوط والقوالب)")
        btn_team.setIcon(svg_icon("package", "#fde68a", 13))
        btn_team.setFixedHeight(28)
        set_widget_variant(btn_team, "secondary")
        btn_team.clicked.connect(self._open_team_pack)
        extra_row.addWidget(btn_team, 1)
        if hasattr(self._main, "open_quick_proofread_dialog"):
            btn_pr = QPushButton("فتح التدقيق السريع / تصدير Word")
            btn_pr.setIcon(svg_icon("file-text", "#86efac", 13))
            btn_pr.setFixedHeight(28)
            set_widget_variant(btn_pr, "secondary")
            btn_pr.clicked.connect(self._open_proofread)
            extra_row.addWidget(btn_pr, 1)
        exp_l.addLayout(extra_row)
        root.addWidget(exp_grp)

        # قسم الاستلام
        imp_grp = QGroupBox("استلام فصل من زميلك")
        imp_l = QVBoxLayout(imp_grp)
        imp_l.setSpacing(8)
        imp_hint = QLabel("اختر ملف حزمة الفصل (.zip) لاستعادة المشروع وأقنعة التبييض وكاش الترجمة والقاموس مباشرة.")
        imp_hint.setWordWrap(True)
        imp_hint.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        imp_l.addWidget(imp_hint)

        self.btn_import_zip = QPushButton("استيراد حزمة فصل (.zip)...")
        self.btn_import_zip.setIcon(svg_icon("download", "#7dd3fc", 14))
        self.btn_import_zip.setIconSize(QSize(14, 14))
        self.btn_import_zip.setFixedHeight(32)
        set_widget_variant(self.btn_import_zip, "secondary")
        self.btn_import_zip.clicked.connect(self._do_import)
        imp_l.addWidget(self.btn_import_zip)
        root.addWidget(imp_grp)

        # زر الإغلاق
        bot = QHBoxLayout()
        bot.addStretch()
        btn_close = QPushButton("إغلاق")
        btn_close.setFixedHeight(30)
        set_widget_variant(btn_close, "secondary")
        btn_close.clicked.connect(self.accept)
        bot.addWidget(btn_close)
        root.addLayout(bot)

    def _open_team_pack(self):
        if hasattr(self._main, "open_team_pack_dialog"):
            self._main.open_team_pack_dialog()

    def _open_proofread(self):
        self.accept()
        QTimer.singleShot(60, self._main.open_quick_proofread_dialog)

    def _do_export(self):
        ch_dir = getattr(self._main, "active_chapter_dir", "") or ""
        if not ch_dir or not os.path.isdir(ch_dir):
            QMessageBox.information(self, "مشاركة الفصل", "افتح مجلد فصل أولًا لتصدير حزمته.")
            return
        if hasattr(self._main, "save_current_project"):
            try:
                self._main.save_current_project(show_msg=False)
            except Exception:
                pass
        ch_name = os.path.basename(os.path.abspath(ch_dir)) or "chapter"
        suffix = "full" if self.rb_full.isChecked() else "light"
        default_name = f"{ch_name}_{suffix}.zip"
        start_dir = os.path.dirname(os.path.abspath(ch_dir))
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "حفظ حزمة تسليم الفصل",
            os.path.join(start_dir, default_name),
            "حزمة فصل (*.zip)",
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".zip"):
            out_path += ".zip"
        try:
            res = export_chapter_handoff_zip(
                chapter_dir=ch_dir,
                out_zip_path=out_path,
                include_images=self.rb_full.isChecked(),
                sender_role=self.cmb_role.currentText(),
                note=self.edt_note.text().strip(),
            )
            size_txt = _format_bytes_human(res["zip_size_bytes"])
            QMessageBox.information(
                self,
                "مشاركة الفصل",
                f"حزمة الفصل جاهزة للإرسال.\nالملفات: {res['files_count']} | الصور: {res['image_count']} | الحجم: {size_txt}",
            )
        except Exception as e:
            QMessageBox.warning(self, "مشاركة الفصل", f"تعذّر تصدير حزمة الفصل:\n{e}")

    def _do_import(self):
        zip_path, _ = QFileDialog.getOpenFileName(
            self,
            "اختيار حزمة الفصل",
            "",
            "حزمة فصل (*.zip)",
        )
        if not zip_path:
            return
        try:
            info = inspect_chapter_handoff_zip(zip_path)
        except Exception as e:
            QMessageBox.warning(self, "استلام الفصل", f"الحزمة غير صالحة:\n{e}")
            return

        meta = info.get("meta") or {}
        summary_lines = []
        if meta.get("chapter_name"):
            summary_lines.append(f"الفصل: {meta['chapter_name']}")
        if meta.get("sender_role"):
            summary_lines.append(f"المُرسِل: {meta['sender_role']}")
        if meta.get("note"):
            summary_lines.append(f"الملاحظة: {meta['note']}")
        summary_lines.append(
            f"نوع الحزمة: {'كاملة بالصور (' + str(info['image_count']) + ' صورة)' if info['has_images'] else 'خفيفة بدون الصور'}"
        )

        if info["has_images"]:
            parent_dir = QFileDialog.getExistingDirectory(
                self,
                "اختر المجلد الذي ستُستخرج فيه صور ومشروع الفصل",
            )
            if not parent_dir:
                return
            ch_folder_name = str(meta.get("chapter_name") or os.path.splitext(os.path.basename(zip_path))[0]).strip()
            ch_folder_name = re.sub(r'[<>:"/\\|?*]+', "_", ch_folder_name) or "chapter"
            target_dir = os.path.join(parent_dir, ch_folder_name)
            try:
                res = import_chapter_handoff_zip(zip_path, target_dir)
            except Exception as e:
                QMessageBox.warning(self, "استلام الفصل", f"تعذّر استخراج الحزمة:\n{e}")
                return
            if hasattr(self._main, "open_chapter_from_manga_folder"):
                self._main.active_chapter_dir = ""
                if hasattr(self._main, "_reset_chapter_runtime_state"):
                    self._main._reset_chapter_runtime_state()
                self._main.open_chapter_from_manga_folder(res["target_dir"])
            QMessageBox.information(
                self,
                "استلام الفصل",
                "استُورد الفصل وفُتح بنجاح.\n" + "\n".join(summary_lines),
            )
            self.accept()
        else:
            cur_ch = getattr(self._main, "active_chapter_dir", "") or ""
            target_dir = ""
            if cur_ch and os.path.isdir(cur_ch):
                ans = QMessageBox.question(
                    self,
                    "استلام حزمة خفيفة",
                    "\n".join(summary_lines)
                    + f"\n\nهل تريد تطبيق هذه الحزمة على الفصل المفتوح حاليًّا؟\n{os.path.basename(cur_ch)}",
                    QMessageBox.Yes | QMessageBox.No,
                )
                if ans == QMessageBox.Yes:
                    target_dir = cur_ch
            if not target_dir:
                target_dir = QFileDialog.getExistingDirectory(
                    self,
                    "اختر مجلد الفصل الذي يحتوي على الصور الخام",
                )
            if not target_dir:
                return
            try:
                res = import_chapter_handoff_zip(zip_path, target_dir)
            except Exception as e:
                QMessageBox.warning(self, "استلام الفصل", f"تعذّر تطبيق الحزمة:\n{e}")
                return
            # إعادة تحميل الفصل دون حفظ الحالة القديمة حتى لا تطغى على المشروع المستورد
            if hasattr(self._main, "open_chapter_from_manga_folder"):
                self._main.active_chapter_dir = ""
                if hasattr(self._main, "_reset_chapter_runtime_state"):
                    self._main._reset_chapter_runtime_state()
                self._main.open_chapter_from_manga_folder(res["target_dir"])
            QMessageBox.information(
                self,
                "استلام الفصل",
                "طُبّقت الحزمة وأُعيد تحميل الفصل بنجاح.\n" + "\n".join(summary_lines),
            )
            self.accept()
