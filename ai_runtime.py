# -*- coding: utf-8 -*-
"""
إدارة تشغيل نماذج الذكاء الاصطناعي في المُطَرِّس:
- اختيار مزوّد التسريع الأنسب تلقائيًّا (DirectML على ويندوز، CoreML على ماك، CUDA/ROCm على لينكس)
  مع رجوع آمن وتلقائي إلى المعالج (CPU) عند عدم الدعم أو حدوث خطأ.
- تفريغ النماذج الخاملة تلقائيًّا من الذاكرة لتخفيف استهلاك الرام على الأجهزة المتوسطة وذات 8GB.
"""

import gc
import json
import os
import sys
import threading
import time

PERF_CONFIG_PATH = os.path.expanduser("~/.config/Mutarris/perf_config.json")
_DEFAULT_CFG = {
    "gpu_mode": "auto",          # "auto" | "cpu"
    "auto_unload_models": True,
    "idle_unload_sec": 120,
}

_LOCK = threading.RLock()
_HOLDERS = {}  # id(holder) -> (holder, last_used_ts)
_LAST_PROVIDER_BY_KEY = {}


def load_perf_config() -> dict:
    cfg = dict(_DEFAULT_CFG)
    try:
        if os.path.exists(PERF_CONFIG_PATH):
            with open(PERF_CONFIG_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                gm = str(raw.get("gpu_mode", cfg["gpu_mode"]) or "auto").strip().lower()
                cfg["gpu_mode"] = "cpu" if gm == "cpu" else "auto"
                if "auto_unload_models" in raw:
                    cfg["auto_unload_models"] = bool(raw["auto_unload_models"])
                if "idle_unload_sec" in raw:
                    try:
                        cfg["idle_unload_sec"] = max(30, min(1800, int(raw["idle_unload_sec"])))
                    except Exception:
                        pass
    except Exception:
        pass
    return cfg


def save_perf_config(cfg: dict) -> None:
    merged = load_perf_config()
    if isinstance(cfg, dict):
        if "gpu_mode" in cfg:
            merged["gpu_mode"] = "cpu" if str(cfg["gpu_mode"]).strip().lower() == "cpu" else "auto"
        if "auto_unload_models" in cfg:
            merged["auto_unload_models"] = bool(cfg["auto_unload_models"])
        if "idle_unload_sec" in cfg:
            try:
                merged["idle_unload_sec"] = max(30, min(1800, int(cfg["idle_unload_sec"])))
            except Exception:
                pass
    try:
        os.makedirs(os.path.dirname(PERF_CONFIG_PATH), exist_ok=True)
        tmp = PERF_CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
        os.replace(tmp, PERF_CONFIG_PATH)
    except Exception:
        pass


def get_gpu_mode() -> str:
    return load_perf_config().get("gpu_mode", "auto")


def set_gpu_mode(mode: str) -> None:
    norm = "cpu" if str(mode or "auto").strip().lower() == "cpu" else "auto"
    save_perf_config({"gpu_mode": norm})
    reload_all_holders_on_mode_change()


def is_auto_unload_enabled() -> bool:
    return bool(load_perf_config().get("auto_unload_models", True))


def get_preferred_providers(allow_gpu: bool = True) -> list:
    """تحديد قائمة مزوّدي ONNX Runtime المفضّلين حسب النظام وإعداد المستخدم."""
    try:
        import onnxruntime as ort
        avail = set(ort.get_available_providers() or [])
    except Exception:
        return ["CPUExecutionProvider"]

    if allow_gpu and get_gpu_mode() != "cpu":
        if sys.platform == "win32" and "DmlExecutionProvider" in avail:
            return ["DmlExecutionProvider", "CPUExecutionProvider"]
        if sys.platform == "darwin" and "CoreMLExecutionProvider" in avail:
            return ["CoreMLExecutionProvider", "CPUExecutionProvider"]
        if sys.platform.startswith("linux"):
            if "CUDAExecutionProvider" in avail:
                return ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if "ROCMExecutionProvider" in avail:
                return ["ROCMExecutionProvider", "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]


def _provider_label(provider_name: str) -> str:
    p = str(provider_name or "")
    if p == "DmlExecutionProvider":
        return "كرت الشاشة (DirectML)"
    if p == "CoreMLExecutionProvider":
        return "شريحة Apple (CoreML)"
    if p == "CUDAExecutionProvider":
        return "كرت الشاشة (CUDA)"
    if p == "ROCMExecutionProvider":
        return "كرت الشاشة (ROCm)"
    return "المعالج (CPU)"


def get_acceleration_status_label() -> str:
    """إرجاع وصف عربي موجز لمزوّد التسريع الفعلي أو المتاح حاليًّا."""
    with _LOCK:
        for prov in _LAST_PROVIDER_BY_KEY.values():
            if prov and prov != "CPUExecutionProvider":
                return _provider_label(prov)
    provs = get_preferred_providers(allow_gpu=True)
    return _provider_label(provs[0] if provs else "CPUExecutionProvider")


def create_onnx_session(model_path: str, sess_options=None, allow_gpu: bool = True, threads: int = 4, tag: str = ""):
    """
    إنشاء جلسة ONNX Runtime مع تفعيل تسريع كرت الشاشة عند التوفّر والرجوع الآمن للمعالج.
    يعيد: (session, active_provider_name)
    """
    import onnxruntime as ort

    providers = get_preferred_providers(allow_gpu=allow_gpu)
    opts = sess_options
    if opts is None:
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, int(threads or 4))
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

    wants_dml = "DmlExecutionProvider" in providers
    if wants_dml:
        try:
            opts.enable_mem_pattern = False
            opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        except Exception:
            pass

    try:
        sess = ort.InferenceSession(model_path, sess_options=opts, providers=providers)
        active = "CPUExecutionProvider"
        try:
            used = sess.get_providers() or []
            if used:
                active = str(used[0])
        except Exception:
            active = providers[0]
        if tag:
            with _LOCK:
                _LAST_PROVIDER_BY_KEY[tag] = active
        return sess, active
    except Exception:
        if providers == ["CPUExecutionProvider"]:
            raise
        cpu_opts = ort.SessionOptions()
        cpu_opts.intra_op_num_threads = max(1, int(threads or 4))
        cpu_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess = ort.InferenceSession(model_path, sess_options=cpu_opts, providers=["CPUExecutionProvider"])
        if tag:
            with _LOCK:
                _LAST_PROVIDER_BY_KEY[tag] = "CPUExecutionProvider"
        return sess, "CPUExecutionProvider"


def register_model_holder(holder) -> None:
    if holder is None:
        return
    with _LOCK:
        _HOLDERS[id(holder)] = (holder, time.monotonic())


def touch_model_holder(holder) -> None:
    if holder is None:
        return
    with _LOCK:
        _HOLDERS[id(holder)] = (holder, time.monotonic())


def unload_idle_models(force: bool = False) -> int:
    """
    تفريغ النماذج الخاملة من الذاكرة (أو جميعها عند force=True).
    يعيد عدد النماذج التي فُرّغت فعليًّا.
    """
    cfg = load_perf_config()
    if not force and not cfg.get("auto_unload_models", True):
        return 0
    idle_limit = float(cfg.get("idle_unload_sec", 120))
    now = time.monotonic()
    targets = []
    with _LOCK:
        for hid, (holder, last_ts) in list(_HOLDERS.items()):
            if force or (now - last_ts) >= idle_limit:
                targets.append((hid, holder))
    unloaded = 0
    for hid, holder in targets:
        try:
            if hasattr(holder, "is_loaded") and not holder.is_loaded():
                continue
            if hasattr(holder, "release_model"):
                if holder.release_model():
                    unloaded += 1
        except Exception:
            pass
    if unloaded > 0 or force:
        gc.collect()
    return unloaded


def reload_all_holders_on_mode_change() -> None:
    """تفريغ الجلسات الحالية بعد تغيير وضع التسريع ليُعاد تحميلها تلقائيًّا بالمزوّد الجديد."""
    with _LOCK:
        _LAST_PROVIDER_BY_KEY.clear()
        holders = [h for h, _ in _HOLDERS.values()]
    for holder in holders:
        try:
            if hasattr(holder, "release_model"):
                holder.release_model()
        except Exception:
            pass
    gc.collect()
