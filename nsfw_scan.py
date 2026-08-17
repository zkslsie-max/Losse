# ====================== فحص الصور/الملصقات الإباحية (خفيف — Termux) ======================
import os
import tempfile
import threading

try:
    import requests
except Exception:
    requests = None

_warned = False
_backend_note = None

def _get_api_key():
    try:
        from config import NSFW_API_KEY
        k = (NSFW_API_KEY or "").strip()
        if k:
            return k
    except Exception:
        pass
    return (os.environ.get("NSFW_API_KEY") or os.environ.get("HF_TOKEN") or "").strip()


def _scan_huggingface(path: str, token: str, threshold: float = 0.55):
    """
    Hugging Face Inference — مجاني بمفتاح hf_...
    موديل: Falconsai/nsfw_image_detection
    """
    if not requests:
        return False, "no_requests"
    urls = [
        "https://router.huggingface.co/hf-inference/models/Falconsai/nsfw_image_detection",
        "https://router.huggingface.co/hf-inference/models/AdamCodd/vit-base-nsfw-detector",
    ]
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/octet-stream",
    }
    try:
        with open(path, "rb") as f:
            data = f.read()
        r = None
        last_err = ""
        for url in urls:
            r = requests.post(url, headers=headers, data=data, timeout=90)
            if r.status_code == 503:
                import time
                time.sleep(4)
                r = requests.post(url, headers=headers, data=data, timeout=90)
            if r.status_code == 200:
                break
            last_err = f"hf_http_{r.status_code}:{r.text[:100]}"
            if r.status_code in (401, 403):
                return False, last_err
        if r is None or r.status_code != 200:
            return False, last_err or "hf_fail"
        out = r.json()
        # [{"label":"nsfw","score":0.9},{"label":"normal","score":0.1}]
        if isinstance(out, dict) and "error" in out:
            return False, f"hf_err:{out.get('error')}"
        items = out if isinstance(out, list) else []
        if items and isinstance(items[0], list):
            items = items[0]
        nsfw_score = 0.0
        for it in items:
            if not isinstance(it, dict):
                continue
            label = str(it.get("label") or "").lower()
            score = float(it.get("score") or 0)
            if label in ("nsfw", "porn", "hentai", "sexy", "nude", "nudity", "unsafe"):
                nsfw_score = max(nsfw_score, score)
            if any(x in label for x in ("nsfw", "porn", "nude", "sexy", "unsafe", "explicit")):
                nsfw_score = max(nsfw_score, score)
        if nsfw_score >= threshold:
            return True, f"hf:{nsfw_score:.2f}"
        return False, f"clean:{nsfw_score:.2f}"
    except Exception as e:
        return False, f"hf_exc:{e}"


def _scan_deepai(path: str, api_key: str, threshold: float = 0.70):
    if not requests:
        return False, "no_requests"
    try:
        with open(path, "rb") as f:
            r = requests.post(
                "https://api.deepai.org/api/nsfw-detector",
                files={"image": f},
                headers={"api-key": api_key},
                timeout=45,
            )
        if r.status_code == 402:
            return False, "deepai_pro_only"
        if r.status_code != 200:
            return False, f"deepai_http_{r.status_code}"
        data = r.json() if r.content else {}
        out = data.get("output") or data
        score = None
        if isinstance(out, dict):
            score = out.get("nsfw_score")
        if score is None:
            return False, "deepai_parse"
        score = float(score)
        if score >= threshold:
            return True, f"deepai:{score:.2f}"
        return False, f"clean:{score:.2f}"
    except Exception as e:
        return False, f"deepai_err:{e}"


def _scan_nudenet(path: str, threshold: float = 0.45):
    try:
        from nudenet import NudeDetector
        det = NudeDetector()
        results = det.detect(path) or []
        hits = []
        for r in results:
            if not isinstance(r, dict):
                continue
            cls = str(r.get("class") or "").upper()
            score = float(r.get("score") or 0)
            if score >= threshold and any(x in cls for x in ("GENITAL", "BREAST", "BUTTOCK", "ANUS", "EXPOSED", "NUDITY")):
                hits.append(f"{cls}:{score:.2f}")
        if hits:
            return True, ",".join(hits[:4])
        return False, "clean_nudenet"
    except Exception as e:
        return False, f"nudenet:{e}"


def is_nsfw_file(path: str, threshold: float = 0.55):
    global _warned, _backend_note
    key = _get_api_key()

    # 1) مفتاح HuggingFace (hf_...)
    if key.startswith("hf_"):
        bad, info = _scan_huggingface(path, key, threshold=threshold)
        if info == "hf_loading":
            # إعادة محاولة بسيطة
            import time
            time.sleep(3)
            bad, info = _scan_huggingface(path, key, threshold=threshold)
        return bad, info

    # 2) تجربة HuggingFace حتى لو المفتاح بدون بادئة (بعض التوكنات)
    if key and not key.count("-") == 4:  # مش UUID شكل DeepAI
        bad, info = _scan_huggingface(path, key, threshold=threshold)
        if not str(info).startswith("hf_http_401") and not str(info).startswith("hf_http_403"):
            if info != "hf_loading":
                return bad, info

    # 3) DeepAI (غالباً Pro الآن)
    if key:
        bad, info = _scan_deepai(path, key)
        if info == "deepai_pro_only":
            if not _warned:
                _warned = True
                print(
                    "DeepAI صار مدفوع (Pro).\n"
                    "خذ مفتاح مجاني من Hugging Face:\n"
                    "1) https://huggingface.co/settings/tokens\n"
                    "2) New token (Read)\n"
                    "3) حطه في config.py:\n"
                    '   NSFW_API_KEY = "hf_xxxxxxx"'
                )
            return False, "need_hf_token"
        if not str(info).startswith("deepai_"):
            return bad, info

    # 4) NudeNet لو موجود
    bad, info = _scan_nudenet(path, threshold=0.45)
    if not str(info).startswith("nudenet:"):
        return bad, info

    if not _warned:
        _warned = True
        print(
            "NSFW: لا يوجد باكند شغال.\n"
            "على Termux استخدم Hugging Face مجاناً:\n"
            "NSFW_API_KEY = \"hf_...\" من https://huggingface.co/settings/tokens"
        )
    return False, "no_backend"


def download_and_scan_telegram_file(bot, file_id: str):
    path = None
    try:
        f = bot.get_file(file_id)
        if not f or not getattr(f, "file_path", None):
            return False, "no_file_path"
        ext = os.path.splitext(f.file_path)[1] or ".jpg"
        if ext.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"):
            ext = ".jpg"
        fd, path = tempfile.mkstemp(suffix=ext)
        os.close(fd)
        data = bot.download_file(f.file_path)
        if not data:
            return False, "empty_download"
        with open(path, "wb") as out:
            out.write(data)
        if os.path.getsize(path) < 40:
            return False, "too_small"
        return is_nsfw_file(path)
    except Exception as e:
        print(f"nsfw download/scan: {e}")
        return False, f"dl:{e}"
    finally:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass


def status():
    k = _get_api_key()
    if k.startswith("hf_"):
        return "huggingface"
    if k:
        return "key_set"
    return "no_key"
