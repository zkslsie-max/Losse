# ====================== أدوات مساعدة لـ Telethon ======================
import re
from telethon.tl.types import User, ChannelParticipantsAdmins
from telethon.tl.custom import Button
from config import OWNER_ID, RANKS, PROMOTE_COMMANDS


def is_owner(user_id: int) -> bool:
    return int(user_id) == int(OWNER_ID)


def user_name(user) -> str:
    if not user:
        return "مستخدم"
    first = getattr(user, "first_name", None) or ""
    last = getattr(user, "last_name", None) or ""
    name = (first + (" " + last if last else "")).strip()
    return name or getattr(user, "username", None) or str(getattr(user, "id", "?"))


def user_mention(user) -> str:
    if not user:
        return "مستخدم"
    uid = user.id
    name = user_name(user).replace("<", "").replace(">", "")
    return f'<a href="tg://user?id={uid}">{name}</a>'


def mention_html(uid: int, name: str = None) -> str:
    name = (name or str(uid)).replace("<", "").replace(">", "")
    return f'<a href="tg://user?id={uid}">{name}</a>'


async def extract_target(event):
    """هدف من الرد أو المنشن"""
    if event.is_reply:
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            try:
                return await event.client.get_entity(reply.sender_id)
            except Exception:
                pass

    text = event.raw_text or ""
    # text mentions / entities
    if event.message and event.message.entities:
        from telethon.tl.types import MessageEntityMentionName, MessageEntityMention
        for ent in event.message.entities:
            if isinstance(ent, MessageEntityMentionName):
                try:
                    return await event.client.get_entity(ent.user_id)
                except Exception:
                    pass
            if isinstance(ent, MessageEntityMention):
                username = text[ent.offset:ent.offset + ent.length]
                if username.startswith("@"):
                    username = username[1:]
                try:
                    return await event.client.get_entity(username)
                except Exception:
                    pass

    m = re.search(r"@([A-Za-z0-9_]{3,})", text)
    if m:
        try:
            return await event.client.get_entity(m.group(1))
        except Exception:
            pass
    return None


def strip_mentions(text: str) -> str:
    return re.sub(r"@[A-Za-z0-9_]+", "", text or "").strip()


def parse_rank_from_promote_text(text: str):
    """يرجع rank_key من نص رفع/تنزيل"""
    parts = (text or "").split(maxsplit=1)
    if len(parts) < 2:
        return None
    cmd = strip_mentions(parts[1])
    cmd = re.sub(r"\s+", " ", cmd).strip().lower()

    keys_sorted = sorted(PROMOTE_COMMANDS.keys(), key=lambda x: len(x), reverse=True)
    for k in keys_sorted:
        kl = k.lower()
        if cmd == kl or cmd.startswith(kl + " "):
            return PROMOTE_COMMANDS[k]

    if cmd in ["d"] or cmd.startswith("d "):
        return "dev"
    if cmd in ["dev"] or cmd.startswith("dev "):
        return "dev2"
    if cmd in ["my"] or cmd.startswith("my "):
        return "myth_g"
    if cmd in ["m"] or cmd.startswith("m "):
        return "myth"
    if "مالك اساسي" in cmd or "مالك أساسي" in cmd:
        return "owner_m"
    if (cmd == "مالك" or cmd.startswith("مالك ")) and "اساسي" not in cmd and "أساسي" not in cmd:
        return "owner"
    if cmd == "مدير" or cmd.startswith("مدير "):
        return "manager"
    if cmd == "مميز" or cmd.startswith("مميز "):
        return "vip"
    return None  # تسلية


def btn(text: str, data: str = None, url: str = None):
    if url:
        return Button.url(text, url)
    return Button.inline(text, data.encode() if isinstance(data, str) else data)
