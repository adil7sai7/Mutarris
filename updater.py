# -*- coding: utf-8 -*-
"""
وحدة التحقق من التحديثات والتحديث التلقائي لبرنامج المُطَرِّس (ويندوز ولينكس وماك).
- تفحص أحدث إصدار منشور على GitHub.
- تفضّل حزمة التحديث الخفيفة (دون النماذج الذكية) للحفاظ على حجم تنزيل صغير وسرعة التثبيت،
  مع التراجع تلقائيًّا للحزمة الكاملة عند الحاجة.
- تطبق التحديث بأمان في الخلفية بعد إغلاق البرنامج ثم تعيد تشغيله تلقائيًّا.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

from PyQt5.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from ui_theme import (
    C_BG_WINDOW,
    C_TEXT_PRIMARY,
    set_widget_variant,
    svg_icon,
)

APP_VERSION = "1.0.13"
GITHUB_REPO = "adil7sai7/Mutarris"
UPDATE_PREFS_PATH = os.path.expanduser("~/.config/Mutarris/update_prefs.json")

_VER_TAG_RE = re.compile(r"^v?(\d+(?:\.\d+)*)")


def get_current_version() -> str:
    """إرجاع رقم الإصدار الحالي من version.txt (بجانب الملف التنفيذي أو وحدة التحديث) أو من الثابت."""
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "version.txt"))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(os.path.join(meipass, "version.txt"))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "version.txt"))
    for p in candidates:
        try:
            if os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    raw = f.read().strip().lstrip("vV")
                if raw and _VER_TAG_RE.match(raw):
                    return raw
        except Exception:
            pass
    return APP_VERSION.lstrip("vV")


def parse_version(v_str: str) -> tuple:
    """تحويل نص الإصدار (مثل v1.0.10) إلى صف أعداد صحيح للمقارنة الدقيقة."""
    if not v_str:
        return (0,)
    m = _VER_TAG_RE.match(str(v_str).strip())
    if not m:
        return (0,)
    return tuple(int(part) for part in m.group(1).split("."))


def is_newer_version(latest: str, current: str) -> bool:
    """التحقق مما إذا كان الإصدار الأحدث أكبر فعليًّا من الحالي."""
    lt = list(parse_version(latest))
    ct = list(parse_version(current))
    max_len = max(len(lt), len(ct))
    lt.extend([0] * (max_len - len(lt)))
    ct.extend([0] * (max_len - len(ct)))
    return tuple(lt) > tuple(ct)


def _load_prefs() -> dict:
    try:
        if os.path.exists(UPDATE_PREFS_PATH):
            with open(UPDATE_PREFS_PATH, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def _save_prefs(data: dict) -> None:
    try:
        os.makedirs(os.path.dirname(UPDATE_PREFS_PATH), exist_ok=True)
        tmp = UPDATE_PREFS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, UPDATE_PREFS_PATH)
    except Exception:
        pass


def load_skipped_version() -> str:
    return str(_load_prefs().get("skipped_tag", "") or "")


def save_skipped_version(tag: str) -> None:
    d = _load_prefs()
    d["skipped_tag"] = str(tag or "").strip()
    _save_prefs(d)


def select_platform_asset(assets: list, is_windows: bool = None, is_macos: bool = None) -> tuple:
    """
    اختيار أفضل حزمة للنظام الحالي:
    1) حزمة التحديث الخفيفة (دون النماذج الذكية): Mutarris-Windows-update.zip / Mutarris-Linux-update.zip / Mutarris-macOS-update.zip
    2) الحزمة الكاملة كبديل احتياطي: Mutarris-Windows.zip / Mutarris-Linux.zip / Mutarris-macOS.zip
    """
    if is_windows is None:
        is_windows = (os.name == "nt")
    if is_macos is None:
        is_macos = (sys.platform == "darwin")
    if is_windows:
        patch_name = "Mutarris-Windows-update.zip"
        full_name = "Mutarris-Windows.zip"
    elif is_macos:
        patch_name = "Mutarris-macOS-update.zip"
        full_name = "Mutarris-macOS.zip"
    else:
        patch_name = "Mutarris-Linux-update.zip"
        full_name = "Mutarris-Linux.zip"

    by_name = {}
    for a in (assets or []):
        if isinstance(a, dict) and a.get("name") and a.get("browser_download_url"):
            by_name[a["name"]] = a

    if patch_name in by_name:
        a = by_name[patch_name]
        return a["browser_download_url"], a["name"], int(a.get("size", 0) or 0), True
    if full_name in by_name:
        a = by_name[full_name]
        return a["browser_download_url"], a["name"], int(a.get("size", 0) or 0), False
    return "", "", 0, False


def _format_size_mb(size_bytes: int) -> str:
    if not size_bytes or size_bytes <= 0:
        return "غير محدد"
    mb = size_bytes / (1024.0 * 1024.0)
    if mb >= 100:
        return f"{mb:.0f} MB"
    return f"{mb:.1f} MB"


def fetch_latest_release(timeout: float = 8.0) -> dict:
    """جلب بيانات أحدث إصدار مستقر من GitHub Releases."""
    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=15"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"Mutarris-Updater/{get_current_version()}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    releases = json.loads(raw)
    if not isinstance(releases, list):
        raise ValueError("صيغة استجابة GitHub غير صالحة.")

    candidates = []
    for rel in releases:
        if not isinstance(rel, dict):
            continue
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag = str(rel.get("tag_name") or "").strip()
        if not _VER_TAG_RE.match(tag):
            continue
        candidates.append(rel)

    if not candidates:
        return {}

    candidates.sort(key=lambda r: parse_version(r.get("tag_name", "")), reverse=True)
    best = candidates[0]
    tag = str(best.get("tag_name") or "").strip()
    dl_url, asset_name, asset_size, is_patch = select_platform_asset(best.get("assets") or [])
    return {
        "tag": tag,
        "version": tag.lstrip("vV"),
        "name": str(best.get("name") or tag).strip(),
        "notes": str(best.get("body") or "").strip(),
        "html_url": str(best.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases").strip(),
        "download_url": dl_url,
        "asset_name": asset_name,
        "asset_size": asset_size,
        "is_patch": is_patch,
    }


def safe_extract_zip(zip_path: str, dest_dir: str) -> None:
    """فك ضغط آمن يمنع ثغرة الخروج خارج المجلد (Zip-Slip)."""
    dest_abs = os.path.abspath(dest_dir)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_path = os.path.abspath(os.path.join(dest_abs, member.filename))
            if not (member_path == dest_abs or member_path.startswith(dest_abs + os.sep)):
                raise ValueError(f"ملف غير آمن داخل الأرشيف: {member.filename}")
        zf.extractall(dest_abs)


def _locate_stage_root(extract_dir: str) -> str:
    """تحديد المجلد الداخلي الذي يحتوي على الملف التنفيذي للبرنامج (أو حزمة .app على ماك)."""
    exe_name = "Mutarris.exe" if os.name == "nt" else "Mutarris"
    if sys.platform == "darwin":
        direct_app = os.path.join(extract_dir, "Mutarris.app")
        if os.path.isdir(direct_app) and os.path.isfile(os.path.join(direct_app, "Contents", "MacOS", exe_name)):
            return direct_app
    if os.path.isfile(os.path.join(extract_dir, exe_name)):
        return extract_dir
    for entry in os.listdir(extract_dir):
        sub = os.path.join(extract_dir, entry)
        if sys.platform == "darwin" and os.path.isdir(sub):
            if entry.endswith(".app") and os.path.isfile(os.path.join(sub, "Contents", "MacOS", exe_name)):
                return sub
            nested_app = os.path.join(sub, "Mutarris.app")
            if os.path.isdir(nested_app) and os.path.isfile(os.path.join(nested_app, "Contents", "MacOS", exe_name)):
                return nested_app
        if os.path.isdir(sub) and os.path.isfile(os.path.join(sub, exe_name)):
            return sub
    return ""


class UpdateCheckWorker(QThread):
    check_finished = pyqtSignal(object, str)  # (release_dict or None, err_msg)

    def __init__(self, parent=None):
        super().__init__(parent)

    def run(self):
        try:
            info = fetch_latest_release(timeout=8.0)
            self.check_finished.emit(info, "")
        except urllib.error.HTTPError as e:
            self.check_finished.emit(None, f"تعذّر الوصول إلى خادم التحديثات (HTTP {e.code}).")
        except Exception as e:
            self.check_finished.emit(None, f"تعذّر التحقق من التحديثات:\n{e}")


class UpdateDownloadWorker(QThread):
    progress_changed = pyqtSignal(int, int, str)  # (downloaded, total, status_text)
    download_ready = pyqtSignal(str, str)         # (stage_root, zip_path)
    download_failed = pyqtSignal(str)

    def __init__(self, download_url: str, expected_size: int = 0, parent=None):
        super().__init__(parent)
        self.download_url = download_url
        self.expected_size = int(expected_size or 0)
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        tmp_dir = ""
        zip_path = ""
        try:
            tmp_dir = tempfile.mkdtemp(prefix="mutarris_upd_")
            zip_path = os.path.join(tmp_dir, "update.zip")
            extract_dir = os.path.join(tmp_dir, "extracted")
            os.makedirs(extract_dir, exist_ok=True)

            req = urllib.request.Request(
                self.download_url,
                headers={"User-Agent": f"Mutarris-Updater/{get_current_version()}"},
            )
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                hdr_len = resp.headers.get("Content-Length")
                total = int(hdr_len) if (hdr_len and hdr_len.isdigit()) else self.expected_size
                downloaded = 0
                with open(zip_path, "wb") as out_f:
                    while True:
                        if self._cancelled:
                            raise RuntimeError("أُلغي التنزيل.")
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        msg = (
                            f"جارٍ التنزيل: {_format_size_mb(downloaded)} / {_format_size_mb(total)}"
                            if total > 0
                            else f"جارٍ التنزيل: {_format_size_mb(downloaded)}"
                        )
                        self.progress_changed.emit(downloaded, total, msg)

            if self._cancelled:
                raise RuntimeError("أُلغي التنزيل.")

            self.progress_changed.emit(downloaded, downloaded, "جارٍ تجهيز ملفات التحديث...")
            safe_extract_zip(zip_path, extract_dir)
            stage_root = _locate_stage_root(extract_dir)
            if not stage_root:
                raise RuntimeError("حزمة التحديث لا تحتوي على الملف التنفيذي للمُطَرِّس.")

            self.download_ready.emit(stage_root, tmp_dir)
        except Exception as e:
            if tmp_dir and os.path.isdir(tmp_dir):
                shutil.rmtree(tmp_dir, ignore_errors=True)
            self.download_failed.emit(str(e))


class GitSourceUpdateWorker(QThread):
    finished_result = pyqtSignal(bool, str)

    def __init__(self, repo_dir: str, parent=None):
        super().__init__(parent)
        self.repo_dir = repo_dir

    def run(self):
        try:
            proc = subprocess.run(
                ["git", "pull", "--ff-only"],
                cwd=self.repo_dir,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode == 0:
                self.finished_result.emit(True, (proc.stdout or "").strip())
            else:
                err = (proc.stderr or proc.stdout or "تعذّر جلب التحديثات.").strip()
                self.finished_result.emit(False, err)
        except Exception as e:
            self.finished_result.emit(False, str(e))


def _save_app_state_before_restart(main_window) -> None:
    if main_window is None:
        return
    try:
        if getattr(main_window, "images_list", None) and hasattr(main_window, "save_current_project"):
            main_window.save_current_project(show_msg=False)
    except Exception:
        pass
    try:
        if hasattr(main_window, "save_session"):
            main_window.save_session(immediate=True)
        elif hasattr(main_window, "save_session_now"):
            main_window.save_session_now()
    except Exception:
        pass


def apply_update_and_restart(stage_root: str, temp_root: str, main_window=None) -> tuple:
    """استبدال ملفات البرنامج بالنسخة الجديدة وإعادة التشغيل تلقائيًّا بعد الإغلاق."""
    if not getattr(sys, "frozen", False):
        return False, "هذه النسخة تعمل من الشيفرة المصدرية وليست حزمةً محمولة."

    app_dir = os.path.dirname(os.path.abspath(sys.executable))
    test_file = os.path.join(app_dir, ".mutarris_write_test")
    try:
        with open(test_file, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(test_file)
    except Exception:
        return False, "مجلد البرنامج محمي ضد الكتابة؛ افتح صفحة الإصدار للتحديث يدويًّا."

    _save_app_state_before_restart(main_window)
    pid = os.getpid()

    try:
        if os.name == "nt":
            ps1_path = os.path.join(tempfile.gettempdir(), f"mutarris_updater_{pid}.ps1")
            ps_script = f"""$ErrorActionPreference = 'Stop'
