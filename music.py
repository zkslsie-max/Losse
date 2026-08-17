# ====================== ميوزك الكول ======================
import os
import re
import asyncio
import tempfile
import threading
from typing import Optional

from config import API_ID, API_HASH, SESSION_STRING

# حالة التشغيل لكل قروب
# chat_id -> {queue, current, paused, panel_msg_id, requester}
music_state = {}
_loop = None
_thread = None
user_app = None
pytgcalls = None
MUSIC_READY = False
MUSIC_ERROR = None


def _ensure_loop():
    global _loop, _thread
    if _loop and _loop.is_running():
        return _loop

    def runner():
        global _loop
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
        _loop.run_forever()

    _thread = threading.Thread(target=runner, daemon=True)
    _thread.start()
    # انتظر شوي
    import time
    for _ in range(50):
        if _loop and _loop.is_running():
            break
        time.sleep(0.05)
    return _loop


def run_async(coro, timeout=120):
    loop = _ensure_loop()
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    return fut.result(timeout=timeout)


async def init_music_client():
    """يشغّل pyrogram دائماً، و pytgcalls إذا متوفر"""
    global user_app, pytgcalls, MUSIC_READY, MUSIC_ERROR
    try:
        from pyrogram import Client

        if not SESSION_STRING or not str(SESSION_STRING).strip():
            raise RuntimeError("SESSION_STRING فاضي في config.py")

        sess = str(SESSION_STRING).strip().strip('"').strip("'")
        user_app = Client(
            "music_user",
            api_id=int(API_ID),
            api_hash=str(API_HASH),
            session_string=sess,
            in_memory=True,
        )
        await user_app.start()
        me = await user_app.get_me()
        print(f"Pyrogram user client started: {me.id} @{getattr(me, 'username', None)}")

        # ميوزك اختياري
        try:
            from pytgcalls import PyTgCalls
            pytgcalls = PyTgCalls(user_app)
            await pytgcalls.start()
            MUSIC_READY = True
            MUSIC_ERROR = None
            print("Music (pytgcalls) started")
        except Exception as me_err:
            MUSIC_READY = False
            MUSIC_ERROR = f"pytgcalls غير متوفر: {me_err}"
            print(f"Music init error: {me_err}")
            # السيشن يبقى شغال للمنشن
        return True
    except Exception as e:
        MUSIC_READY = False
        err = str(e)
        if "unpack requires a buffer" in err:
            err = (
                "سيشن غير صالح لـ Pyrogram (unpack buffer). "
                "لازم تولّد SESSION_STRING من Pyrogram مو Telethon، وتلصقه كامل بدون قص."
            )
        MUSIC_ERROR = err
        print(f"Music/User client init error: {err}")
        user_app = None
        return False


def start_music_background():
    """تشغيل عميل الميوزك في خيط خلفي"""
    try:
        run_async(init_music_client(), timeout=60)
    except Exception as e:
        global MUSIC_ERROR, MUSIC_READY
        MUSIC_READY = False
        MUSIC_ERROR = str(e)
        print(f"Music start error: {e}")



def _fast_ytdlp_opts(outtmpl: str) -> dict:
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio[acodec=opus]/bestaudio/best",
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": 4,
        "http_chunk_size": 1048576,
        "geo_bypass": True,
        "extractor_args": {
            "youtube": {
                # ios/tv غالباً أقل حظراً من web على السيرفرات
                "player_client": ["ios", "tv", "android", "web"],
            }
        },
        "skip_download": False,
    }
    return opts


