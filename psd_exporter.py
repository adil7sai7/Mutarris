# -*- coding: utf-8 -*-
"""
المُطَرِّس — مصدّر ملفات فوتوشوب (PSD)
تصدير صفحات المانغا إلى ملفات فوتوشوب (PSD) احترافية بطبقات متعددة:
- طبقة الخلفية الأصلية (Manga Original Background).
- طبقة التبييض والترميم الذكي المستقلة (Bleach & Inpaint Layer).
- طبقات نصوص حية ومستقلة لكل فقاعة (Text Bubble Layers) بإحداثياتها الدقيقة وأسمائها العربية.
- ضغط RLE فائق السرعة وخفة في حجم الملفات دون أي فقدان للجودة.
"""

import codecs
import math
import os
import struct
import sys
import numpy as np
from PIL import Image

import packbits
import pytoshop
import pytoshop.codecs
pytoshop.codecs.packbits = packbits
from pytoshop import layers, tagged_block, enums, core, image_data, image_resources, util as _psd_util

from PyQt5.QtGui import (
    QImage, QPixmap, QPainter, QTextDocument, QTextCursor, QFont,
    QColor, QPen, QBrush, QTextBlockFormat, QTextCharFormat, QTextOption
)
from PyQt5.QtCore import Qt, QRectF


def _get_cleaner_module():
    """الحصول على وحدة cleaner المحمّلة مسبقًا دون إعادة استيراد 26 ألف سطر."""
    mod = sys.modules.get("cleaner")
    if mod is not None and hasattr(mod, "_apply_text_dict_to_document"):
        return mod
    main_mod = sys.modules.get("__main__")
    if main_mod is not None and hasattr(main_mod, "_apply_text_dict_to_document"):
        return main_mod
    try:
        import cleaner as _cl
        return _cl
    except Exception:
        return None


def _sanitize_psd_layer_name(name):
    """إزالة المحارف خارج نطاق BMP (مثل الإيموجي) لمنع تلف كتلة UTF-16BE داخل pytoshop."""
    s = "".join(ch for ch in str(name or "Layer") if ord(ch) <= 0xFFFF).strip()
    return s or "Layer"


def _ascii_fallback_layer_name(name):
    ascii_only = "".join(ch if (32 <= ord(ch) < 127) else "_" for ch in str(name or "Layer"))
    ascii_only = ascii_only.strip() or "Layer"
    return ascii_only[:31]


def _qimage_to_straight_rgba_np(qimg):
    """تحويل QImage إلى مصفوفة NumPy RGBA غير مضروبة مسبقًا (Straight Alpha) مع احترام bytesPerLine."""
    h = qimg.height()
    w = qimg.width()
    straight = qimg if qimg.format() == QImage.Format_ARGB32 else qimg.convertToFormat(QImage.Format_ARGB32)
    bpl = straight.bytesPerLine()
    ptr = straight.constBits()
    ptr.setsize(h * bpl)
    raw = np.frombuffer(ptr, dtype=np.uint8).reshape((h, bpl))
    bgra = raw[:, :w * 4].reshape((h, w, 4))
    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[:, :, 0] = bgra[:, :, 2]  # R
    rgba[:, :, 1] = bgra[:, :, 1]  # G
    rgba[:, :, 2] = bgra[:, :, 0]  # B
    rgba[:, :, 3] = bgra[:, :, 3]  # A
    return rgba


def _normalize_stroke_pos(pos):
    p = str(pos or "outside").strip().lower()
    if p in ("outside", "خارجي", "خارج", "out"):
        return "outside"
    if p in ("inside", "داخلي", "داخل", "in"):
        return "inside"
    return "center"