$ParentPid = {pid}
$StageRoot = '{stage_root.replace("'", "''")}'
$TempRoot = '{temp_root.replace("'", "''")}'
$AppDir = '{app_dir.replace("'", "''")}'
for ($i = 0; $i -lt 100; $i++) {{
    if (-not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) {{ break }}
    Start-Sleep -Milliseconds 300
}}
Start-Sleep -Milliseconds 800
for ($attempt = 1; $attempt -le 5; $attempt++) {{
    try {{
        Copy-Item -Path (Join-Path $StageRoot '*') -Destination $AppDir -Recurse -Force
        break
    }} catch {{
        if ($attempt -eq 5) {{ break }}
        Start-Sleep -Milliseconds 600
    }}
}}
try {{ Remove-Item -Path $TempRoot -Recurse -Force -ErrorAction SilentlyContinue }} catch {{}}
Start-Process -FilePath (Join-Path $AppDir 'Mutarris.exe') -WorkingDirectory $AppDir
Start-Sleep -Milliseconds 400
try {{ Remove-Item -Path $PSCommandPath -Force -ErrorAction SilentlyContinue }} catch {{}}
"""
            with open(ps1_path, "w", encoding="utf-8-sig") as f:
                f.write(ps_script)
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", ps1_path],
                creationflags=flags,
                close_fds=True,
            )
        elif sys.platform == "darwin" and stage_root.endswith(".app"):
            # Detect whether the running executable lives inside a .app/Contents/MacOS bundle.
            target_app = ""
            norm_app_dir = os.path.normpath(app_dir)
            if (
                os.path.basename(norm_app_dir) == "MacOS"
                and os.path.basename(os.path.dirname(norm_app_dir)) == "Contents"
            ):
                cand_app = os.path.dirname(os.path.dirname(norm_app_dir))
                if cand_app.endswith(".app"):
                    target_app = cand_app
            sh_path = os.path.join(tempfile.gettempdir(), f"mutarris_updater_{pid}.sh")
            if target_app:
                sh_script = f"""#!/usr/bin/env bash