def download_audio_fast(query: str, prefix: str = "yt"):
    """بحث + تحميل سريع مع كاش بسيط"""
    import yt_dlp
    import hashlib

    out_dir = os.path.join(tempfile.gettempdir(), "bot_music_cache")
    os.makedirs(out_dir, exist_ok=True)

    # كاش بالاسم
    key = hashlib.md5(query.strip().lower().encode("utf-8")).hexdigest()[:16]
    for ext in ("m4a", "webm", "opus", "mp3", "ogg"):
        cached = os.path.join(out_dir, f"{prefix}_{key}.{ext}")
        if os.path.exists(cached) and os.path.getsize(cached) > 1000:
            # مدة/عنوان من ملف جانبي
            meta = os.path.join(out_dir, f"{prefix}_{key}.txt")
            title, duration = query[:80], 0
            if os.path.exists(meta):
                try:
                    with open(meta, "r", encoding="utf-8") as f:
                        lines = f.read().splitlines()
                        title = lines[0][:80] if lines else title
                        duration = int(lines[1]) if len(lines) > 1 else 0
                except Exception:
                    pass
            return cached, title, duration

    outtmpl = os.path.join(out_dir, f"{prefix}_{key}.%(ext)s")
    opts = _fast_ytdlp_opts(outtmpl)
    # بحث أولاً بدون تحميل كامل للميتا الثقيلة
    search_opts = dict(opts)
    search_opts.update({
        "default_search": "ytsearch1",
        "extract_flat": False,
    })

    with yt_dlp.YoutubeDL(search_opts) as ydl:
        # لو رابط مباشر
        q = query.strip()
        if not (q.startswith("http://") or q.startswith("https://")):
            q = f"ytsearch1:{q}"
        info = ydl.extract_info(q, download=True)
        if info and "entries" in info:
            info = info["entries"][0]
        if not info:
            raise RuntimeError("ما لقيت نتيجة")
        title = (info.get("title") or query)[:80]
        duration = int(info.get("duration") or 0)
        path = ydl.prepare_filename(info)
        if not os.path.exists(path):
            base = os.path.join(out_dir, f"{prefix}_{key}")
            for ext in ("m4a", "webm", "opus", "mp3", "ogg"):
                p = base + "." + ext
                if os.path.exists(p):
                    path = p
                    break
        if not os.path.exists(path):
            # اسم من id
            vid = info.get("id")
            if vid:
                for ext in ("m4a", "webm", "opus", "mp3", "ogg"):
                    p = os.path.join(out_dir, f"{prefix}_{key}.{ext}")
                    if os.path.exists(p):
                        path = p
                        break
        if not path or not os.path.exists(path):
            raise RuntimeError("الملف ما نزل")
        try:
            with open(os.path.join(out_dir, f"{prefix}_{key}.txt"), "w", encoding="utf-8") as f:
                f.write(f"{title}\n{duration}\n")
        except Exception:
            pass
        return path, title, duration


def download_audio(query: str):
    """تحميل سريع عبر الكاش + فورمات خفيفة"""
    path, title, duration = download_audio_fast(query, prefix="m")
    return path, title, int(duration or 0)


def format_time(seconds: int) -> str:
    seconds = int(seconds or 0)
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


async def _play_file(chat_id: int, file_path: str):
    from pytgcalls.types import MediaStream
    await pytgcalls.play(chat_id, MediaStream(file_path))


async def _pause(chat_id: int):
    await pytgcalls.pause(chat_id)


async def _resume(chat_id: int):
    await pytgcalls.resume(chat_id)


async def _stop(chat_id: int):
    try:
        await pytgcalls.leave_call(chat_id)
    except Exception:
        try:
            await pytgcalls.stop(chat_id)
        except Exception:
            pass


def play_query(chat_id: int, query: str, requester_name: str):
    """يحمّل ويشغّل — يرجع dict معلومات أو يرفع Exception"""
    if not MUSIC_READY:
        raise RuntimeError(MUSIC_ERROR or "عميل الميوزك غير جاهز")

    path, title, duration = download_audio(query)
    st = music_state.setdefault(chat_id, {
        "queue": [],
        "current": None,
        "paused": False,
        "panel_msg_id": None,
    })

    item = {
        "path": path,
        "title": title,
        "duration": duration,
        "by": requester_name,
    }

    if st.get("current"):
        st["queue"].append(item)
        return {"queued": True, "title": title, "position": len(st["queue"])}

    st["current"] = item
    st["paused"] = False
    run_async(_play_file(chat_id, path), timeout=60)
    return {
        "queued": False,
        "title": title,
        "duration": duration,
        "by": requester_name,
        "path": path,
    }


def pause_chat(chat_id: int):
    run_async(_pause(chat_id), timeout=30)
    if chat_id in music_state:
        music_state[chat_id]["paused"] = True


def resume_chat(chat_id: int):
    run_async(_resume(chat_id), timeout=30)
    if chat_id in music_state:
        music_state[chat_id]["paused"] = False


def stop_chat(chat_id: int):
    run_async(_stop(chat_id), timeout=30)
    st = music_state.get(chat_id)
    if st:
        # تنظيف ملفات
        cur = st.get("current")
        if cur and cur.get("path") and os.path.exists(cur["path"]):
            try:
                os.remove(cur["path"])
            except Exception:
                pass
        for q in st.get("queue", []):
            if q.get("path") and os.path.exists(q["path"]):
                try:
                    os.remove(q["path"])
                except Exception:
                    pass
        music_state[chat_id] = {
            "queue": [],
            "current": None,
            "paused": False,
            "panel_msg_id": None,
        }


def skip_chat(chat_id: int):
    st = music_state.get(chat_id)
    if not st:
        return None
    # احذف الحالي
    cur = st.get("current")
    if cur and cur.get("path") and os.path.exists(cur["path"]):
        try:
            os.remove(cur["path"])
        except Exception:
            pass
    st["current"] = None
    if st["queue"]:
        nxt = st["queue"].pop(0)
        st["current"] = nxt
        st["paused"] = False
        run_async(_play_file(chat_id, nxt["path"]), timeout=60)
        return nxt
    run_async(_stop(chat_id), timeout=30)
    return None


