# ====================== إجراءات الكتم/الحظر/التقييد عبر Telethon ======================
import asyncio
import time
import threading
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.functions.channels import EditBannedRequest
from telethon.tl.types import ChatBannedRights

from config import BOT_TOKEN, API_ID, API_HASH, SESSION_STRING

_loop = None
_thread = None
_bot_client = None
_user_client = None
_ready = False
_error = None

# حقوق: True = ممنوع
def _mute_rights(until_date=None):
    return ChatBannedRights(
        until_date=until_date,
        send_messages=True,
        send_media=True,
        send_stickers=True,
        send_gifs=True,
        send_games=True,
        send_inline=True,
        send_polls=True,
        change_info=True,
        invite_users=True,
        pin_messages=True,
    )

def _ban_rights():
    return ChatBannedRights(
        until_date=None,
        view_messages=True,
        send_messages=True,
        send_media=True,
        send_stickers=True,
        send_gifs=True,
        send_games=True,
        send_inline=True,
        embed_links=True,
        send_polls=True,
        change_info=True,
        invite_users=True,
        pin_messages=True,
    )

def _unban_rights():
    # كل شيء مسموح (False = غير محظور)
    return ChatBannedRights(
        until_date=None,
        view_messages=False,
        send_messages=False,
        send_media=False,
        send_stickers=False,
        send_gifs=False,
        send_games=False,
        send_inline=False,
        embed_links=False,
        send_polls=False,
        change_info=False,
        invite_users=False,
        pin_messages=False,
    )


def _ensure_loop():
    global _loop, _thread
    if _loop and _loop.is_running():
        return _loop
    _loop = asyncio.new_event_loop()

    def _run():
        asyncio.set_event_loop(_loop)
        _loop.run_forever()

    _thread = threading.Thread(target=_run, daemon=True)
    _thread.start()
    return _loop


def run_async(coro, timeout=60):
    loop = _ensure_loop()
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    return fut.result(timeout=timeout)


async def _get_client():
    """يفضّل سيشن اليوزر، وإلا بوت Telethon"""
    global _bot_client, _user_client, _ready, _error
    # User session
    if SESSION_STRING and str(SESSION_STRING).strip():
        if _user_client is None:
            try:
                _user_client = TelegramClient(
                    StringSession(str(SESSION_STRING).strip()),
                    int(API_ID),
                    str(API_HASH),
                )
                await _user_client.connect()
                if await _user_client.is_user_authorized():
                    _ready = True
                    _error = None
                    return _user_client
                _error = "سيشن غير مصرح (Telethon)"
            except Exception as e:
                _error = str(e)
                _user_client = None
        else:
            return _user_client

    # Bot client
    if _bot_client is None:
        _bot_client = TelegramClient("tg_actions_bot", int(API_ID), str(API_HASH))
        await _bot_client.start(bot_token=BOT_TOKEN)
        _ready = True
        _error = None
    return _bot_client


async def _edit_banned(chat_id, user_id, rights):
    client = await _get_client()
    await client(EditBannedRequest(
        channel=int(chat_id),
        participant=int(user_id),
        banned_rights=rights,
    ))


def mute_member(chat_id, user_id, minutes=0):
    until = int(time.time()) + int(minutes) * 60 if minutes and int(minutes) > 0 else None
    run_async(_edit_banned(chat_id, user_id, _mute_rights(until)))


def unmute_member(chat_id, user_id):
    run_async(_edit_banned(chat_id, user_id, _unban_rights()))


def restrict_member(chat_id, user_id):
    run_async(_edit_banned(chat_id, user_id, _mute_rights(None)))


def unrestrict_member(chat_id, user_id):
    run_async(_edit_banned(chat_id, user_id, _unban_rights()))


def ban_member(chat_id, user_id):
    run_async(_edit_banned(chat_id, user_id, _ban_rights()))


def unban_member(chat_id, user_id):
    run_async(_edit_banned(chat_id, user_id, _unban_rights()))


def global_mute_member(user_id, chat_ids):
    """كتم في كل القروبات المعطاة"""
    errors = []
    for cid in chat_ids:
        try:
            mute_member(cid, user_id, 0)
        except Exception as e:
            errors.append(f"{cid}:{e}")
    return errors


def start_tg_actions_background():
    """تشغيل مسبق للعميل"""
    def _init():
        try:
            run_async(_get_client(), timeout=30)
            print("Telethon actions client ready")
        except Exception as e:
            print(f"Telethon actions init: {e}")
    threading.Thread(target=_init, daemon=True).start()



async def _iter_members(chat_id):
    client = await _get_client()
    out = []
    seen = set()
    async for u in client.iter_participants(int(chat_id)):
        if not u or getattr(u, "bot", False):
            continue
        if u.id in seen:
            continue
        seen.add(u.id)
        out.append({
            "id": u.id,
            "username": u.username,
            "name": ((u.first_name or "") + (" " + (u.last_name or "")).rstrip()).strip() or str(u.id),
        })
    return out


def get_all_members(chat_id):
    """قائمة أعضاء عبر Telethon"""
    return run_async(_iter_members(chat_id), timeout=300)


async def _iter_banned(chat_id):
    from telethon.tl.types import ChannelParticipantsKicked
    client = await _get_client()
    ids = []
    async for u in client.iter_participants(int(chat_id), filter=ChannelParticipantsKicked):
        if u and not getattr(u, "bot", False):
            ids.append(u.id)
    return ids


def get_banned_ids(chat_id):
    return run_async(_iter_banned(chat_id), timeout=180)



async def _broadcast(user_ids, text=None, from_chat=None, msg_id=None, file=None, caption=None):
    client = await _get_client()
    ok = fail = 0
    for uid in user_ids:
        try:
            if from_chat is not None and msg_id is not None:
                await client.forward_messages(int(uid), msg_id, int(from_chat))
            elif file:
                await client.send_file(int(uid), file, caption=caption or "")
            elif text:
                await client.send_message(int(uid), text)
            else:
                fail += 1
                continue
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.07)
    return ok, fail


def broadcast_message(user_ids, text=None, from_chat=None, msg_id=None):
    """إذاعة عبر Telethon — ترجع (نجاح، فشل)"""
    return run_async(
        _broadcast(list(user_ids), text=text, from_chat=from_chat, msg_id=msg_id),
        timeout=max(120, len(list(user_ids)) * 2),
    )


def resolve_username(username: str):
    """حل يوزر عبر Telethon — يرجع dict أو None"""
    username = (username or "").lstrip("@").strip()
    if not username:
        return None

    async def _resolve():
        client = await _get_client()
        from telethon.tl.functions.contacts import ResolveUsernameRequest
        try:
            res = await client(ResolveUsernameRequest(username))
        except Exception:
            # محاولة get_entity
            ent = await client.get_entity(username)
            return {
                "id": ent.id,
                "username": getattr(ent, "username", username),
                "first_name": getattr(ent, "first_name", None) or getattr(ent, "title", username),
            }
        users = getattr(res, "users", None) or []
        if users:
            u = users[0]
            return {
                "id": u.id,
                "username": getattr(u, "username", username),
                "first_name": getattr(u, "first_name", None) or username,
            }
        chats = getattr(res, "chats", None) or []
        if chats:
            c = chats[0]
            return {
                "id": c.id,
                "username": getattr(c, "username", username),
                "first_name": getattr(c, "title", username),
            }
        return None

    try:
        return run_async(_resolve(), timeout=20)
    except Exception as e:
        print(f"resolve_username: {e}")
        return None