PARENT_PID={pid}
STAGE_ROOT={shlex.quote(stage_root)}
TEMP_ROOT={shlex.quote(temp_root)}
TARGET_APP={shlex.quote(target_app)}
while kill -0 "$PARENT_PID" 2>/dev/null; do sleep 0.3; done
sleep 0.5
ditto "$STAGE_ROOT" "$TARGET_APP"
xattr -cr "$TARGET_APP" 2>/dev/null || true
chmod +x "$TARGET_APP/Contents/MacOS/Mutarris" 2>/dev/null || true
rm -rf "$TEMP_ROOT" 2>/dev/null || true
open -n "$TARGET_APP"
rm -f "$0" 2>/dev/null || true
"""
            else:
                inner_stage = os.path.join(stage_root, "Contents", "MacOS")
                sh_script = f"""#!/usr/bin/env bash
PARENT_PID={pid}
STAGE_ROOT={shlex.quote(inner_stage)}
TEMP_ROOT={shlex.quote(temp_root)}
APP_DIR={shlex.quote(app_dir)}
while kill -0 "$PARENT_PID" 2>/dev/null; do sleep 0.3; done
sleep 0.5
cp -rf "$STAGE_ROOT"/. "$APP_DIR"/
chmod +x "$APP_DIR/Mutarris" 2>/dev/null || true
rm -rf "$TEMP_ROOT" 2>/dev/null || true
nohup "$APP_DIR/Mutarris" >/dev/null 2>&1 &
rm -f "$0" 2>/dev/null || true
"""
            with open(sh_path, "w", encoding="utf-8") as f:
                f.write(sh_script)
            os.chmod(sh_path, 0o755)
            subprocess.Popen(["bash", sh_path], start_new_session=True, close_fds=True)
        else:
            sh_path = os.path.join(tempfile.gettempdir(), f"mutarris_updater_{pid}.sh")
            sh_script = f"""#!/usr/bin/env bash