def build_panel_text(chat_id: int) -> str:
    st = music_state.get(chat_id) or {}
    cur = st.get("current")
    if not cur:
        return "• ما في شيء شغّال"
    status = "Paused | متوقف مؤقتاً" if st.get("paused") else "Started | بدأ التشغيل"
    return (
        f"= {status}\n"
        f"= Title » {cur.get('title', '-')}\n"
        f"= Time » {format_time(cur.get('duration', 0))} دقيقة\n"
        f"= By » {cur.get('by', '-')}"
    )


# ====================== جلب كل أعضاء القروب ======================


async def _ensure_user_client():
    """تشغيل عميل pyrogram فقط إذا مو شغال"""
    global user_app
    if user_app is not None:
        try:
            if getattr(user_app, "is_connected", False):
                return user_app
        except Exception:
            pass
        try:
            await user_app.start()
            return user_app
        except Exception:
            user_app = None

    from pyrogram import Client
    from config import API_ID, API_HASH, SESSION_STRING
    if not SESSION_STRING or not API_ID or not API_HASH:
        raise RuntimeError("SESSION_STRING أو API غير موجود في config")
    sess = str(SESSION_STRING).strip().strip('"').strip("'")
    try:
        user_app = Client(
            "music_user",
            api_id=int(API_ID),
            api_hash=str(API_HASH),
            session_string=sess,
            in_memory=True,
        )
        await user_app.start()
    except Exception as e:
        err = str(e)
        if "unpack requires a buffer" in err or "Invalid session" in err.lower():
            raise RuntimeError(
                "السيشن تالف أو مو Pyrogram. شغّل: python3 generate_session.py ثم الصق SESSION_STRING في config.py"
            )
        raise
        raise
    me = await user_app.get_me()
    print(f"User client ready: {me.id} @{me.username}")
    return user_app


async def _fetch_members_detailed(chat_id: int):
    """كل أعضاء القروب كقائمة dict"""
    app = await _ensure_user_client()
    chat_id = int(chat_id)

    # تأكيد الوصول للقروب
    try:
        chat = await app.get_chat(chat_id)
        print(f"@all chat ok: {getattr(chat, 'title', chat_id)}")
    except Exception as e:
        raise RuntimeError(f"السيشن ما يقدر يفتح القروب (خله يدخل القروب): {e}")

    result = []
    seen = set()

    # طريقة 1: get_chat_members
    try:
        async for member in app.get_chat_members(chat_id):
            u = getattr(member, "user", None)
            if not u or getattr(u, "is_bot", False):
                continue
            if u.id in seen:
                continue
            seen.add(u.id)
            result.append({
                "id": u.id,
                "username": u.username,
                "name": ((u.first_name or "") + (" " + (u.last_name or "")).rstrip()).strip() or str(u.id),
            })
    except Exception as e1:
        print(f"get_chat_members failed: {e1}")
        # طريقة 2: iter_chat_members (إصدارات أقدم)
        try:
            async for member in app.iter_chat_members(chat_id):
                u = getattr(member, "user", None)
                if not u or getattr(u, "is_bot", False):
                    continue
                if u.id in seen:
                    continue
                seen.add(u.id)
                result.append({
                    "id": u.id,
                    "username": u.username,
                    "name": ((u.first_name or "") + (" " + (u.last_name or "")).rstrip()).strip() or str(u.id),
                })
        except Exception as e2:
            raise RuntimeError(f"فشل جلب الأعضاء: {e1} | {e2}")

    print(f"@all fetched {len(result)} members")
    if not result:
        raise RuntimeError("السيشن رجع 0 أعضاء — تأكد إنه داخل القروب مو محظور")
    return result


def get_all_chat_members_detailed(chat_id: int):
    return run_async(_fetch_members_detailed(int(chat_id)), timeout=300)


def get_all_chat_members(chat_id: int):
    """توافق قديم: يرجع منشنات نصية"""
    detailed = get_all_chat_members_detailed(chat_id)
    out = []
    for item in detailed:
        if item.get("username"):
            out.append(f"@{item['username']}")
        else:
            uid = item["id"]
            name = (item.get("name") or str(uid)).replace("<", "").replace(">", "")
            out.append(f'<a href="tg://user?id={uid}">{name}</a>')
    return out


async def _fetch_status_ids(chat_id: int, kind: str):
    """kind = banned | restricted"""
    app = await _ensure_user_client()
    chat_id = int(chat_id)
    ids = []
    try:
        from pyrogram.enums import ChatMembersFilter
        filt = ChatMembersFilter.BANNED if kind == "banned" else ChatMembersFilter.RESTRICTED
        async for member in app.get_chat_members(chat_id, filter=filt):
            u = getattr(member, "user", None)
            if u and not getattr(u, "is_bot", False):
                ids.append(u.id)
    except Exception as e:
        print(f"fetch {kind}: {e}")
        raise
    return ids


def get_banned_member_ids(chat_id: int):
    return run_async(_fetch_status_ids(int(chat_id), "banned"), timeout=180)


def get_restricted_member_ids(chat_id: int):
    return run_async(_fetch_status_ids(int(chat_id), "restricted"), timeout=180)