def _draw_text_doc(painter, doc, stroke_w, stroke_col, stroke_pos):
    """رسم مستند النص مع التحديد (Stroke) بدقة تامة"""
    if stroke_w > 0 and stroke_pos != "center":
        old_pen = painter.pen()
        painter.setPen(QPen(stroke_col, stroke_w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        b = doc.firstBlock()
        while b.isValid():
            bl = b.layout()
            if bl:
                b_pos = bl.position()
                for i in range(bl.lineCount()):
                    line = bl.lineAt(i)
                    line_txt = b.text()[line.textStart():line.textStart() + line.textLength()]
                    if line_txt:
                        lp = b_pos + line.position()
                        f = b.charFormat().font()
                        painter.setFont(f)
                        painter.drawText(lp.x(), lp.y() + line.ascent(), line_txt)
            b = b.next()
        painter.setPen(old_pen)

    doc.drawContents(painter)


def render_single_text_to_rgba(t, w_canvas, h_canvas, return_meta=False, omit_primary_stroke=False):
    """
    رسم فقاعة نصية واحدة على سطح شفاف بحجم الصفحة الكامل،
    واستخراج البكسلات والمربع المحيط بدقة.
    يعيد: (cropped_rgba_array, top, bottom, left, right) أو مع قاموس meta إذا كان return_meta=True،
    أو None إذا كان فارغًا.
    """
    raw_txt = str(t.get("text", "")).strip()
    if not raw_txt:
        return None

    qimg = QImage(w_canvas, h_canvas, QImage.Format_ARGB32_Premultiplied)
    qimg.fill(Qt.transparent)

    painter = QPainter(qimg)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.TextAntialiasing, True)

    font_fam = t.get("font_family", "Bahij Nassim")
    font_px = max(6, int(t.get("font_pixel_size", 16)))
    font = QFont(font_fam)
    font.setPixelSize(font_px)
    font.setBold(bool(t.get("bold", True)))
    font.setItalic(bool(t.get("italic", False)))
    font.setLetterSpacing(QFont.AbsoluteSpacing, float(t.get("letter_spacing", 0)))
    font.setStretch(int(t.get("stretch", 100)))

    doc = QTextDocument()
    doc.setDocumentMargin(2)
    t_w = max(20.0, float(t.get("width", 150.0)))
    doc.setTextWidth(t_w)

    orig_stroke_w = float(t.get("stroke_width", 0) or 0)
    stroke_w = 0.0 if omit_primary_stroke else orig_stroke_w
    stroke_col = t.get("stroke_color", QColor(255, 255, 255))
    if not isinstance(stroke_col, QColor) or not stroke_col.isValid():
        stroke_col = QColor(str(stroke_col)) if stroke_col else QColor(255, 255, 255)
        if not stroke_col.isValid():
            stroke_col = QColor(255, 255, 255)
    stroke_pos = _normalize_stroke_pos(t.get("stroke_position", "outside"))

    stroke_doc = None
    stroke2_doc = None
    stroke2_w = float(t.get("stroke2_width", 0) or 0)
    stroke2_col = t.get("stroke2_color", QColor(0, 0, 0))
    if not isinstance(stroke2_col, QColor) or not stroke2_col.isValid():
        stroke2_col = QColor(str(stroke2_col)) if stroke2_col else QColor(0, 0, 0)
        if not stroke2_col.isValid():
            stroke2_col = QColor(0, 0, 0)
    fill_grad = t.get("fill_gradient")
    draw_fn = None
    cleaner_mod = _get_cleaner_module()
    if cleaner_mod is not None:
        try:
            clean_txt = cleaner_mod._strip_invisible_dir_marks(cleaner_mod.clean_manga_arabic_text(raw_txt))
            resolved_spans = cleaner_mod._apply_text_dict_to_document(doc, t, clean_txt)
            align_norm = cleaner_mod._normalize_rtl_alignment(t.get("alignment", Qt.AlignCenter))
            if align_norm == Qt.AlignJustify and hasattr(cleaner_mod, "_apply_arabic_justify_layout"):
                cleaner_mod._apply_arabic_justify_layout(doc, float(t.get("width", t_w)))
            stroke_doc = cleaner_mod._prepare_stroke_outline_doc(
                doc, stroke_w, stroke_col, stroke_pos, resolved_spans=resolved_spans
            )
            if hasattr(cleaner_mod, "_prepare_secondary_stroke_doc"):
                stroke2_doc = cleaner_mod._prepare_secondary_stroke_doc(
                    doc, stroke_w if stroke_pos != "inside" else 0.0, stroke2_w, stroke2_col
                )
            draw_fn = cleaner_mod._draw_text_document_with_stroke
        except Exception:
            draw_fn = None
    if draw_fn is None:
        doc.setDefaultFont(font)
        align_val = Qt.Alignment(int(t.get("alignment", Qt.AlignCenter)))
        if (align_val & Qt.AlignRight) or (align_val & Qt.AlignLeft):
            align_val = align_val | Qt.AlignAbsolute
        opt = QTextOption()
        opt.setAlignment(align_val)
        opt.setWrapMode(QTextOption.WordWrap)
        if cleaner_mod is not None and hasattr(cleaner_mod, "_detect_text_direction"):
            fb_dir = cleaner_mod._detect_text_direction(raw_txt)
        else:
            import re as _re
            _has_ar = bool(_re.search(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]", raw_txt))
            _has_for = bool(_re.search(r"[A-Za-z\u00C0-\u024F\u0370-\u052F\u3040-\u30FF\u31F0-\u31FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF\uFF66-\uFF9F]", raw_txt))
            fb_dir = Qt.LeftToRight if (_has_for and not _has_ar) else Qt.RightToLeft
        opt.setTextDirection(fb_dir)
        doc.setDefaultTextOption(opt)

        doc.setPlainText(raw_txt)
        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.Document)

        bfmt = QTextBlockFormat()
        bfmt.setAlignment(align_val)
        bfmt.setLayoutDirection(fb_dir)
        bfmt.setLineHeight(t.get("line_spacing", 75), QTextBlockFormat.ProportionalHeight)
        cursor.setBlockFormat(bfmt)

        text_col = t.get("color", QColor(0, 0, 0))
        if not isinstance(text_col, QColor) or not text_col.isValid():
            text_col = QColor(0, 0, 0)
        cfmt = QTextCharFormat()
        cfmt.setFont(font)
        cfmt.setForeground(text_col)
        if stroke_w > 0 and stroke_pos == "center":
            cfmt.setTextOutline(QPen(stroke_col, stroke_w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        else:
            cfmt.setTextOutline(QPen(Qt.NoPen))
        cursor.setCharFormat(cfmt)

    # حساب مركز النص مع مراعاة التمدد الرأسي والدوران ومطابقة MangaTextItem.apply_formatting()
    painter.save()
    _ = doc.size()
    t_w = float(t.get("width", t_w))
    b = doc.firstBlock()
    min_top, max_bottom = 99999.0, 0.0
    has_lines = False
    line_ys = []
    line_heights = []
    while b.isValid():
        bl = b.layout()
        if bl is not None:
            b_pos = bl.position()
            for i in range(bl.lineCount()):
                line = bl.lineAt(i)
                ly = b_pos.y() + line.y()
                min_top = min(min_top, ly)
                max_bottom = max(max_bottom, b_pos.y() + line.rect().bottom())
                line_ys.append(ly)
                line_heights.append(line.height())
                has_lines = True
        b = b.next()
    if not has_lines:
        min_top, max_bottom = 0.0, doc.size().height()
    y_center = (min_top + max_bottom) / 2.0
    cx = t_w / 2.0
    cy = y_center

    tx = (float(t["center_x"]) - t_w / 2.0) if ("center_x" in t and "width" in t) else float(t.get("x", 0.0))
    ty = (float(t["center_y"]) - y_center) if ("center_y" in t) else float(t.get("y", 0.0))

    if cleaner_mod is not None and hasattr(cleaner_mod, "_build_text_clip_path"):
        clip_path = cleaner_mod._build_text_clip_path(t, QRectF(0.0, 0.0, float(w_canvas), float(h_canvas)))
        if clip_path is not None:
            painter.setClipPath(clip_path, Qt.IntersectClip)

    if cleaner_mod is not None and hasattr(cleaner_mod, "_build_text_item_transform"):
        t_mat = cleaner_mod._build_text_item_transform(t, t_w, min_top, max_bottom)
        painter.translate(tx, ty)
        painter.setTransform(t_mat, True)
    else:
        painter.translate(tx + cx, ty + cy)
        rot = float(t.get("rotation", 0))
        if rot != 0:
            painter.rotate(rot)
        v_stretch = max(50, min(250, int(t.get("v_stretch", 100)))) / 100.0
        if v_stretch != 1.0:
            painter.scale(1.0, v_stretch)
        painter.translate(-cx, -cy)

    if draw_fn is not None:
        draw_fn(
            painter, doc, stroke_w, stroke_col, stroke_pos,
            vvb=(min_top, max_bottom), stroke_doc=stroke_doc, warp=t.get("warp"),
            stroke2_w=stroke2_w, stroke2_col=stroke2_col, stroke2_doc=stroke2_doc,
            fill_gradient=fill_grad,
        )
    else:
        _draw_text_doc(painter, doc, stroke_w, stroke_col, stroke_pos)
    painter.restore()
    painter.end()

    # استخراج مصفوفة NumPy RGBA غير مضروبة مسبقًا (Straight Alpha) لمنع الهالات الداكنة في فوتوشوب
    rgba = _qimage_to_straight_rgba_np(qimg)

    # حساب المربع المحيط للبيكسلات المرئية
    alpha = rgba[:, :, 3]
    y_idxs, x_idxs = np.where(alpha > 0)
    if len(y_idxs) == 0:
        return None

    top = max(0, int(y_idxs.min()) - 1)
    bottom = min(h_canvas, int(y_idxs.max()) + 2)
    left = max(0, int(x_idxs.min()) - 1)
    right = min(w_canvas, int(x_idxs.max()) + 2)

    cropped = np.ascontiguousarray(rgba[top:bottom, left:right])
    if return_meta:
        measured_leading = 0.0
        if len(line_ys) >= 2:
            deltas = [line_ys[i + 1] - line_ys[i] for i in range(len(line_ys) - 1) if (line_ys[i + 1] - line_ys[i]) > 1.0]
            if deltas:
                measured_leading = float(sum(deltas) / len(deltas))
        if measured_leading <= 1.0 and line_heights:
            measured_leading = float(sum(line_heights) / len(line_heights))
        meta = {
            "tx": float(tx),
            "ty": float(ty),
            "box_w": float(t_w),
            "min_top": float(min_top),
            "max_bottom": float(max_bottom),
            "cx_abs": float(tx + cx),
            "cy_abs": float(ty + cy),
            "measured_leading": float(measured_leading),
            "clean_text": doc.toPlainText() or raw_txt,
        }
        return cropped, top, bottom, left, right, meta
    return cropped, top, bottom, left, right


class _NoLayerMask(layers.LayerMask):
    """كتلة قناع فارغة (طول 0 بايت) لمنع pytoshop من كتابة قناع أسود يخفي الطبقة في فوتوشوب."""

    def length(self, header):
        return 0

    def total_length(self, header):
        return 4

    def write(self, fd, header):
        _psd_util.write_value(fd, 'I', 0)


def _create_psd_layer_from_rgba(cropped_rgba, top, bottom, left, right, layer_name, extra_blocks=None):
    """إنشاء LayerRecord متوافق 100% مع فوتوشوب مع دعم كامل للاسم العربي وتطهير المحارف خارج BMP"""
    clean_name = _sanitize_psd_layer_name(layer_name)
    fallback_name = _ascii_fallback_layer_name(clean_name)
    blocks = [tagged_block.UnicodeLayerName(name=clean_name)]
    if extra_blocks:
        blocks.extend(extra_blocks)
    rec = layers.LayerRecord(
        top=top, bottom=bottom, left=left, right=right,
        name=fallback_name,
        channels={
            -1: layers.ChannelImageData(np.ascontiguousarray(cropped_rgba[:, :, 3]), compression=enums.Compression.rle),
            0: layers.ChannelImageData(np.ascontiguousarray(cropped_rgba[:, :, 0]), compression=enums.Compression.rle),
            1: layers.ChannelImageData(np.ascontiguousarray(cropped_rgba[:, :, 1]), compression=enums.Compression.rle),
            2: layers.ChannelImageData(np.ascontiguousarray(cropped_rgba[:, :, 2]), compression=enums.Compression.rle),
        },
        blocks=blocks
    )
    rec._mask = _NoLayerMask()
    return rec


# ---------------------------------------------------------------------------
# مُرمّز ثنائي أصلي لكتل فوتوشوب: TySh (طبقات النص الحيّة) + lfx2 (تأثير الحدّ)
# + ResolutionInfo (72 DPI) ببايثون الصافي دون مكتبات إضافية في الحزمة النهائية.
# ---------------------------------------------------------------------------

_PSD_COMPACT_4B_KEYS = frozenset({
    b"Txt ", b"Ornt", b"AntA", b"TxLr", b"Rctn", b"Left", b"Top ", b"Rght", b"Btom",
    b"Hrzn", b"AnCr", b"Annt", b"None", b"Scl ", b"FrFX", b"enab", b"Styl", b"FStl",
    b"OutF", b"CtrF", b"InsF", b"PntT", b"FrFl", b"SClr", b"Md  ", b"BlnM", b"Nrml",
    b"Opct", b"Sz  ", b"Clr ", b"RGBC", b"Rd  ", b"Grn ", b"Bl  ", b"Lefx",
})

_KNOWN_PS_FONTS = {
    "bahij nassim": {
        (False, False): ("BahijNassim", False, False),
        (True, False): ("BahijNassim-Bold", False, False),
        (False, True): ("BahijNassim", False, True),
        (True, True): ("BahijNassim-Bold", False, True),
    },
    "adobe arabic": {
        (False, False): ("AdobeArabic-Regular", False, False),
        (True, False): ("AdobeArabic-Bold", False, False),
        (False, True): ("AdobeArabic-Italic", False, False),
        (True, True): ("AdobeArabic-BoldItalic", False, False),
    },
    "cooper arabic": {
        (False, False): ("CooperArabic-Regular", False, False),
        (True, False): ("CooperArabic-Regular", True, False),
        (False, True): ("CooperArabic-Regular", False, True),
        (True, True): ("CooperArabic-Regular", True, True),
    },
    "hayah": {
        (False, False): ("Hayah", False, False),
        (True, False): ("Hayah", True, False),
        (False, True): ("Hayah", False, True),
        (True, True): ("Hayah", True, True),
    },
    "ahmed lt regular": {
        (False, False): ("AhmedLT-Regular", False, False),
        (True, False): ("AhmedLT-Regular", True, False),
        (False, True): ("AhmedLT-Regular", False, True),
        (True, True): ("AhmedLT-Regular", True, True),
    },
}


def _resolve_postscript_font(family_name, want_bold, want_italic):
    """تحويل اسم عائلة الخط والنمط إلى اسم PostScript دقيق مع إشارات FauxBold/FauxItalic."""
    fam_str = str(family_name or "Bahij Nassim").strip()
    key = " ".join(fam_str.lower().split())
    b = bool(want_bold)
    it = bool(want_italic)
    if key in _KNOWN_PS_FONTS:
        return _KNOWN_PS_FONTS[key][(b, it)]
    clean_base = "".join(ch for ch in fam_str if ch.isalnum() or ch in ("-", "_")) or "BahijNassim"
    if b and it:
        return f"{clean_base}-BoldItalic", False, False
    if b:
        return f"{clean_base}-Bold", False, False
    if it:
        return f"{clean_base}-Italic", False, False
    return clean_base, False, False


def _psd_pad4(data):
    rem = len(data) % 4
    return data if rem == 0 else data + (b"\x00" * (4 - rem))


def _psd_u16_str(text):
    enc = str(text or "").encode("utf-16-be")
    return struct.pack(">I", len(enc) // 2) + enc


def _psd_key(k):
    if len(k) == 4 and k in _PSD_COMPACT_4B_KEYS:
        return b"\x00\x00\x00\x00" + k
    return struct.pack(">I", len(k)) + k


def _psd_desc_body(class_id, items, name=""):
    out = [_psd_u16_str(name), _psd_key(class_id), struct.pack(">I", len(items))]
    for k, ostype, payload in items:
        out.append(_psd_key(k))
        out.append(ostype)
        out.append(payload)
    return b"".join(out)


def _psd_t_string(s):
    return b"TEXT", _psd_u16_str(s)


def _psd_t_enum(type_id, enum_val):
    return b"enum", _psd_key(type_id) + _psd_key(enum_val)


def _psd_t_unit_float(unit_4b, val):
    return b"UntF", unit_4b + struct.pack(">d", float(val))


def _psd_t_double(val):
    return b"doub", struct.pack(">d", float(val))


def _psd_t_int(val):
    return b"long", struct.pack(">i", int(val))


def _psd_t_bool(val):
    return b"bool", struct.pack(">?", bool(val))


def _psd_t_obj(class_id, items, name=""):
    return b"Objc", _psd_desc_body(class_id, items, name=name)


def _psd_t_raw(raw_bytes):
    return b"tdta", struct.pack(">I", len(raw_bytes)) + raw_bytes


def _ed_str(s):
    raw = str(s).encode("utf-16-be")
    raw = raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b"(" + codecs.BOM_UTF16_BE + raw + b")"


def _ed_float(v):
    fv = float(v)
    raw = (b"%.5f" % fv).rstrip(b"0")
    if raw.endswith(b"."):
        raw += b"0"
    if 0.0 < abs(fv) < 1.0:
        raw = raw.replace(b"0.", b".", 1)
    return raw


def _ed_serialize(obj, indent=0):
    """تسلسل قاموس EngineData إلى بايتات بصيغة Adobe CoolType/Photoshop الأصلية."""
    if isinstance(obj, dict):
        tab = b"\t" * indent
        inner_tab = b"\t" * (indent + 1)
        parts = []
        if indent == 0:
            parts.append(b"\n")
        parts.append(b"\n" + tab + b"<<\n")
        for k, v in obj.items():
            parts.append(inner_tab + b"/" + str(k).encode("ascii"))
            if isinstance(v, dict):
                parts.append(_ed_serialize(v, indent + 1))
            else:
                parts.append(b" " + _ed_serialize(v, indent + 1))
            parts.append(b"\n")
        parts.append(tab + b">>")
        return b"".join(parts)
    if isinstance(obj, list):
        if obj and isinstance(obj[0], dict):
            tab = b"\t" * indent
            inner = b"".join(_ed_serialize(it, indent) for it in obj)
            return b"[" + inner + b"\n" + tab + b"]"
        items_b = b"".join(b" " + _ed_serialize(it, indent) for it in obj)
        return b"[" + items_b + b" ]"
    if isinstance(obj, bool):
        return b"true" if obj else b"false"
    if isinstance(obj, int):
        return b"%d" % obj
    if isinstance(obj, float):
        return _ed_float(obj)
    if isinstance(obj, str):
        return _ed_str(obj)
    return _ed_str(str(obj))


def _build_resolution_info_72dpi_block():
    """كتلة ResolutionInfo (ID 1005) بدقة 72 DPI لتطابق النقاط (pt) مع البكسل (px) 1:1."""
    fixed_72 = 72 << 16
    data = struct.pack(">IHHIHH", fixed_72, 1, 1, fixed_72, 1, 1)
    return image_resources.GenericImageResourceBlock(resource_id=1005, name="", data=data)


def _detect_rtl_text(text):
    import re as _re
    has_ar = bool(_re.search(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]", text))
    has_for = bool(_re.search(r"[A-Za-z\u00C0-\u024F\u0370-\u052F\u3040-\u30FF\u31F0-\u31FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF\uFF66-\uFF9F]", text))
    return not (has_for and not has_ar)


def _resolve_psd_justification(t, is_rtl):
    al_raw = t.get("alignment", Qt.AlignCenter)
    justify_all = bool(t.get("justify_all", False))
    if isinstance(al_raw, str):
        s = al_raw.lower()
        if "justify" in s:
            return 6 if justify_all else (4 if is_rtl else 3)
        if "right" in s:
            return 1
        if "left" in s:
            return 0
        return 2
    try:
        ai = int(al_raw)
        if ai & int(Qt.AlignJustify):
            return 6 if justify_all else (4 if is_rtl else 3)
        if ai & int(Qt.AlignRight):
            return 1
        if ai & int(Qt.AlignLeft):
            return 0
    except Exception:
        pass
    return 2


def _coerce_qcolor(val, default_rgb=(0, 0, 0)):
    if isinstance(val, QColor) and val.isValid():
        return val
    if val:
        c = QColor(str(val))
        if c.isValid():
            return c
    return QColor(*default_rgb)


def _build_native_tysh_block(t, top_t, bot_t, lft_t, rgt_t, layout_meta=None):
    """بناء كتلة TySh الأصلية (طبقة نص حيّة قابلة للتعديل مباشرةً في فوتوشوب وفوتوبيا)."""
    raw_txt = str((layout_meta or {}).get("clean_text") or t.get("text", "")).strip()
    if not raw_txt:
        return None
    ps_text = raw_txt.replace("\r\n", "\r").replace("\n", "\r")
    if not ps_text.endswith("\r"):
        ps_text += "\r"
    text_len = len(ps_text)

    is_rtl = _detect_rtl_text(ps_text)
    font_ps, faux_bold, faux_italic = _resolve_postscript_font(
        t.get("font_family", "Bahij Nassim"),
        bool(t.get("bold", True)),
        bool(t.get("italic", False)),
    )
    font_px = max(6.0, float(t.get("font_pixel_size", 18)))
    h_scale = max(0.25, min(3.0, float(t.get("stretch", 100) or 100) / 100.0))
    v_scale = max(0.25, min(3.0, float(t.get("v_stretch", 100) or 100) / 100.0))
    line_sp_pct = float(t.get("line_spacing", 75) or 75)
    measured_lead = float((layout_meta or {}).get("measured_leading", 0.0) or 0.0)
    if measured_lead > 2.0:
        leading_pt = measured_lead * v_scale
    else:
        leading_pt = max(font_px * 0.75, font_px * (line_sp_pct / 100.0) * 1.35) * v_scale

    letter_sp_px = float(t.get("letter_spacing", 0) or 0)
    tracking = int(round((letter_sp_px / max(1.0, font_px)) * 1000.0))
    rot_deg = float(t.get("rotation", 0) or 0)

    col = _coerce_qcolor(t.get("color"), (0, 0, 0))
    r_f, g_f, b_f = col.red() / 255.0, col.green() / 255.0, col.blue() / 255.0
    just_code = _resolve_psd_justification(t, is_rtl)

    meta = layout_meta or {}
    box_w = max(24.0, float(meta.get("box_w", t.get("width", max(40.0, float(rgt_t - lft_t))))))
    min_top = float(meta.get("min_top", 0.0))
    max_bottom = float(meta.get("max_bottom", float(max(24, bot_t - top_t))))
    vis_h = max(font_px * 1.2, (max_bottom - min_top) * v_scale)
    box_h = max(vis_h + font_px * 1.5, float(bot_t - top_t) + font_px)

    cx_abs = float(meta.get("cx_abs", float(lft_t + rgt_t) / 2.0))
    cy_abs = float(meta.get("cy_abs", float(top_t + bot_t) / 2.0))
    rad = math.radians(rot_deg)
    xx, xy = math.cos(rad), math.sin(rad)
    yx, yy = -math.sin(rad), math.cos(rad)
    tx_tr = cx_abs - (xx * (box_w / 2.0) + yx * (vis_h / 2.0))
    ty_tr = cy_abs - (xy * (box_w / 2.0) + yy * (vis_h / 2.0))

    style_sheet_data = {
        "Font": 0,
        "FontSize": float(font_px),
        "FauxBold": bool(faux_bold),
        "FauxItalic": bool(faux_italic),
        "AutoLeading": False,
        "Leading": float(leading_pt),
        "HorizontalScale": float(h_scale),
        "VerticalScale": float(v_scale),
        "Tracking": int(tracking),
        "AutoKerning": True,
        "Kerning": 0,
        "BaselineShift": 0.0,
        "FontCaps": 0,
        "FontBaseline": 0,
        "Underline": False,
        "Strikethrough": False,
        "Ligatures": True,
        "DLigatures": False,
        "BaselineDirection": 2,
        "Tsume": 0.0,
        "StyleRunAlignment": 2,
        "Language": 21 if is_rtl else 0,
        "NoBreak": False,
        "FillColor": {"Type": 1, "Values": [1.0, float(r_f), float(g_f), float(b_f)]},
        "StrokeColor": {"Type": 1, "Values": [1.0, 0.0, 0.0, 0.0]},
        "FillFlag": True,
        "StrokeFlag": False,
        "FillFirst": True,
        "YUnderline": 1,
        "OutlineWidth": 1.0,
        "CharacterDirection": 0,
        "HindiNumbers": False,
        "Kashida": 0,
        "DiacriticPos": 2,
    }

    para_props = {
        "Justification": int(just_code),
        "FirstLineIndent": 0.0,
        "StartIndent": 0.0,
        "EndIndent": 0.0,
        "SpaceBefore": 0.0,
        "SpaceAfter": 0.0,
        "AutoHyphenate": False,
        "HyphenatedWordSize": 6,
        "PreHyphen": 2,
        "PostHyphen": 2,
        "ConsecutiveHyphens": 8,
        "Zone": 36.0,
        "WordSpacing": [0.8, 1.0, 1.33],
        "LetterSpacing": [0.0, 0.0, 0.0],
        "GlyphSpacing": [1.0, 1.0, 1.0],
        "AutoLeading": 1.2,
        "LeadingType": 0,
        "Hanging": False,
        "Burasagari": False,
        "KinsokuOrder": 0,
        "EveryLineComposer": True if is_rtl else False,
        "ComposerEngine": 1 if is_rtl else 0,
        "_Direction": 1 if is_rtl else 0,
    }

    para_parts = ps_text.split("\r")[:-1]
    para_run_lengths = [len(p) + 1 for p in para_parts]
    para_run_array = [
        {
            "ParagraphSheet": {"DefaultStyleSheet": 0, "Properties": para_props},
            "Adjustments": {"Axis": [1.0, 0.0, 1.0], "XY": [0.0, 0.0]},
        }
        for _ in para_parts
    ]

    font_set = [
        {"Name": font_ps, "Script": 0, "FontType": 1, "Synthetic": 0},
        {"Name": "MyriadPro-Regular", "Script": 0, "FontType": 0, "Synthetic": 0},
    ]

    resource_dict = {
        "KinsokuSet": [
            {"Name": "PhotoshopKinsokuHard", "NoStart": "", "NoEnd": "", "Keep": "", "Hanging": ""},
            {"Name": "PhotoshopKinsokuSoft", "NoStart": "", "NoEnd": "", "Keep": "", "Hanging": ""},
        ],
        "MojiKumiSet": [
            {"InternalName": "Photoshop6MojiKumiSet1"},
            {"InternalName": "Photoshop6MojiKumiSet2"},
            {"InternalName": "Photoshop6MojiKumiSet3"},
            {"InternalName": "Photoshop6MojiKumiSet4"},
        ],
        "TheNormalStyleSheet": 0,
        "TheNormalParagraphSheet": 0,
        "ParagraphSheetSet": [
            {"Name": "Normal RGB", "DefaultStyleSheet": 0, "Properties": para_props},
        ],
        "StyleSheetSet": [
            {"Name": "Normal RGB", "StyleSheetData": style_sheet_data},
        ],
        "FontSet": font_set,
        "SuperscriptSize": 0.583,
        "SuperscriptPosition": 0.333,
        "SubscriptSize": 0.583,
        "SubscriptPosition": 0.333,
        "SmallCapSize": 0.7,
    }

    engine_dict = {
        "Editor": {"Text": ps_text},
        "ParagraphRun": {
            "DefaultRunData": {
                "ParagraphSheet": {"DefaultStyleSheet": 0, "Properties": {}},
                "Adjustments": {"Axis": [1.0, 0.0, 1.0], "XY": [0.0, 0.0]},
            },
            "RunArray": para_run_array,
            "RunLengthArray": para_run_lengths,
            "IsJoinable": 1,
        },
        "StyleRun": {
            "DefaultRunData": {"StyleSheet": {"StyleSheetData": {}}},
            "RunArray": [{"StyleSheet": {"StyleSheetData": style_sheet_data}}],
            "RunLengthArray": [int(text_len)],
            "IsJoinable": 2,
        },
        "GridInfo": {
            "GridIsOn": False,
            "ShowGrid": False,
            "GridSize": 18.0,
            "GridLeading": 22.0,
            "GridColor": {"Type": 1, "Values": [0.0, 0.0, 0.0, 1.0]},
            "GridLeadingFillColor": {"Type": 1, "Values": [0.0, 0.0, 0.0, 1.0]},
            "AlignLineHeightToGridFlags": False,
        },
        "AntiAlias": 4,
        "UseFractionalGlyphWidths": True,
        "Rendered": {
            "Version": 1,
            "Shapes": {
                "WritingDirection": 0,
                "Children": [
                    {
                        "ShapeType": 1,
                        "Procession": 0,
                        "Lines": {"WritingDirection": 0, "Children": []},
                        "Cookie": {
                            "Photoshop": {
                                "ShapeType": 1,
                                "Base": {
                                    "ShapeType": 1,
                                    "TransformPoint0": [1.0, 0.0],
                                    "TransformPoint1": [0.0, 1.0],
                                    "TransformPoint2": [0.0, 0.0],
                                },
                                "BoxBounds": [0.0, 0.0, float(box_h), float(box_w)],
                            }
                        },
                    }
                ],
            },
        },
    }

    ed_bytes = _ed_serialize({
        "EngineDict": engine_dict,
        "ResourceDict": resource_dict,
        "DocumentResources": resource_dict,
    }, indent=0)

    bounds_items = [
        (b"Left", *_psd_t_unit_float(b"#Pnt", 0.0)),
        (b"Top ", *_psd_t_unit_float(b"#Pnt", 0.0)),
        (b"Rght", *_psd_t_unit_float(b"#Pnt", box_w)),
        (b"Btom", *_psd_t_unit_float(b"#Pnt", box_h)),
    ]

    text_desc_items = [
        (b"Txt ", *_psd_t_string(ps_text)),
        (b"textGridding", *_psd_t_enum(b"textGridding", b"None")),
        (b"Ornt", *_psd_t_enum(b"Ornt", b"Hrzn")),
        (b"AntA", *_psd_t_enum(b"Annt", b"AnCr")),
        (b"bounds", *_psd_t_obj(b"Rctn", bounds_items)),
        (b"boundingBox", *_psd_t_obj(b"Rctn", bounds_items)),
        (b"TextIndex", *_psd_t_int(0)),
        (b"EngineData", *_psd_t_raw(ed_bytes)),
    ]
    text_desc_block = struct.pack(">I", 16) + _psd_desc_body(b"TxLr", text_desc_items)

    warp_items = [
        (b"warpStyle", *_psd_t_enum(b"warpStyle", b"warpNone")),
        (b"warpValue", *_psd_t_double(0.0)),
        (b"warpPerspective", *_psd_t_double(0.0)),
        (b"warpPerspectiveOther", *_psd_t_double(0.0)),
        (b"warpRotate", *_psd_t_enum(b"Ornt", b"Hrzn")),
    ]
    warp_desc_block = struct.pack(">I", 16) + _psd_desc_body(b"warp", warp_items)

    tysh_payload = b"".join([
        struct.pack(">H6d", 1, xx, xy, yx, yy, float(tx_tr), float(ty_tr)),
        struct.pack(">H", 50),
        text_desc_block,
        struct.pack(">H", 1),
        warp_desc_block,
        struct.pack(">4i", 0, 0, int(round(box_w)), int(round(box_h))),
    ])
    return tagged_block.GenericTaggedBlock(code=b"TySh", data=_psd_pad4(tysh_payload))


def _build_native_stroke_lfx2_block(stroke_w, stroke_col, stroke_pos="outside", enabled=True):
    """بناء كتلة تأثير الحدّ الأصلية (lfx2 / FrameFX) لتظهر قابلة للتعديل في Layer Style."""
    if not stroke_w or float(stroke_w) <= 0.0:
        return None
    col = _coerce_qcolor(stroke_col, (255, 255, 255))
    pos_norm = _normalize_stroke_pos(stroke_pos)
    pos_enum = b"OutF" if pos_norm == "outside" else (b"InsF" if pos_norm == "inside" else b"CtrF")

    rgb_items = [
        (b"Rd  ", *_psd_t_double(float(col.red()))),
        (b"Grn ", *_psd_t_double(float(col.green()))),
        (b"Bl  ", *_psd_t_double(float(col.blue()))),
    ]
    frfx_items = [
        (b"enab", *_psd_t_bool(bool(enabled))),
        (b"present", *_psd_t_bool(True)),
        (b"showInDialog", *_psd_t_bool(True)),
        (b"Styl", *_psd_t_enum(b"FStl", pos_enum)),
        (b"PntT", *_psd_t_enum(b"FrFl", b"SClr")),
        (b"Md  ", *_psd_t_enum(b"BlnM", b"Nrml")),
        (b"Opct", *_psd_t_unit_float(b"#Prc", 100.0)),
        (b"Sz  ", *_psd_t_unit_float(b"#Pxl", float(stroke_w))),
        (b"Clr ", *_psd_t_obj(b"RGBC", rgb_items)),
        (b"overprint", *_psd_t_bool(False)),
    ]
    lefx_items = [
        (b"Scl ", *_psd_t_unit_float(b"#Prc", 100.0)),
        (b"masterFXSwitch", *_psd_t_bool(bool(enabled))),
        (b"FrFX", *_psd_t_obj(b"FrFX", frfx_items)),
    ]
    lfx2_payload = struct.pack(">2I", 0, 16) + _psd_desc_body(b"Lefx", lefx_items)
    return tagged_block.GenericTaggedBlock(code=b"lfx2", data=_psd_pad4(lfx2_payload))


def _render_watermark_layer_rgba(wm, w_canvas, h_canvas):
    wm_path = wm.get("path") if isinstance(wm, dict) else None
    if not wm_path or not os.path.exists(wm_path):
        return None
    wm_pix = QPixmap(wm_path)
    if wm_pix.isNull():
        return None
    qimg = QImage(w_canvas, h_canvas, QImage.Format_ARGB32_Premultiplied)
    qimg.fill(Qt.transparent)
    p = QPainter(qimg)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    try:
        from cleaner import draw_transformed_watermark_on_painter
        draw_transformed_watermark_on_painter(p, wm, wm_pix, canvas_rect=QRectF(0.0, 0.0, float(w_canvas), float(h_canvas)))
    except Exception:
        p.setOpacity(float(wm.get("opacity", 1.0)))
        target_rect = QRectF(float(wm.get("x", 0.0)), float(wm.get("y", 0.0)), float(wm.get("w", wm_pix.width())), float(wm.get("h", wm_pix.height())))
        p.drawPixmap(target_rect, wm_pix, QRectF(wm_pix.rect()))
    p.end()

    rgba = _qimage_to_straight_rgba_np(qimg)
    y_idxs, x_idxs = np.where(rgba[:, :, 3] > 0)
    if len(y_idxs) == 0:
        return None
    top = max(0, int(y_idxs.min()) - 1)
    bottom = min(h_canvas, int(y_idxs.max()) + 2)
    left = max(0, int(x_idxs.min()) - 1)
    right = min(w_canvas, int(x_idxs.max()) + 2)
    return np.ascontiguousarray(rgba[top:bottom, left:right]), top, bottom, left, right


def export_photoshop_jsx(texts_list, w_canvas, h_canvas, output_jsx_path, psd_filename=None):
    """
    توليد سكربت فوتوشوب (ExtendScript .jsx) ينشئ كل فقاعات الصفحة كطبقات نص حيّة قابلة للتعديل
    بالخط والحجم واللون والمحاذاة والموضع والحدّ، مع دعم كامل للغة العربية (RTL).
    """
    import json as _json

    items_payload = []
    for idx, t in enumerate(texts_list or []):
        raw_txt = str(t.get("text", "")).strip()
        if not raw_txt:
            continue
        col = t.get("color", QColor(0, 0, 0))
        if not isinstance(col, QColor) or not col.isValid():
            col = QColor(str(col)) if col else QColor(0, 0, 0)
            if not col.isValid():
                col = QColor(0, 0, 0)
        scol = t.get("stroke_color", QColor(255, 255, 255))
        if not isinstance(scol, QColor) or not scol.isValid():
            scol = QColor(str(scol)) if scol else QColor(255, 255, 255)
            if not scol.isValid():
                scol = QColor(255, 255, 255)

        al_raw = t.get("alignment", Qt.AlignCenter)
        al_str = "center"
        if isinstance(al_raw, str):
            s = al_raw.lower()
            if "justify" in s:
                al_str = "justify_all" if t.get("justify_all") else "justify"
            elif "right" in s:
                al_str = "right"
            elif "left" in s:
                al_str = "left"
        else:
            try:
                ai = int(al_raw)
                if ai & int(Qt.AlignJustify):
                    al_str = "justify_all" if t.get("justify_all") else "justify"
                elif ai & int(Qt.AlignRight):
                    al_str = "right"
                elif ai & int(Qt.AlignLeft):
                    al_str = "left"
            except Exception:
                pass

        t_w = float(t.get("width", 150.0))
        cx = float(t.get("center_x", float(t.get("x", 0.0)) + t_w / 2.0))
        cy = float(t.get("center_y", float(t.get("y", 0.0)) + 24.0))
        b_code = str(t.get("bubble_code") or f"B{idx + 1}")
        snippet = raw_txt.replace("\n", " ").strip()[:24]

        items_payload.append({
            "name": f"{b_code}: {snippet}",
            "text": raw_txt.replace("\r\n", "\r").replace("\n", "\r"),
            "font": str(t.get("font_family", "Bahij Nassim")),
            "size": max(6.0, float(t.get("font_pixel_size", 18))),
            "bold": bool(t.get("bold", True)),
            "italic": bool(t.get("italic", False)),
            "line_spacing": float(t.get("line_spacing", 75)),
            "h_scale": float(t.get("stretch", 100)),
            "v_scale": float(t.get("v_stretch", 100)),
            "rotation": float(t.get("rotation", 0)),
            "align": al_str,
            "width": t_w,
            "cx": cx,
            "cy": cy,
            "rgb": [col.red(), col.green(), col.blue()],
            "stroke_w": float(t.get("stroke_width", 0) or 0),
            "stroke_rgb": [scol.red(), scol.green(), scol.blue()],
        })

    data_json = _json.dumps(items_payload, ensure_ascii=True, indent=2)
    psd_ref = _json.dumps(os.path.basename(psd_filename) if psd_filename else "", ensure_ascii=True)
    jsx_code = f"""// Mutarris - Live Editable Text Layers Script (Photoshop & Photopea)
// Photoshop: open the PSD -> File > Scripts > Browse -> select this file
// Photopea:  open the PSD -> File > Script... -> Load/Paste this file -> Run

(function () {{
    if (typeof app === "undefined" || !app) {{
        alert("Open this script inside Adobe Photoshop or Photopea.");
        return;
    }}
    if (!app.documents || app.documents.length === 0) {{
        var psdName = {psd_ref};
        try {{
            if (psdName && typeof File !== "undefined" && typeof $ !== "undefined" && $.fileName) {{
                var f = new File(File($.fileName).parent.fsName + "/" + psdName);
                if (f.exists) {{
                    app.open(f);
                }}
            }}
        }} catch (e) {{}}
    }}
    if (!app.documents || app.documents.length === 0) {{
        alert("Open the PSD document first, then run this script.");
        return;
    }}

    var doc = app.activeDocument;
    var oldUnits = null;
    var oldTypeUnits = null;
    try {{
        if (app.preferences && typeof Units !== "undefined") {{
            oldUnits = app.preferences.rulerUnits;
            app.preferences.rulerUnits = Units.PIXELS;
        }}
        if (app.preferences && typeof TypeUnits !== "undefined") {{
            oldTypeUnits = app.preferences.typeUnits;
            app.preferences.typeUnits = TypeUnits.PIXELS;
        }}
    }} catch (e) {{}}

    function pxUnit(val) {{
        try {{
            if (typeof UnitValue !== "undefined") {{
                return new UnitValue(val, "px");
            }}
        }} catch (e) {{}}
        return val;
    }}

    function boundPx(b) {{
        try {{
            if (b && typeof b.as === "function") {{
                return b.as("px");
            }}
        }} catch (e) {{}}
        return parseFloat(b) || 0;
    }}

    var items = {data_json};
    var itemNames = {{}};
    for (var ni = 0; ni < items.length; ni++) {{
        itemNames[items[ni].name] = true;
    }}

    // Hide matching raster text layers so the editable live text layers appear cleanly on top
    try {{
        for (var li = 0; li < doc.artLayers.length; li++) {{
            var exLyr = doc.artLayers[li];
            if (exLyr && itemNames[exLyr.name]) {{
                exLyr.visible = false;
            }}
        }}
    }} catch (e) {{}}

    var grp = null;
    try {{
        grp = doc.layerSets.add();
        grp.name = "\\u0646\\u0635\\u0648\\u0635 \\u0642\\u0627\\u0628\\u0644\\u0629 \\u0644\\u0644\\u062a\\u0639\\u062f\\u064a\\u0644 (Mutarris)";
    }} catch (e) {{
        grp = null;
    }}

    function resolvePsFont(familyName, wantBold, wantItalic) {{
        var famLow = String(familyName || "").toLowerCase().replace(/\\s+/g, "");
        var best = null;
        var fallback = null;
        try {{
            if (app.fonts && app.fonts.length) {{
                for (var fi = 0; fi < app.fonts.length; fi++) {{
                    var fnt = app.fonts[fi];
                    var fFam = String(fnt.family || "").toLowerCase().replace(/\\s+/g, "");
                    var fName = String(fnt.name || "").toLowerCase().replace(/\\s+/g, "");
                    if (fFam === famLow || fName.indexOf(famLow) === 0 || (famLow && fFam.indexOf(famLow) >= 0)) {{
                        if (!fallback) fallback = fnt.postScriptName || fnt.name;
                        var st = String(fnt.style || "").toLowerCase();
                        var isB = st.indexOf("bold") >= 0 || st.indexOf("heavy") >= 0;
                        var isI = st.indexOf("italic") >= 0 || st.indexOf("oblique") >= 0;
                        if (isB === !!wantBold && isI === !!wantItalic) {{
                            best = fnt.postScriptName || fnt.name;
                            break;
                        }}
                    }}
                }}
            }}
        }} catch (e) {{}}
        return best || fallback || familyName;
    }}

    function addStrokeEffect(sizePx, rgb) {{
        if (!sizePx || sizePx <= 0) return;
        if (typeof ActionDescriptor === "undefined" || typeof executeAction === "undefined") return;
        try {{
            var d = new ActionDescriptor();
            var r = new ActionReference();
            r.putProperty(charIDToTypeID("Prpr"), charIDToTypeID("Lefx"));
            r.putEnumerated(charIDToTypeID("Lyr "), charIDToTypeID("Ordn"), charIDToTypeID("Trgt"));
            d.putReference(charIDToTypeID("null"), r);
            var fx = new ActionDescriptor();
            var fr = new ActionDescriptor();
            fr.putBoolean(charIDToTypeID("enab"), true);
            fr.putEnumerated(charIDToTypeID("Styl"), charIDToTypeID("FStl"), charIDToTypeID("OutF"));
            fr.putEnumerated(charIDToTypeID("PntT"), charIDToTypeID("FrFl"), charIDToTypeID("SClr"));
            fr.putUnitDouble(charIDToTypeID("Sz  "), charIDToTypeID("#Pxl"), sizePx);
            var c = new ActionDescriptor();
            c.putDouble(charIDToTypeID("Rd  "), rgb[0]);
            c.putDouble(charIDToTypeID("Grn "), rgb[1]);
            c.putDouble(charIDToTypeID("Bl  "), rgb[2]);
            fr.putObject(charIDToTypeID("Clr "), charIDToTypeID("RGBC"), c);
            fx.putObject(charIDToTypeID("FrFX"), charIDToTypeID("FrFX"), fr);
            d.putObject(charIDToTypeID("T   "), charIDToTypeID("Lefx"), fx);
            executeAction(charIDToTypeID("setd"), d, (typeof DialogModes !== "undefined") ? DialogModes.NO : 3);
        }} catch (e) {{}}
    }}

    var created = 0;
    for (var i = 0; i < items.length; i++) {{
        var it = items[i];
        var lyr = null;
        try {{
            lyr = (grp && grp.artLayers) ? grp.artLayers.add() : doc.artLayers.add();
        }} catch (e) {{
            lyr = doc.artLayers.add();
            try {{
                if (grp && typeof ElementPlacement !== "undefined") {{
                    lyr.move(grp, ElementPlacement.INSIDE);
                }}
            }} catch (e2) {{}}
        }}
        lyr.kind = LayerKind.TEXT;
        try {{ lyr.name = it.name; }} catch (e) {{}}
        var ti = lyr.textItem;
        ti.contents = it.text;
        try {{ ti.size = pxUnit(it.size); }} catch (e) {{ try {{ ti.size = it.size; }} catch (e2) {{}} }}
        try {{ ti.font = resolvePsFont(it.font, it.bold, it.italic); }} catch (e) {{}}
        try {{ ti.fauxBold = !!it.bold; }} catch (e) {{}}
        try {{ ti.fauxItalic = !!it.italic; }} catch (e) {{}}
        try {{ ti.horizontalScale = it.h_scale; }} catch (e) {{}}
        try {{ ti.verticalScale = it.v_scale; }} catch (e) {{}}
        try {{
            ti.useAutoLeading = false;
            ti.leading = pxUnit(Math.max(8, it.size * (it.line_spacing / 100.0)));
        }} catch (e) {{}}
        try {{
            if (typeof SolidColor !== "undefined") {{
                var sc = new SolidColor();
                sc.rgb.red = it.rgb[0];
                sc.rgb.green = it.rgb[1];
                sc.rgb.blue = it.rgb[2];
                ti.color = sc;
            }}
        }} catch (e) {{}}
        try {{
            if (typeof Justification !== "undefined") {{
                if (it.align === "right") ti.justification = Justification.RIGHT;
                else if (it.align === "left") ti.justification = Justification.LEFT;
                else if (it.align === "justify_all") ti.justification = Justification.FULLYJUSTIFIED;
                else if (it.align === "justify") ti.justification = Justification.RIGHTJUSTIFIED;
                else ti.justification = Justification.CENTER;
            }}
        }} catch (e) {{}}
        try {{
            if (typeof Direction !== "undefined") {{
                ti.direction = Direction.HORIZONTAL;
            }}
        }} catch (e) {{}}
        try {{ ti.position = [it.cx, it.cy]; }} catch (e) {{}}
        try {{
            var b = lyr.bounds;
            if (b && b.length === 4) {{
                var curCx = (boundPx(b[0]) + boundPx(b[2])) / 2.0;
                var curCy = (boundPx(b[1]) + boundPx(b[3])) / 2.0;
                if (isFinite(curCx) && isFinite(curCy)) {{
                    lyr.translate(it.cx - curCx, it.cy - curCy);
                }}
            }}
        }} catch (e) {{}}
        if (it.rotation && Math.abs(it.rotation) > 0.1) {{
            try {{
                if (typeof AnchorPosition !== "undefined") {{
                    lyr.rotate(it.rotation, AnchorPosition.MIDDLECENTER);
                }} else {{
                    lyr.rotate(it.rotation);
                }}
            }} catch (e) {{}}
        }}
        if (it.stroke_w > 0) {{
            try {{ doc.activeLayer = lyr; }} catch (e) {{}}
            addStrokeEffect(it.stroke_w, it.stroke_rgb);
        }}
        created++;
    }}

    try {{
        if (app.preferences && oldUnits !== null) app.preferences.rulerUnits = oldUnits;
        if (app.preferences && oldTypeUnits !== null) app.preferences.typeUnits = oldTypeUnits;
    }} catch (e) {{}}
    alert("Added " + created + " editable text layers (Mutarris).");
}})();
"""
    os.makedirs(os.path.dirname(os.path.abspath(output_jsx_path)), exist_ok=True)
    with open(output_jsx_path, "w", encoding="utf-8") as f:
        f.write(jsx_code)
    return True, output_jsx_path


def export_page_to_psd(image_path, texts_list=None, bleach_qimg=None, inpaint_qimg=None,
                       shapes_list=None, watermarks_list=None, output_psd_path=None,
                       modesty_qimg=None, page_levels=None, export_jsx=False, editable_text=True):
    """
    تصدير صفحة مانغا فردية كملف فوتوشوب PSD متعدد الطبقات:
    1. Background (الصورة الأصلية)
    2. Bleach & Inpaint (التبييض والترميم)
    3. كل فقاعة نصية في طبقة منفصلة باسمها ونصها العربي.
    4. طبقات الشعارات (إن وُجدت).
    5. صورة معاينة مدمجة مضغوطة بـ RLE لظهور المصغّرات في النظام وفوتوشوب.
    """
    if not os.path.exists(image_path):
        return False, f"ملف الصورة غير موجود: {image_path}"

    try:
        pil_img = Image.open(image_path).convert("RGBA")
    except Exception as e:
        return False, f"تعذر قراءة صورة الصفحة: {e}"

    w, h = pil_img.size
    bg_np = np.array(pil_img)
    if page_levels:
        try:
            import advanced_tools
            if advanced_tools.is_levels_active(page_levels):
                bgr_raw = bg_np[:, :, [2, 1, 0]].copy()
                bgr_clean = advanced_tools.apply_manga_levels_bgr(bgr_raw, page_levels)
                bg_np = bg_np.copy()
                bg_np[:, :, 0] = bgr_clean[:, :, 2]
                bg_np[:, :, 1] = bgr_clean[:, :, 1]
                bg_np[:, :, 2] = bgr_clean[:, :, 0]
        except Exception:
            pass

    # تجهيز صورة المعاينة المدمجة النهائية (Merged Composite Preview)
    merged_qimg = QImage(bg_np.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
    p_merged = QPainter(merged_qimg)
    p_merged.setRenderHint(QPainter.Antialiasing, True)
    p_merged.setRenderHint(QPainter.SmoothPixmapTransform, True)

    layer_records = []

    # 1. طبقة الخلفية الأصلية
    bg_layer = layers.LayerRecord(
        top=0, bottom=h, left=0, right=w,
        name="Background",
        channels={
            -1: layers.ChannelImageData(np.ascontiguousarray(bg_np[:, :, 3]), compression=enums.Compression.rle),
            0: layers.ChannelImageData(np.ascontiguousarray(bg_np[:, :, 0]), compression=enums.Compression.rle),
            1: layers.ChannelImageData(np.ascontiguousarray(bg_np[:, :, 1]), compression=enums.Compression.rle),
            2: layers.ChannelImageData(np.ascontiguousarray(bg_np[:, :, 2]), compression=enums.Compression.rle),
        },
        blocks=[tagged_block.UnicodeLayerName(name="الخلفية الأصلية")]
    )
    bg_layer._mask = _NoLayerMask()
    layer_records.append(bg_layer)

    # 2. طبقة التبييض والترميم الذكي (إن وُجدت)
    bleach_full = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    bleach_full.fill(Qt.transparent)
    p_bleach = QPainter(bleach_full)
    has_bleach = False

    if inpaint_qimg is not None and not inpaint_qimg.isNull():
        p_bleach.drawImage(0, 0, inpaint_qimg)
        has_bleach = True
    if bleach_qimg is not None and not bleach_qimg.isNull():
        p_bleach.drawImage(0, 0, bleach_qimg)
        has_bleach = True

    if shapes_list:
        for s in shapes_list:
            col = s.get("color", QColor(255, 255, 255))
            if not isinstance(col, QColor):
                col = QColor(str(col))
            p_bleach.setBrush(QBrush(col))
            p_bleach.setPen(QPen(col, 1))
            poly = s.get("polygon")
            if poly is not None:
                p_bleach.drawPolygon(poly)
                has_bleach = True
    p_bleach.end()

    if has_bleach:
        p_merged.drawImage(0, 0, bleach_full)
        rgba_b = _qimage_to_straight_rgba_np(bleach_full)
        alpha_b = rgba_b[:, :, 3]
        y_b, x_b = np.where(alpha_b > 0)
        if len(y_b) > 0:
            top_b, bot_b = max(0, int(y_b.min())), min(h, int(y_b.max()) + 1)
            lft_b, rgt_b = max(0, int(x_b.min())), min(w, int(x_b.max()) + 1)
            crop_b = np.ascontiguousarray(rgba_b[top_b:bot_b, lft_b:rgt_b])
            b_layer = _create_psd_layer_from_rgba(crop_b, top_b, bot_b, lft_b, rgt_b, "تبييض وترميم")
            layer_records.append(b_layer)

    # 2b. طبقة الستر وتعديل الرسم المستقلة فوق التبييض وتحت النصوص (إن وُجدت)
    if modesty_qimg is not None and not modesty_qimg.isNull():
        rgba_m = _qimage_to_straight_rgba_np(modesty_qimg)
        y_m, x_m = np.where(rgba_m[:, :, 3] > 0)
        if len(y_m) > 0:
            p_merged.drawImage(0, 0, modesty_qimg)
            top_m, bot_m = max(0, int(y_m.min())), min(h, int(y_m.max()) + 1)
            lft_m, rgt_m = max(0, int(x_m.min())), min(w, int(x_m.max()) + 1)
            crop_m = np.ascontiguousarray(rgba_m[top_m:bot_m, lft_m:rgt_m])
            layer_records.append(_create_psd_layer_from_rgba(crop_m, top_m, bot_m, lft_m, rgt_m, "ستر وتعديل الرسم"))

    # 3. طبقات النصوص المستقلة لكل فقاعة (مع تضمين TySh + lfx2 أصلية قابلة للتعديل)
    texts_list = [t for t in (texts_list or []) if not (isinstance(t, dict) and t.get("hidden"))]
    for idx, t in enumerate(texts_list):
        res = render_single_text_to_rgba(t, w, h, return_meta=True)
        if res is None:
            continue
        crop_txt, top_t, bot_t, lft_t, rgt_t, t_meta = res
        txt_layer_q = QImage(crop_txt.data, rgt_t - lft_t, bot_t - top_t, (rgt_t - lft_t) * 4, QImage.Format_RGBA8888)
        p_merged.drawImage(lft_t, top_t, txt_layer_q)

        txt_snippet = str(t.get("text", "")).replace("\n", " ").strip()[:24]
        b_code = t.get("bubble_code") or f"B{idx + 1}"
        layer_title = f"{b_code}: {txt_snippet}"

        extra_blocks = []
        layer_crop, l_top, l_bot, l_lft, l_rgt = crop_txt, top_t, bot_t, lft_t, rgt_t
        if editable_text:
            tysh_blk = _build_native_tysh_block(t, top_t, bot_t, lft_t, rgt_t, layout_meta=t_meta)
            if tysh_blk is not None:
                extra_blocks.append(tysh_blk)
            stroke_w = float(t.get("stroke_width", 0) or 0)
            stroke2_w = float(t.get("stroke2_width", 0) or 0)
            if stroke_w > 0:
                use_live_lfx = (stroke2_w <= 0)
                if use_live_lfx:
                    fill_res = render_single_text_to_rgba(t, w, h, return_meta=False, omit_primary_stroke=True)
                    if fill_res is not None:
                        layer_crop, l_top, l_bot, l_lft, l_rgt = fill_res
                lfx_blk = _build_native_stroke_lfx2_block(
                    stroke_w,
                    t.get("stroke_color", QColor(255, 255, 255)),
                    t.get("stroke_position", "outside"),
                    enabled=use_live_lfx,
                )
                if lfx_blk is not None:
                    extra_blocks.append(lfx_blk)

        txt_layer = _create_psd_layer_from_rgba(
            layer_crop, l_top, l_bot, l_lft, l_rgt, layer_title, extra_blocks=extra_blocks
        )
        layer_records.append(txt_layer)

    # 4. طبقات الشعارات والصور (إن وُجدت)
    visible_wms = [wm for wm in (watermarks_list or []) if not (isinstance(wm, dict) and wm.get("hidden"))]
    for wm_idx, wm in enumerate(visible_wms):
        wm_res = _render_watermark_layer_rgba(wm, w, h)
        if wm_res is None:
            continue
        crop_wm, top_w, bot_w, lft_w, rgt_w = wm_res
        wm_layer_q = QImage(crop_wm.data, rgt_w - lft_w, bot_w - top_w, (rgt_w - lft_w) * 4, QImage.Format_RGBA8888)
        p_merged.drawImage(lft_w, top_w, wm_layer_q)
        wm_title = f"شعار {wm_idx + 1}"
        layer_records.append(_create_psd_layer_from_rgba(crop_wm, top_w, bot_w, lft_w, rgt_w, wm_title))

    p_merged.end()

    # إنشاء وكتابة ملف الـ PSD بدقة 72 DPI وصورة معاينة مدمجة مضغوطة بـ RLE
    psd = core.PsdFile(num_channels=3, height=h, width=w, depth=8, color_mode=enums.ColorMode.rgb)
    psd.image_resources = image_resources.ImageResources(blocks=[_build_resolution_info_72dpi_block()])
    psd.layer_and_mask_info.layer_info.layer_records = layer_records
    merged_rgb_q = merged_qimg.convertToFormat(QImage.Format_RGB888)
    m_bpl = merged_rgb_q.bytesPerLine()
    m_ptr = merged_rgb_q.constBits()
    m_ptr.setsize(h * m_bpl)
    m_raw = np.frombuffer(m_ptr, dtype=np.uint8).reshape((h, m_bpl))
    merged_rgb = m_raw[:, :w * 3].reshape((h, w, 3))
    psd.image_data = image_data.ImageData(
        channels=np.ascontiguousarray(np.transpose(merged_rgb, (2, 0, 1))),
        compression=enums.Compression.rle
    )

    if not output_psd_path:
        base_no_ext = os.path.splitext(image_path)[0]
        output_psd_path = f"{base_no_ext}.psd"

    os.makedirs(os.path.dirname(os.path.abspath(output_psd_path)), exist_ok=True)
    tmp_psd = output_psd_path + ".tmp"
    try:
        with open(tmp_psd, "wb") as f:
            psd.write(f)
        os.replace(tmp_psd, output_psd_path)
        if export_jsx and texts_list:
            try:
                jsx_path = os.path.splitext(output_psd_path)[0] + "_texts.jsx"
                export_photoshop_jsx(texts_list, w, h, jsx_path, psd_filename=output_psd_path)
            except Exception as _je:
                print(f"Warning: failed exporting JSX script: {_je}")
        return True, output_psd_path
    except Exception as e:
        if os.path.exists(tmp_psd):
            try:
                os.remove(tmp_psd)
            except OSError:
                pass
        return False, f"فشل تصدير ملف PSD: {e}"


def export_chapter_to_psd(images_list, texts_history=None, bleach_masks=None,
                          inpaint_layers=None, shapes_history=None, watermark_images_history=None,
                          output_dir=None, progress_cb=None, cancel_check=None,
                          modesty_layers=None, page_levels_map=None, export_jsx=False, editable_text=True):
    """
    تصدير كامل صفحات الفصل إلى مجلد PSD منفصل:
    (PSD/01.psd, PSD/02.psd, ...)
    """
    if not images_list:
        return 0, []

    texts_history = texts_history or {}
    bleach_masks = bleach_masks or {}
    inpaint_layers = inpaint_layers or {}
    modesty_layers = modesty_layers or {}
    shapes_history = shapes_history or {}
    watermark_images_history = watermark_images_history or {}

    first_dir = os.path.dirname(os.path.abspath(images_list[0]))
    if not output_dir:
        output_dir = os.path.join(first_dir, "PSD")

    os.makedirs(output_dir, exist_ok=True)

    success_count = 0
    exported_files = []
    total = len(images_list)

    for idx, fpath in enumerate(images_list):
        if cancel_check and cancel_check():
            break
        fname = os.path.basename(fpath)
        stem = os.path.splitext(fname)[0]
        out_psd = os.path.join(output_dir, f"{stem}.psd")

        if progress_cb:
            progress_cb(idx + 1, total, f"تصدير صفحة {fname} إلى فوتوشوب ({idx + 1}/{total})...")

        t_list = texts_history.get(fpath, [])
        bq = bleach_masks.get(fpath)
        iq = inpaint_layers.get(fpath)
        sh = shapes_history.get(fpath, [])
        wms = watermark_images_history.get(fpath, [])

        ok, msg = export_page_to_psd(
            image_path=fpath,
            texts_list=t_list,
            bleach_qimg=bq,
            inpaint_qimg=iq,
            shapes_list=sh,
            watermarks_list=wms,
            output_psd_path=out_psd,
            modesty_qimg=modesty_layers.get(fpath),
            page_levels=(page_levels_map or {}).get(fpath),
            export_jsx=export_jsx,
            editable_text=editable_text,
        )
        if ok:
            success_count += 1
            exported_files.append(out_psd)
        else:
            print(f"Warning: failed exporting PSD for {fname}: {msg}")

    return success_count, exported_files


from PyQt5.QtWidgets import (
    QDialog, QLayout, QVBoxLayout, QHBoxLayout, QRadioButton,
    QCheckBox, QPushButton, QLabel, QProgressBar, QFileDialog, QMessageBox,
    QLineEdit, QGroupBox
)


class PSDExportDialog(QDialog):
    """نافذة تصدير صفحات المانغا إلى ملفات فوتوشوب PSD بطبقات حرة ومستقلة"""
    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window, Qt.Dialog | Qt.WindowCloseButtonHint)
        self.main_window = main_window
        self._exporting = False
        self._cancel_requested = False
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle("تصدير إلى فوتوشوب (PSD)")
        self.setMinimumWidth(540)
        self.setSizeGripEnabled(False)
        self._setup_ui()

    def _setup_ui(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #161922;
                color: #eceff1;
                font-family: 'Bahij Nassim', 'Bahij TheSansArabic', sans-serif;
            }
            QGroupBox {
                border: 1px solid #37474f;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 14px;
                font-weight: bold;
                color: #80d8ff;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 12px;
                padding: 0 8px;
            }
            QRadioButton, QCheckBox {
                color: #eceff1;
                font-size: 13px;
                spacing: 8px;
            }
            QRadioButton::indicator, QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
            QLineEdit {
                background-color: #202431;
                color: #ffffff;
                border: 1px solid #455a64;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QLayout.SetFixedSize)
        layout.setSpacing(12)
        layout.setContentsMargins(16, 16, 16, 16)

        # 1. نطاق التصدير
        scope_group = QGroupBox("نطاق التصدير:")
        scope_group.setMinimumWidth(500)
        scope_layout = QVBoxLayout(scope_group)
        scope_layout.setSpacing(8)

        cur_fname = ""
        if 0 <= self.main_window.current_index < len(self.main_window.images_list):
            cur_fname = os.path.basename(self.main_window.images_list[self.main_window.current_index])

        self.radio_current = QRadioButton(f"الصفحة المعروضة حاليًا فقط ({cur_fname or 'الصفحة الحالية'})")
        self.radio_current.setChecked(True)

        tot_pages = len(self.main_window.images_list)
        self.radio_all = QRadioButton(f"كامل صفحات الفصل ({tot_pages} صفحة إلى مجلد PSD/)")

        scope_layout.addWidget(self.radio_current)
        scope_layout.addWidget(self.radio_all)
        layout.addWidget(scope_group)

        # 2. مسار مجلد التصدير
        path_group = QGroupBox("مجلد الحفظ:")
        path_layout = QHBoxLayout(path_group)
        path_layout.setSpacing(8)

        first_dir = os.path.dirname(os.path.abspath(self.main_window.images_list[0])) if self.main_window.images_list else ""
        default_out = os.path.join(first_dir, "PSD") if first_dir else ""

        self.path_edit = QLineEdit(default_out)
        btn_browse = QPushButton("استعراض...")
        btn_browse.setFixedHeight(32)
        btn_browse.setStyleSheet("""
            QPushButton {
                background-color: #37474f;
                color: #ffffff;
                border-radius: 5px;
                padding: 0 14px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #455a64; }
        """)
        btn_browse.clicked.connect(self._browse_dir)

        path_layout.addWidget(self.path_edit, 1)
        path_layout.addWidget(btn_browse)
        layout.addWidget(path_group)

        # 3. خيارات إضافية
        self.chk_editable_text = QCheckBox("تصدير النصوص كطبقات نص حيّة قابلة للتعديل داخل الـ PSD مباشرةً (فوتوشوب / فوتوبيا)")
        self.chk_editable_text.setChecked(True)
        layout.addWidget(self.chk_editable_text)

        self.lbl_photopea_hint = QLabel(
            "تنبيه لمستخدمي فوتوبيا (Photopea): لتحرير النصوص بالخط نفسه، أضِف ملف الخط (.ttf أو .otf) "
            "من مجلد fonts إلى فوتوبيا مرةً واحدة؛ وإلا استبدله بالخط الافتراضي عند التعديل."
        )
        self.lbl_photopea_hint.setWordWrap(True)
        self.lbl_photopea_hint.setStyleSheet("color: #8a94a6; font-size: 11px; padding: 0 22px 4px 4px;")
        self.chk_editable_text.toggled.connect(self.lbl_photopea_hint.setVisible)
        layout.addWidget(self.lbl_photopea_hint)

        self.chk_open_folder = QCheckBox("فتح مجلد الملفات بعد اكتمال التصدير")
        self.chk_open_folder.setChecked(True)
        layout.addWidget(self.chk_open_folder)

        # 4. شريط التقدم
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(22)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #1a1d27;
                border: 1px solid #37474f;
                border-radius: 6px;
                text-align: center;
                color: white;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #aa00ff, stop:1 #ea80fc);
                border-radius: 5px;
            }
        """)
        layout.addWidget(self.progress_bar)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #b0bec5; font-size: 12px;")
        layout.addWidget(self.status_lbl)

        # 5. أزرار التحكم
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_export = QPushButton("تصدير PSD")
        try:
            from PyQt5.QtCore import QSize
            from ui_theme import svg_icon
            self.btn_export.setIcon(svg_icon("layers", "#ffffff", 15))
            self.btn_export.setIconSize(QSize(15, 15))
        except Exception:
            pass
        self.btn_export.setFixedHeight(40)
        self.btn_export.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6a1b9a, stop:1 #8e24aa);
                color: #ffffff;
                font-size: 14px;
                font-weight: bold;
                border-radius: 6px;
                border: 1px solid #ba68c8;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7b1fa2, stop:1 #9c27b0);
            }
            QPushButton:disabled {
                background-color: #37474f;
                color: #78909c;
                border-color: #455a64;
            }
        """)
        self.btn_export.clicked.connect(self._run_export)

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.setFixedHeight(40)
        btn_cancel.setFixedWidth(80)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #263238;
                color: #b0bec5;
                font-size: 13px;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #37474f; color: white; }
        """)
        btn_cancel.clicked.connect(self._on_cancel)

        btn_row.addWidget(self.btn_export, 1)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)
        try:
            from ui_theme import install_rtl_button_icon_fix
            install_rtl_button_icon_fix(self)
        except Exception:
            pass

    def _on_cancel(self):
        if self._exporting:
            self._cancel_requested = True
            self.status_lbl.setText("جارٍ إيقاف التصدير بعد الصفحة الحالية...")
        else:
            self.reject()

    def _sync_live_scene_items(self, fpath):
        """مزامنة مواضع ونصوص العناصر الحية في اللوحة قبل تصدير PSD."""
        scene = getattr(self.main_window, 'scene', None)
        if scene is None:
            return
        for s in self.main_window.shapes_history.get(fpath, []):
            s_item = s.get("item")
            if s_item is not None:
                try:
                    if s_item.scene() == scene:
                        s["polygon"] = s_item.mapToScene(s_item.polygon())
                except (RuntimeError, Exception):
                    s["item"] = None
        for t in self.main_window.texts_history.get(fpath, []):
            t_item = t.get("item")
            if t_item is not None:
                try:
                    if t_item.scene() == scene:
                        t["x"] = t_item.pos().x()
                        t["y"] = t_item.pos().y()
                        t["text"] = t_item.toPlainText()
                        if hasattr(t_item, 'data_dict'):
                            w_t = float(t_item.data_dict.get("width", t.get("width", 150.0)))
                            t["width"] = w_t
                            t["v_stretch"] = t_item.data_dict.get("v_stretch", 100)
                            if hasattr(t_item, 'visual_vertical_bounds'):
                                mt, mb = t_item.visual_vertical_bounds()
                                t["center_x"] = t["x"] + w_t / 2.0
                                t["center_y"] = t["y"] + (mt + mb) / 2.0
                except (RuntimeError, Exception):
                    t["item"] = None
        for wm in getattr(self.main_window, 'watermark_images_history', {}).get(fpath, []):
            wm_item = wm.get("item")
            if wm_item is not None:
                try:
                    if wm_item.scene() == scene:
                        wm["x"] = wm_item.pos().x()
                        wm["y"] = wm_item.pos().y()
                except (RuntimeError, Exception):
                    wm["item"] = None

    def _browse_dir(self):
        start_dir = self.path_edit.text().strip() or ""
        try:
            from ui_theme import get_last_dialog_dir, remember_dialog_dir, pick_directory
            start_dir = get_last_dialog_dir("export", start_dir)
            d = pick_directory(self, "اختر مجلد حفظ ملفات PSD", start_dir)
        except Exception:
            remember_dialog_dir = None
            d = QFileDialog.getExistingDirectory(self, "اختر مجلد حفظ ملفات PSD", start_dir)
        if d:
            if remember_dialog_dir is not None:
                remember_dialog_dir("export", d)
            self.path_edit.setText(d)

    def _run_export(self):
        out_dir = self.path_edit.text().strip()
        if not out_dir:
            QMessageBox.warning(self, "تنبيه", "يرجى تحديد مجلد الحفظ.")
            return

        os.makedirs(out_dir, exist_ok=True)
        self.btn_export.setEnabled(False)
        self._exporting = True
        self._cancel_requested = False

        if self.radio_current.isChecked():
            if not (0 <= self.main_window.current_index < len(self.main_window.images_list)):
                QMessageBox.warning(self, "تنبيه", "لا توجد صفحة معروضة حاليًا.")
                self.btn_export.setEnabled(True)
                self._exporting = False
                return

            fpath = self.main_window.images_list[self.main_window.current_index]
            self._sync_live_scene_items(fpath)
            fname = os.path.basename(fpath)
            stem = os.path.splitext(fname)[0]
            out_psd = os.path.join(out_dir, f"{stem}.psd")

            self.status_lbl.setText("جارٍ توليد طبقات الفوتوشوب...")
            from PyQt5.QtWidgets import QApplication
            QApplication.processEvents()

            t_list = self.main_window.texts_history.get(fpath, [])
            bq = self.main_window.bleach_masks.get(fpath)
            iq = self.main_window.inpaint_layers.get(fpath)
            sh = self.main_window.shapes_history.get(fpath, [])
            wms = getattr(self.main_window, 'watermark_images_history', {}).get(fpath, [])

            ok, res = export_page_to_psd(
                image_path=fpath,
                texts_list=t_list,
                bleach_qimg=bq,
                inpaint_qimg=iq,
                shapes_list=sh,
                watermarks_list=wms,
                output_psd_path=out_psd,
                modesty_qimg=getattr(self.main_window, 'modesty_layers', {}).get(fpath),
                page_levels=getattr(self.main_window, 'page_levels_map', {}).get(fpath),
                export_jsx=False,
                editable_text=self.chk_editable_text.isChecked(),
            )
            self._exporting = False

            if ok:
                self.status_lbl.setText(f"✓ صُدّر {stem}.psd بنجاح.")
                live_note = (
                    "\n\nأُدرجت النصوص كطبقات حيّة (T) قابلة للتعديل المباشر في فوتوشوب وفوتوبيا دون الحاجة إلى أي سكربت."
                    "\nتنبيه لمستخدمي فوتوبيا: أضِف ملف الخط (.ttf أو .otf) من مجلد fonts إلى Photopea مرةً واحدة قبل التحرير؛ وإلا استبدله بالخط الافتراضي."
                    if (self.chk_editable_text.isChecked() and t_list) else ""
                )
                QMessageBox.information(self, "نجاح التصدير", f"صُدّر ملف الفوتوشوب بنجاح:\n{out_psd}{live_note}")
                if self.chk_open_folder.isChecked():
                    from PyQt5.QtCore import QTimer
                    QTimer.singleShot(150, lambda d=out_dir: self._open_in_file_manager(d))
                self.accept()
            else:
                self.btn_export.setEnabled(True)
                self.status_lbl.setText("فشل التصدير.")
                QMessageBox.critical(self, "خطأ", res)

        else:
            total = len(self.main_window.images_list)
            self.progress_bar.setVisible(True)
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(0)
            if 0 <= self.main_window.current_index < len(self.main_window.images_list):
                self._sync_live_scene_items(self.main_window.images_list[self.main_window.current_index])

            def update_prg(cur, tot, msg):
                self.progress_bar.setValue(cur)
                self.status_lbl.setText(msg)
                from PyQt5.QtWidgets import QApplication
                QApplication.processEvents()

            succ, files = export_chapter_to_psd(
                images_list=self.main_window.images_list,
                texts_history=self.main_window.texts_history,
                bleach_masks=self.main_window.bleach_masks,
                inpaint_layers=self.main_window.inpaint_layers,
                shapes_history=self.main_window.shapes_history,
                watermark_images_history=getattr(self.main_window, 'watermark_images_history', {}),
                output_dir=out_dir,
                progress_cb=update_prg,
                cancel_check=lambda: self._cancel_requested,
                modesty_layers=getattr(self.main_window, 'modesty_layers', {}),
                page_levels_map=getattr(self.main_window, 'page_levels_map', {}),
                export_jsx=False,
                editable_text=self.chk_editable_text.isChecked(),
            )
            self._exporting = False
            self.btn_export.setEnabled(True)

            if self._cancel_requested:
                self.status_lbl.setText(f"أُوقف التصدير عند {succ}/{total} صفحة PSD.")
                return

            self.status_lbl.setText(f"صُدّرت {succ}/{total} صفحة PSD بنجاح.")
            live_ch_note = (
                "\nأُدرجت النصوص مباشرةً كطبقات حيّة (T) قابلة للتعديل في فوتوشوب وفوتوبيا دون الحاجة إلى أي سكربت."
                "\nتنبيه لمستخدمي فوتوبيا: أضِف ملف الخط (.ttf أو .otf) من مجلد fonts إلى Photopea مرةً واحدة قبل التحرير؛ وإلا استبدله بالخط الافتراضي."
                if self.chk_editable_text.isChecked() else ""
            )
            QMessageBox.information(
                self, "نجاح التصدير",
                f"صُدّر {succ} ملف فوتوشوب (PSD) بنجاح إلى:\n{out_dir}\n\nيمكنك الآن فتحها والتعديل المباشر على طبقاتها بالفوتوشوب.{live_ch_note}"
            )
            if self.chk_open_folder.isChecked():
                from PyQt5.QtCore import QTimer
                QTimer.singleShot(150, lambda d=out_dir: self._open_in_file_manager(d))
            self.accept()

    def _open_in_file_manager(self, folder_path):
        try:
            from ui_theme import open_folder_in_file_manager
            open_folder_in_file_manager(folder_path)
        except Exception:
            pass