PARENT_PID={pid}
STAGE_ROOT={shlex.quote(stage_root)}
TEMP_ROOT={shlex.quote(temp_root)}
APP_DIR={shlex.quote(app_dir)}
while kill -0 "$PARENT_PID" 2>/dev/null; do sleep 0.3; done
sleep 0.5
cp -rf "$STAGE_ROOT"/. "$APP_DIR"/
chmod +x "$APP_DIR/Mutarris" 2>/dev/null || true
rm -rf "$TEMP_ROOT" 2>/dev/null || true
nohup "$APP_DIR/Mutarris" >/dev/null 2>&1 &
rm -f "$0" 2>/dev/null || true
"""
            with open(sh_path, "w", encoding="utf-8") as f:
                f.write(sh_script)
            os.chmod(sh_path, 0o755)
            subprocess.Popen(["bash", sh_path], start_new_session=True, close_fds=True)
    except Exception as e:
        return False, f"تعذّر إطلاق مثبّت التحديث:\n{e}"

    QApplication.quit()
    return True, ""


class UpdateDialog(QDialog):
    """نافذة عرض وتنزيل وتثبيت تحديث المُطَرِّس تلقائيًّا (عربي RTL)."""

    def __init__(self, release_info: dict, main_window=None, parent=None):
        super().__init__(parent or main_window)
        self.release_info = dict(release_info or {})
        self.main_window = main_window
        self._dl_worker = None
        self._git_worker = None
        self._is_frozen = bool(getattr(sys, "frozen", False))
        self._repo_dir = os.path.dirname(os.path.abspath(__file__))
        self._has_git = (not self._is_frozen) and os.path.isdir(os.path.join(self._repo_dir, ".git"))

        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle("تحديث المُطَرِّس")
        self.setMinimumWidth(460)
        self.setStyleSheet(f"QDialog {{ background-color: {C_BG_WINDOW}; color: {C_TEXT_PRIMARY}; }}")
        self._build_ui()

    def _build_ui(self):
        cur_v = get_current_version()
        lat_v = self.release_info.get("version") or ""
        tag = self.release_info.get("tag") or f"v{lat_v}"
        asset_size = int(self.release_info.get("asset_size") or 0)
        is_patch = bool(self.release_info.get("is_patch", False))
        notes = (self.release_info.get("notes") or "").strip()

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        card = QFrame(self)
        card.setStyleSheet(
            "QFrame { background-color: #1f2433; border: 1px solid #3b445c; "
            "border-right: 3px solid #22c55e; border-radius: 7px; }"
        )
        card_l = QVBoxLayout(card)
        card_l.setContentsMargins(12, 10, 12, 10)
        card_l.setSpacing(6)

        title = QLabel(f"يتوفر إصدار جديد: v{lat_v}", card)
        title.setStyleSheet("color: #f8fafc; font-size: 14px; font-weight: 800; border: none; background: transparent;")
        card_l.addWidget(title)

        kind_txt = "تحديث خفيف (يحفظ النماذج الذكية)" if is_patch else "الحزمة الكاملة"
        size_txt = f"  •  الحجم: {_format_size_mb(asset_size)}" if (self._is_frozen and asset_size > 0) else ""
        meta_lbl = QLabel(
            f"الإصدار الحالي: v{cur_v}   ←   الجديد: v{lat_v}{size_txt}\n{kind_txt if self._is_frozen else 'نسخة مطوّر (تحديث مباشر عبر Git)'}",
            card,
        )
        meta_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; border: none; background: transparent;")
        meta_lbl.setWordWrap(True)
        card_l.addWidget(meta_lbl)
        root.addWidget(card)

        if notes:
            notes_view = QTextBrowser(self)
            notes_view.setOpenExternalLinks(True)
            notes_view.setMaximumHeight(140)
            notes_view.setStyleSheet(
                "QTextBrowser { background-color: #141722; color: #cbd5e1; "
                "border: 1px solid #2d3448; border-radius: 6px; padding: 8px; font-size: 12px; }"
            )
            notes_view.setPlainText(notes)
            root.addWidget(notes_view)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedHeight(20)
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet(
            "QProgressBar { background-color: #141722; color: #f8fafc; border: 1px solid #334155; "
            "border-radius: 5px; text-align: center; font-size: 11px; }"
            "QProgressBar::chunk { background-color: #16a34a; border-radius: 4px; }"
        )
        root.addWidget(self.progress_bar)

        self.status_lbl = QLabel("", self)
        self.status_lbl.setStyleSheet("color: #93c5fd; font-size: 11px;")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setVisible(False)
        root.addWidget(self.status_lbl)

        btns = QHBoxLayout()
        btns.setSpacing(6)

        can_auto = (self._is_frozen and bool(self.release_info.get("download_url"))) or self._has_git
        self.btn_update = QPushButton("تحديث تلقائي الآن", self)
        self.btn_update.setIcon(svg_icon("download", "#ffffff", 13))
        self.btn_update.setFixedHeight(32)
        set_widget_variant(self.btn_update, "primary")
        self.btn_update.setVisible(can_auto)
        self.btn_update.clicked.connect(self._start_update)

        self.btn_open_page = QPushButton("فتح صفحة الإصدار", self)
        self.btn_open_page.setIcon(svg_icon("external-link", "#e2e8f0", 13))
        self.btn_open_page.setFixedHeight(32)
        set_widget_variant(self.btn_open_page, "secondary")
        self.btn_open_page.clicked.connect(self._open_release_page)

        self.btn_skip = QPushButton("تجاهل هذا الإصدار", self)
        self.btn_skip.setFixedHeight(32)
        set_widget_variant(self.btn_skip, "ghost")
        self.btn_skip.clicked.connect(lambda: (save_skipped_version(tag), self.reject()))

        self.btn_close = QPushButton("إغلاق", self)
        self.btn_close.setFixedHeight(32)
        set_widget_variant(self.btn_close, "secondary")
        self.btn_close.clicked.connect(self._on_close_or_cancel)

        btns.addWidget(self.btn_update)
        btns.addWidget(self.btn_open_page)
        btns.addStretch()
        btns.addWidget(self.btn_skip)
        btns.addWidget(self.btn_close)
        root.addLayout(btns)

    def _open_release_page(self):
        url = self.release_info.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases"
        QDesktopServices.openUrl(QUrl(url))

    def _start_update(self):
        self.btn_update.setEnabled(False)
        self.btn_skip.setEnabled(False)
        self.btn_close.setText("إلغاء")
        self.progress_bar.setVisible(True)
        self.status_lbl.setVisible(True)

        if self._is_frozen:
            dl_url = self.release_info.get("download_url", "")
            if not dl_url:
                self._on_update_failed("لم يُعثر على حزمة تحديث متوافقة مع جهازك في هذا الإصدار.")
                return
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.status_lbl.setText("جارٍ بدء التنزيل...")
            self._dl_worker = UpdateDownloadWorker(
                dl_url,
                expected_size=int(self.release_info.get("asset_size") or 0),
                parent=self,
            )
            self._dl_worker.progress_changed.connect(self._on_download_progress)
            self._dl_worker.download_ready.connect(self._on_download_ready)
            self._dl_worker.download_failed.connect(self._on_update_failed)
            self._dl_worker.start()
        elif self._has_git:
            self.progress_bar.setRange(0, 0)
            self.status_lbl.setText("جارٍ جلب التحديثات من GitHub...")
            self._git_worker = GitSourceUpdateWorker(self._repo_dir, parent=self)
            self._git_worker.finished_result.connect(self._on_git_finished)
            self._git_worker.start()

    def _on_download_progress(self, downloaded: int, total: int, msg: str):
        if total > 0:
            pct = max(0, min(100, int(round(downloaded * 100.0 / total))))
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(pct)
        else:
            self.progress_bar.setRange(0, 0)
        self.status_lbl.setText(msg)

    def _on_download_ready(self, stage_root: str, temp_root: str):
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.status_lbl.setText("جارٍ تطبيق التحديث وإعادة تشغيل المُطَرِّس...")
        ok, err = apply_update_and_restart(stage_root, temp_root, main_window=self.main_window)
        if not ok:
            shutil.rmtree(temp_root, ignore_errors=True)
            self._on_update_failed(err)

    def _on_git_finished(self, ok: bool, msg: str):
        self.progress_bar.setRange(0, 100)
        if not ok:
            self._on_update_failed(f"تعذّر التحديث:\n{msg}")
            return
        self.progress_bar.setValue(100)
        self.status_lbl.setText("اكتمل التحديث. جارٍ إعادة التشغيل...")
        _save_app_state_before_restart(self.main_window)
        QApplication.processEvents()
        try:
            os.execv(sys.executable, [sys.executable] + sys.argv)
        except Exception as e:
            self._on_update_failed(f"اكتمل جلب التحديثات، أعد تشغيل البرنامج يدويًّا.\n{e}")

    def _on_update_failed(self, err_msg: str):
        self.btn_update.setEnabled(True)
        self.btn_skip.setEnabled(True)
        self.btn_close.setText("إغلاق")
        self.progress_bar.setVisible(False)
        self.status_lbl.setText(err_msg)
        self.status_lbl.setStyleSheet("color: #fca5a5; font-size: 11px;")
        if "أُلغي" not in err_msg:
            QMessageBox.warning(self, "تحديث المُطَرِّس", err_msg)

    def _on_close_or_cancel(self):
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            self._dl_worker.wait(1000)
            return
        self.reject()

    def closeEvent(self, event):
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            self._dl_worker.wait(1000)
        super().closeEvent(event)
