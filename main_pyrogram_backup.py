import telebot
from telebot import types
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ChatPermissions, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
import threading
import time
import re
import os
import tempfile
import random
from datetime import datetime

from config import (
    BOT_TOKEN, OWNER_ID, RANKS, PROMOTE_COMMANDS,
    BAN_MIN_LEVEL, MUTE_MIN_LEVEL
)
try:
    import music as music_mod
except Exception as _music_imp_err:
    music_mod = None
    print(f"Music module import warning: {_music_imp_err}")
from database import (
    init_db, get_user_rank, set_user_rank, get_rank_level, get_rank_name,
    get_group_setting, set_group_setting,
    mute_user, unmute_user, is_muted, get_muted_count, clear_muted, cleanup_expired_mutes,

    restrict_user, unrestrict_user, is_restricted, clear_restricted,
    add_custom_reply, get_custom_reply,
    add_command_alias, get_original_command,
    lock_command, unlock_command, get_command_min_level,
    increment_message_count, get_top_interactors, get_user_message_count, clear_chat_interactions,
    save_whisper, get_whisper,
    add_cleanable, get_cleanable, remove_cleanable, clear_cleanable,
    add_bot_user, get_all_bot_users,
    get_users_by_rank, demote_all_by_rank, get_restricted_users,
    ban_user, unban_user, is_banned, get_banned_users, clear_banned,
    add_warning, get_warnings, clear_warnings, check_flood,
    add_excepted, is_excepted, is_repeat_message,
    set_nickname, get_nickname, clear_nickname,
    global_mute_user, global_unmute_user, is_global_muted,
    clear_global_muted, get_global_muted_users,
    get_bank, ensure_bank, add_balance, set_balance, get_balance,
    get_marriages, add_marriage, remove_marriage_slot, remove_marriage_partner,
    track_message, get_tracked_messages, clear_tracked_messages,
    count_groups, count_ranked_users,
    set_custom_rank_name, get_custom_rank_name, clear_custom_rank_name,
    upsert_chat_member, get_chat_members_list, count_chat_members,
    add_banned_word, remove_banned_word, get_banned_words, is_text_banned
)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ألعاب مؤقتة بالذاكرة
rps_games = {}
xo_games = {}
spy_games = {}  # chat_id -> game state

KAT_QUESTIONS = [
    "• وش أكثر شيء تندم عليه؟",
    "• لو عندك فرصة تغير شيء بحياتك وش بتغير؟",
    "• من آخر شخص سويت له بلوك؟",
    "• وش السر اللي ما قلته لأحد؟",
    "• تصف نفسك بكلمة واحدة؟",
    "• متى آخر مرة كذبت؟",
    "• لو تسافر الحين وين تروح؟",
    "• أكثر شخص تثق فيه بالقروب؟",
    "• وش الشيء اللي يضحكك بسرعة؟",
    "• تحب الصراحة ولا المجاملة؟",
    "• لو صار عندك مليون وش أول شيء تسويه؟",
    "• أكثر عادة سيئة فيك؟",
    "• تقدر تعيش بدون جوال يوم كامل؟",
    "• وش أكلك المفضل؟",
    "• لو تختار اسم ثاني لنفسك وش تختار؟",
]


# تفعيل ألوان الأزرار (style) في تيليجرام
_orig_btn_to_dict = InlineKeyboardButton.to_dict

def _btn_to_dict_with_style(self):
    d = _orig_btn_to_dict(self)
    style = getattr(self, "style", None)
    if style:
        d["style"] = style
    return d

InlineKeyboardButton.to_dict = _btn_to_dict_with_style

def btn(text, style=None, **kwargs):
    """زر ملون: primary=أزرق | success=أخضر | danger=أحمر"""
    b = InlineKeyboardButton(text, **kwargs)
    if style:
        b.style = style
    return b

# حالات الانتظار (للردود المخصصة والهمسات وغيرها)
user_states = {}

# ====================== أدوات مساعدة ======================

def is_owner(user_id: int) -> bool:
    return user_id == OWNER_ID

def get_user_name(user) -> str:
    """يرجع الاسم الظاهر (بدون يوزر)"""
    name = user.first_name or ""
    if user.last_name:
        name += f" {user.last_name}"
    return name.strip() or str(user.id)

def get_user_mention(user) -> str:
    """يرجع منشن قابل للضغط بالاسم"""
    name = get_user_name(user)
    return f'<a href="tg://user?id={user.id}">{name}</a>'

def get_admin_title(chat_id: int, user_id: int) -> str:
    """يجيب لقب المشرف من إعدادات القروب"""
    try:
        member = bot.get_chat_member(chat_id, user_id)
        title = getattr(member, "custom_title", None) or ""
        return title.strip()
    except Exception:
        return ""

def set_admin_title(chat_id: int, user_id: int, title: str):
    """
    يضع لقب المشرف في إعدادات القروب.
    الشخص لازم يكون مشرف، والبوت عنده صلاحية إضافة مشرفين.
    """
    try:
        member = bot.get_chat_member(chat_id, user_id)
        if member.status not in ("administrator", "creator"):
            return False, "• الشخص لازم يكون مشرف بالقروب أولاً\nارفعه مشرف بعدين حط اللقب"

        if member.status == "creator":
            return False, "• ما أقدر أعدل لقب مالك القروب"

        # نعيد الترقية بنفس الصلاحيات + اللقب
        bot.promote_chat_member(
            chat_id,
            user_id,
            can_change_info=bool(getattr(member, "can_change_info", False)),
            can_delete_messages=bool(getattr(member, "can_delete_messages", False)),
            can_invite_users=bool(getattr(member, "can_invite_users", False)),
            can_restrict_members=bool(getattr(member, "can_restrict_members", False)),
            can_pin_messages=bool(getattr(member, "can_pin_messages", False)),
            can_promote_members=bool(getattr(member, "can_promote_members", False)),
            can_manage_video_chats=bool(getattr(member, "can_manage_video_chats", False)),
            can_manage_topics=bool(getattr(member, "can_manage_topics", False)),
            is_anonymous=bool(getattr(member, "is_anonymous", False)),
        )
        # custom_title يُمرَّر عبر setChatAdministratorCustomTitle في بعض المكتبات
        try:
            bot.set_chat_administrator_custom_title(chat_id, user_id, title)
        except AttributeError:
            # نسخة قديمة من المكتبة
            bot.promote_chat_member(
                chat_id, user_id,
                can_change_info=bool(getattr(member, "can_change_info", False)),
                can_delete_messages=bool(getattr(member, "can_delete_messages", False)),
                can_invite_users=bool(getattr(member, "can_invite_users", False)),
                can_restrict_members=bool(getattr(member, "can_restrict_members", False)),
                can_pin_messages=bool(getattr(member, "can_pin_messages", False)),
                can_promote_members=bool(getattr(member, "can_promote_members", False)),
                custom_title=title,
            )
        return True, ""
    except Exception as e:
        err = str(e)
        if "CHAT_ADMIN_REQUIRED" in err or "chat_admin_required" in err.lower():
            return False, "مو انا اللي رفعته"
        if "not enough rights" in err.lower() or "RIGHT_FORBIDDEN" in err:
            return False, "• البوت ما عنده صلاحية تعديل المشرفين\nخله أدمن مع صلاحية إضافة مشرفين"
        if "user is not an administrator" in err.lower():
            return False, "• الشخص لازم يكون مشرف بالقروب أولاً"
        return False, "مو انا اللي رفعته"

def display_rank_name(user_id: int, chat_id: int) -> str:
    """اسم الرتبة مع التعديل المخصص إن وجد"""
    rank_key = get_user_rank(user_id, chat_id)
    custom = get_custom_rank_name(user_id, chat_id)
    if custom:
        if rank_key == "dev2":
            return f"{custom}²🎖"
        return f"{custom}🎖"
    return get_rank_name(rank_key)

def full_chat_permissions():

    """صلاحيات كاملة لفك التقييد/الكتم"""
    try:
        return ChatPermissions(
            can_send_messages=True,
            can_send_audios=True,
            can_send_documents=True,
            can_send_photos=True,
            can_send_videos=True,
            can_send_video_notes=True,
            can_send_voice_notes=True,
            can_send_polls=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
            can_change_info=False,
            can_invite_users=True,
            can_pin_messages=False,
            can_manage_topics=False,
        )
    except TypeError:
        return ChatPermissions(
            can_send_messages=True,
            can_send_media_messages=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
        )

def can_manage(actor_id: int, target_id: int, chat_id: int) -> bool:

    """هل يقدر الفاعل يعدل على الهدف؟"""
    if is_owner(actor_id):
        return True
    actor_level = get_rank_level(get_user_rank(actor_id, chat_id))
    target_level = get_rank_level(get_user_rank(target_id, chat_id))
    return actor_level > target_level

def check_command_permission(user_id: int, chat_id: int, command: str, min_default: int = 1) -> bool:
    """يتحقق من صلاحية استخدام الأمر"""
    if is_owner(user_id):
        return True
    user_level = get_rank_level(get_user_rank(user_id, chat_id))
    locked_level = get_command_min_level(chat_id, command)
    required = max(min_default, locked_level)
    return user_level >= required

def reply_no_permission(message, required_rank_name: str):
    bot.reply_to(message, f"• هذا الامر يخص ↤ ｢ {required_rank_name} ｣")

def extract_target(message):
    """يستخرج المستخدم المستهدف من الرد أو المنشن"""
    if message.reply_to_message:
        return message.reply_to_message.from_user

    if message.entities and message.text:
        for ent in message.entities:
            if ent.type == "text_mention" and ent.user:
                return ent.user
            if ent.type == "mention":
                username = message.text[ent.offset:ent.offset + ent.length]
                # نشيل @ 
                if username.startswith("@"):
                    username = username[1:]
                try:
                    chat = bot.get_chat(f"@{username}")
                    # نحول لشكل يشبه User
                    class FakeUser:
                        pass
                    u = FakeUser()
                    u.id = chat.id
                    u.username = getattr(chat, "username", username)
                    u.first_name = getattr(chat, "first_name", None) or getattr(chat, "title", username)
                    u.last_name = getattr(chat, "last_name", None)
                    u.is_bot = getattr(chat, "type", "") == "private" and False
                    return u
                except Exception:
                    pass
    return None

# ====================== معالجة الرسائل العامة ======================

@bot.message_handler(func=lambda m: True, content_types=['text', 'photo', 'video', 'document',
                                                         'audio', 'voice', 'sticker', 'animation',
                                                         'video_note', 'location', 'contact',
                                                         'video_chat_started', 'video_chat_ended',
                                                         'video_chat_participants_invited',
                                                         'video_chat_scheduled'])
def handle_all(message):
    try:
        chat_id = message.chat.id
        user_id = message.from_user.id if message.from_user else 0
        text = (message.text or message.caption or "").strip()

        # --- أحداث المحادثة المرئية (رد على رسالة الخدمة) ---
        if message.content_type == "video_chat_started":
            name = get_user_mention(message.from_user) if message.from_user else "شخص"
            try:
                bot.reply_to(message, f"• بدأت المحادثه المرئيه بواسطة ↤︎「 {name} 」")
            except Exception:
                pass
            return
        if message.content_type == "video_chat_ended":
            try:
                bot.reply_to(message, "• المحادثة المرئية انتهت")
            except Exception:
                pass
            return
        if message.content_type == "video_chat_participants_invited":
            try:
                inviter = get_user_mention(message.from_user) if message.from_user else "شخص"
                invited = getattr(message, "video_chat_participants_invited", None)
                users = getattr(invited, "users", None) if invited else None
                if users:
                    for u in users:
                        bot.reply_to(
                            message,
                            f"• المستخدم ذا ↤︎「 {inviter} 」\n"
                            f"• قام بدعوة ↤︎ 「 {get_user_mention(u)} 」للمكالمة"
                        )
                else:
                    bot.reply_to(message, f"• المستخدم ذا ↤︎「 {inviter} 」\n• قام بدعوة شخص للمكالمة")
            except Exception:
                pass
            return

        # ====================== حالات الانتظار أولاً ======================
        if user_id in user_states:
            state = user_states[user_id].get("state")

            # إلغاء أي عملية جارية
            if text and text.strip() in ["الغاء", "إلغاء", "الغاء العملية", "إلغاء العملية"]:
                del user_states[user_id]
                bot.reply_to(message, "• تم الغاء الاضافه")
                return

            if state == "edit_rank_name" and text:
                st = user_states[user_id]
                tid = st["target_id"]
                cname = text.strip()[:40]
                set_custom_rank_name(tid, st["chat_id"], cname)
                rk = get_user_rank(tid, st["chat_id"])
                if rk == "dev2":
                    shown = f"{cname}²🎖"
                else:
                    shown = f"{cname}🎖"
                bot.reply_to(message, f"• تم تعديل الرتبة إلى ↤ {shown}")
                del user_states[user_id]
                return


            if state == "bank_name" and text:
                ensure_bank(user_id, chat_id, text.strip()[:40])
                bot.reply_to(message, f"• تم فتح حسابك البنكي: {text.strip()[:40]}\n• رصيدك: 0")
                del user_states[user_id]
                return


            # اضف رد - الخطوة 1 (الكلمة)
            if state == "add_reply_trigger" and text:
                user_states[user_id] = {
                    "state": "add_reply_text",
                    "chat_id": user_states[user_id]["chat_id"],
                    "trigger": text
                }
                bot.reply_to(message, "• طيب عطني الرد اللي تبيني ارد فيه")
                return

            # اضف رد - الخطوة 2 (الرد)
            if state == "add_reply_text" and text:
                st = user_states[user_id]
                add_custom_reply(st["chat_id"], st["trigger"], text)
                bot.reply_to(message, f"• تم إضافة الرد\nكل ما ينكتب 「{st['trigger']}」 البوت بيرد 「{text}」")
                del user_states[user_id]
                return

            # اضف امر - الخطوة 1
            if state == "add_alias_original" and text:
                user_states[user_id] = {
                    "state": "add_alias_new",
                    "chat_id": user_states[user_id]["chat_id"],
                    "original": text
                }
                bot.reply_to(message, "• ممتاز وش تبي تخلي الكلمه اللي بتجي بدالها")
                return

            # اضف امر - الخطوة 2
            if state == "add_alias_new" and text:
                st = user_states[user_id]
                add_command_alias(st["chat_id"], st["original"], text)
                bot.reply_to(message, f"• تم\nالحين تقدر تكتب 「{text}」 بدل 「{st['original']}」")
                del user_states[user_id]
                return

            # حذف رد
            if state == "delete_reply" and text:
                st = user_states[user_id]
                conn = __import__('sqlite3').connect("bot_data.db")
                c = conn.cursor()
                c.execute("DELETE FROM custom_replies WHERE chat_id=? AND trigger=?", (st["chat_id"], text.lower()))
                deleted = c.rowcount
                conn.commit()
                conn.close()
                if deleted:
                    bot.reply_to(message, f"• تم حذف الرد الخاص بـ 「{text}」")
                else:
                    bot.reply_to(message, f"• ما لقيت رد مرتبط بـ 「{text}」")
                del user_states[user_id]
                return

            # قفل امر - تحديد الرتبة
            if state == "lock_cmd_rank" and text:
                rank_text = text.strip().lower()
                mapping = {
                    "dev": "dev", "ديف": "dev", "dev🎖": "dev",
                    "dev2": "dev2", "ديف2": "dev2", "dev²": "dev2", "dev²🎖": "dev2", "dev2🎖": "dev2",
                    "myth🎖": "myth_g", "ميث": "myth_g", "my": "myth_g", "myth_g": "myth_g",
                    "myth": "myth", "m": "myth",
                    "مالك اساسي": "owner_m", "مالك أساسي": "owner_m", "owner_m": "owner_m",
                    "مالك": "owner", "owner": "owner",
                    "مدير": "manager", "manager": "manager",
                    "مميز": "vip", "vip": "vip",
                    "عضو": "member", "member": "member",
                }
                rank_key = mapping.get(rank_text)
                if not rank_key:
                    for k, v in RANKS.items():
                        if rank_text in [k.lower(), v["name"].lower()]:
                            rank_key = k
                            break
                if not rank_key:
                    bot.reply_to(message, "• رتبة غير معروفة\nاكتب مثلاً: مدير أو Dev2 أو مالك")
                    return
                cmd_name = user_states[user_id]["command"].strip().lower()
                cmds = user_states[user_id].get("commands") or [cmd_name]
                level = get_rank_level(rank_key)
                chat_lock = user_states[user_id]["chat_id"]
                for c in cmds:
                    lock_command(chat_lock, c.strip().lower(), level)
                bot.reply_to(message,
                    f"• تم قفل أمر 「{cmd_name}」\n"
                    f"• يخص ↤ ｢ {get_rank_name(rank_key)} ｣ وأعلى")
                del user_states[user_id]
                return

        # تجاهل الخاص إلا الهمسات والإذاعة
        if message.chat.type == "private":
            handle_private(message)
            return

        # عداد الرسائل + تسجيل للإذاعة + أعضاء المنشن
        increment_message_count(user_id, chat_id)
        try:
            add_bot_user(user_id)
        except Exception:
            pass
        try:
            u = message.from_user
            upsert_chat_member(
                chat_id, u.id,
                username=getattr(u, "username", None),
                full_name=((u.first_name or "") + (" " + u.last_name if u.last_name else "")).strip() or None,
            )
        except Exception:
            pass

        # --- حماية الكتم (محلي + عام) ---
        if not is_owner(user_id) and (is_muted(user_id, chat_id) or is_global_muted(user_id)):
            try:
                bot.delete_message(chat_id, message.message_id)
            except:
                pass
            return

        # --- المحظورين محلياً ---
        if is_banned(user_id, chat_id) and not is_owner(user_id):
            try:
                bot.delete_message(chat_id, message.message_id)
            except:
                pass
            try:
                bot.ban_chat_member(chat_id, user_id)
            except:
                pass
            return

        # تتبع الرسالة لمسح رسايلي / رسايله
        try:
            track_message(chat_id, user_id, message.message_id)
        except Exception:
            pass

        rank_level = get_rank_level(get_user_rank(user_id, chat_id))
        # الحماية المشددة: تطبق على الكل ما عدا المطور
        if get_group_setting(chat_id, "strict_protection", 0) == 1:
            is_low = not is_owner(user_id)
        else:
            is_low = rank_level < 2 and not is_owner(user_id)

        # --- حد الرسائل (سبام) ---
        if is_low and get_group_setting(chat_id, "flood_enabled", 0) == 1:
            limit = get_group_setting(chat_id, "flood_limit", 5) or 5
            seconds = get_group_setting(chat_id, "flood_seconds", 10) or 10
            if check_flood(user_id, chat_id, int(limit), int(seconds)):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except:
                    pass
                mute_user(user_id, chat_id, 0, minutes=10)
                try:
                    bot.send_message(chat_id, f"• {get_user_mention(message.from_user)} تم كتمه 10 دقائق بسبب التكرار")
                except:
                    pass
                return

        # --- منع التوجيه ---
        if is_low and get_group_setting(chat_id, "forwards", 1) == 0:
            if getattr(message, "forward_date", None) or getattr(message, "forward_from", None) or getattr(message, "forward_from_chat", None) or getattr(message, "forward_origin", None):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except:
                    pass
                return

        # --- منع الملفات / الجداول ---
        if is_low and get_group_setting(chat_id, "documents", 1) == 0:
            if message.content_type in ['document', 'contact', 'location', 'venue', 'poll']:
                try:
                    bot.delete_message(chat_id, message.message_id)
                except:
                    pass
                return

        # --- قفل الإنجليزي ---
        if is_low and get_group_setting(chat_id, "english", 1) == 0 and text:
            letters = re.findall(r'[A-Za-z]', text)
            arabic = re.findall(r'[\u0600-\u06FF]', text)
            if len(letters) >= 4 and len(letters) > len(arabic):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except:
                    pass
                return

        # --- قفل القنوات (رسائل القنوات في القروب) ---
        if is_low and get_group_setting(chat_id, "channels", 1) == 0:
            if getattr(message, "sender_chat", None) is not None:
                try:
                    bot.delete_message(chat_id, message.message_id)
                except:
                    pass
                return

        # --- قفل التكرار ---
        # 0 = مقفل (يحذف المكرر) | 1 = مفتوح
        if is_low and int(get_group_setting(chat_id, "repeat_filter", 1) or 0) == 0 and text:
            if is_repeat_message(user_id, chat_id, text):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except Exception:
                    pass
                return

        # --- كلمات ممنوعة (منع / الغاء منع) ---
        if is_low and text:
            try:
                bw = is_text_banned(chat_id, text)
                if bw:
                    try:
                        bot.delete_message(chat_id, message.message_id)
                    except Exception:
                        pass
                    return
            except Exception:
                pass

        # --- قفل السب ---
        if is_low and int(get_group_setting(chat_id, "profanity", 1) or 0) == 0 and text:
            if contains_profanity(text):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except Exception:
                    pass
                return

        # --- قفل التشويش ---
        if is_low and int(get_group_setting(chat_id, "noise", 1) or 0) == 0 and text:
            if is_noisy_text(text):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except Exception:
                    pass
                return

        # --- قفل الأرقام ---
        if is_low and int(get_group_setting(chat_id, "numbers", 1) or 0) == 0 and text:
            if contains_phone_numbers(text):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except Exception:
                    pass
                return

        # --- قفل اللغات (غير عربي/إنجليزي) ---
        if is_low and int(get_group_setting(chat_id, "languages", 1) or 0) == 0 and text:
            if contains_foreign_languages(text):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except Exception:
                    pass
                return

        # --- قفل الإباحي / المخدرات ---
        # التحذير فقط مع الصور/الوسائط — الكلام ينحذف بدون تحذير
        check_txt = (text or "") + " " + (message.caption or "")
        check_txt = check_txt.strip()
        if is_low:
            drugs_locked = int(get_group_setting(chat_id, "drugs", 1) or 0) == 0
            nsfw_locked = int(get_group_setting(chat_id, "nsfw", 1) or 0) == 0
            hit_drugs = bool(check_txt and contains_drug_words(check_txt))
            hit_nsfw = bool(check_txt and contains_nsfw_words(check_txt))
            is_media = message.content_type in ("photo", "video", "document", "animation")
            if (drugs_locked and hit_drugs) or (nsfw_locked and hit_nsfw):
                try:
                    bot.delete_message(chat_id, message.message_id)
                except Exception:
                    pass
                # تحذير فقط إذا كانت صورة/فيديو/ملف — مو نص عادي
                if is_media:
                    try:
                        kind = "صوره مخالفه" if message.content_type == "photo" else "محتوى مخالف"
                        send_violation_warning(chat_id, message.from_user, is_media=True)
                    except Exception:
                        pass
                return

        # --- قفل الشات ---
        if get_group_setting(chat_id, "chat_locked", 0) == 1:
            rank_level = get_rank_level(get_user_rank(user_id, chat_id))
            if rank_level < 2 and not is_owner(user_id):  # أقل من مميز
                try:
                    bot.delete_message(chat_id, message.message_id)
                except:
                    pass
                return

        # --- حماية الروابط ---
        if get_group_setting(chat_id, "links", 1) == 0:
            if has_link(text) and get_rank_level(get_user_rank(user_id, chat_id)) < 2:
                try:
                    bot.delete_message(chat_id, message.message_id)
                except:
                    pass
                return

        # --- حماية الصوتيات ---
        if message.content_type in ['voice', 'video_note']:
            if get_group_setting(chat_id, "voices", 1) == 0:
                if get_rank_level(get_user_rank(user_id, chat_id)) < 2:
                    try:
                        bot.delete_message(chat_id, message.message_id)
                    except:
                        pass
                    return

        # --- حماية الملصقات ---
        if message.content_type == 'sticker':
            if get_group_setting(chat_id, "stickers", 1) == 0:
                if get_rank_level(get_user_rank(user_id, chat_id)) < 2:
                    try:
                        bot.delete_message(chat_id, message.message_id)
                    except:
                        pass
                    return
            # ملصقات مميزة
            if getattr(message.sticker, 'premium_animation', None) or getattr(message.sticker, 'is_premium', False):
                if get_group_setting(chat_id, "premium_stickers", 1) == 0:
                    if get_rank_level(get_user_rank(user_id, chat_id)) < 2:
                        try:
                            bot.delete_message(chat_id, message.message_id)
                        except:
                            pass
                        return

        # --- حماية الوسائط ---
        if message.content_type in ['photo', 'video', 'document', 'animation', 'audio']:
            if get_group_setting(chat_id, "media", 1) == 0:
                if get_rank_level(get_user_rank(user_id, chat_id)) < 2:
                    try:
                        bot.delete_message(chat_id, message.message_id)
                    except:
                        pass
                    return

        # --- حماية التعديل ---
        # (يتم التعامل معها في on_edit)

        # --- تسجيل الرسائل القابلة للتنظيف ---
        try:
            if message.content_type == 'photo':
                add_cleanable(chat_id, message.message_id, 'photo')
                add_cleanable(chat_id, message.message_id, 'media')
            elif message.content_type in ['video', 'document', 'animation', 'audio']:
                add_cleanable(chat_id, message.message_id, 'media')
            elif message.content_type == 'sticker':
                add_cleanable(chat_id, message.message_id, 'sticker')
                try:
                    if getattr(message.sticker, "premium_animation", None) or getattr(message.sticker, "is_premium", False):
                        add_cleanable(chat_id, message.message_id, 'premium_sticker')
                except Exception:
                    pass
            elif message.content_type in ['voice', 'video_note']:
                add_cleanable(chat_id, message.message_id, 'voice')
            elif text and has_link(text):
                add_cleanable(chat_id, message.message_id, 'link')
            elif message.entities:
                for ent in message.entities:
                    if ent.type in ["mention", "text_mention"]:
                        add_cleanable(chat_id, message.message_id, 'mention')
                        break
        except:
            pass

        # --- الردود المخصصة ---
        if text:
            custom = get_custom_reply(chat_id, text)
            if custom:
                bot.reply_to(message, custom)
                return

        # --- تحويل الأوامر المخصصة ---
        if text:
            original = get_original_command(chat_id, text)
            if original:
                text = original
                message.text = original

        # --- معالجة الأوامر ---
        if text:
            handle_commands(message, text)

    except Exception as e:
        print(f"Error in handle_all: {e}")

def has_link(text: str) -> bool:
    if not text:
        return False
    patterns = [
        r'https?://',
        r'www\.',
        r't\.me/',
        r'telegram\.me/',
        r'@\w{5,}',
    ]
    for p in patterns:
        if re.search(p, text, re.IGNORECASE):
            return True
    return False

BAD_WORDS = [
    "كس", "كسك", "شرموط", "شرموطة", "قحبة", "قحبه", "منيوك", "منيوكة",
    "زب", "طيز", "خرا", "خري", "يلعن", "لعنك", "ابن الكلب", "ابن كلب",
    "fuck", "shit", "bitch", "asshole", "dick", "pussy",
]

NSFW_WORDS = [
    "سكس", "نيك", "نيكك", "اباحي", "إباحي", "porn", "sex", "xxx", "nude", "naked",
]

DRUG_WORDS = [
    "حشيش", "حشيشه", "ماريجوانا", "مارجوانا", "كوكايين", "هيروين", "هيروين",
    "شبو", "كبتاجون", "حبة كبتاجون", "حبه كبتاجون", "كبتاجون",
    "مخدر", "مخدرات", "ممنوعات", "حشيشيه", "بانجو", "استروكس",
    "weed", "cocaine", "heroin", "meth", "marijuana", "cannabis", "drug", "drugs",
    "شيشة مخدرة", "جوزة", "افيون", "منشطات", "ترامادول", "ليريكا",
]

def contains_profanity(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in BAD_WORDS)

def contains_nsfw_words(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in NSFW_WORDS)


def send_violation_warning(chat_id: int, user, is_media: bool = True):
    """تحذير + منشن Dev / Dev2 / Myth بعد حذف محتوى مخالف"""
    mentions = []
    for rank_key in ("dev", "dev2", "myth_g"):
        try:
            for uid in get_users_by_rank(chat_id, rank_key):
                try:
                    u = bot.get_chat_member(chat_id, uid).user
                    mentions.append(get_user_mention(u))
                except Exception:
                    mentions.append(f'<a href="tg://user?id={uid}">{uid}</a>')
        except Exception:
            pass
    # المطور دائماً
    mentions.append(f'<a href="tg://user?id={OWNER_ID}">Dev</a>')
    # إزالة تكرار
    seen = set()
    uniq = []
    for m in mentions:
        if m not in seen:
            seen.add(m)
            uniq.append(m)
    mention_line = " ".join(uniq[:20]) if uniq else ""
    name = get_user_mention(user) if user else "مستخدم"
    kind = "صوره مخالفه" if is_media else "محتوى مخالف"
    text = (
        "تحذيرررررر!!!\n\n"
        f"{mention_line}\n\n"
        f"• المستخدم ذا ↤︎「 {name} 」\n"
        f"• ارسل {kind} بالقروب"
    )
    bot.send_message(chat_id, text)

def contains_foreign_languages(text: str) -> bool:
    """True إذا فيه أحرف من لغات غير عربي/إنجليزي"""
    if not text:
        return False
    # نسمح: عربي، إنجليزي، أرقام، رموز شائعة
    for ch in text:
        o = ord(ch)
        if ch.isspace() or ch.isdigit():
            continue
        # أساسي لاتيني
        if 0x20 <= o <= 0x7E:
            continue
        # عربي
        if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0x08A0 <= o <= 0x08FF:
            continue
        if 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF:
            continue
        # علامات ترقيم عامة
        if o in (0x60C, 0x61B, 0x61F, 0x640):
            continue
        return True
    return False

def contains_drug_words(text: str) -> bool:

    t = text.lower()
    return any(w in t for w in DRUG_WORDS)

def contains_phone_numbers(text: str) -> bool:
    # أرقام جوال شائعة
    if re.search(r'(\+?\d[\d\-\s]{7,}\d)', text):
        digits = re.sub(r'\D', '', text)
        if len(digits) >= 8:
            return True
    return False

def is_noisy_text(text: str) -> bool:
    """حذف فقط الرسايل الطويلة جداً أو المكررة بشكل مبالغ"""
    if not text:
        return False
    # رسالة طويلة جداً
    if len(text) >= 400:
        return True
    # نفس الحرف 12 مرة أو أكثر متتالي (ههههههههههه...)
    if re.search(r'(.)\1{11,}', text):
        return True
    return False

# ====================== معالجة التعديل ======================

_edit_alerted = {}  # (chat_id, message_id) -> time

@bot.edited_message_handler(func=lambda m: True)
def on_edit(message):
    chat_id = message.chat.id
    user_id = message.from_user.id

    # المطور فقط مستثنى
    if is_owner(user_id):
        return

    try:
        add_cleanable(chat_id, message.message_id, 'edited')
    except Exception:
        pass

    # احذف دائماً
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception:
        pass

    # منع السبام: تنبيه مرة واحدة لنفس الرسالة
    key = (chat_id, message.message_id)
    now = time.time()
    # تنظيف قديم
    if len(_edit_alerted) > 500:
        cutoff = now - 120
        for k in list(_edit_alerted.keys()):
            if _edit_alerted[k] < cutoff:
                _edit_alerted.pop(k, None)
    if key in _edit_alerted and now - _edit_alerted[key] < 90:
        return
    _edit_alerted[key] = now

    rank_level = get_rank_level(get_user_rank(user_id, chat_id))
    is_member = rank_level < 2

    markup = None
    if is_member:
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(
            btn("كتم", style="danger", callback_data=f"editact_mute_{chat_id}_{user_id}"),
            btn("تقييد", style="danger", callback_data=f"editact_restrict_{chat_id}_{user_id}"),
        )
        markup.add(
            btn("حظر", style="danger", callback_data=f"editact_ban_{chat_id}_{user_id}"),
            btn("كتم مؤقت", style="primary", callback_data=f"editact_tempmute_{chat_id}_{user_id}"),
        )
    try:
        bot.send_message(
            chat_id,
            f"• المستخدم ذا ↤ ｢{get_user_mention(message.from_user)}｣\n• عدل على رسالته وحذفتها",
            reply_markup=markup,
        )
    except Exception:
        pass


@bot.callback_query_handler(func=lambda call: call.data.startswith("editact_"))
def edit_action_callback(call):
    """أزرار تحت رسالة التعديل — Myth🎖️ وفوق فقط"""
    try:
        parts = call.data.split("_")
        # editact_mute_{chat}_{uid}
        action = parts[1]
        chat_id = int(parts[2])
        target_id = int(parts[3])
    except Exception:
        bot.answer_callback_query(call.id, "خطأ", show_alert=True)
        return

    actor = call.from_user.id
    if is_owner(actor):
        ok = True
    else:
        lvl = get_rank_level(get_user_rank(actor, chat_id))
        ok = lvl >= 7  # Myth🎖️ وفوق
    if not ok:
        bot.answer_callback_query(call.id, "هذا الزر لـ Myth🎖 وفوق", show_alert=True)
        return

    # منع استهداف المطور
    if is_owner(target_id):
        bot.answer_callback_query(call.id, "ما تقدر على المطور", show_alert=True)
        return

    try:
        if action == "mute":
            mute_user(target_id, chat_id, actor, minutes=0)
            try:
                bot.restrict_chat_member(chat_id, target_id, permissions=ChatPermissions(can_send_messages=False))
            except Exception:
                pass
            bot.answer_callback_query(call.id, "تم الكتم")
            bot.send_message(chat_id, f"• تم كتم <a href=\"tg://user?id={target_id}\">{target_id}</a> بسبب التعديل")
        elif action == "restrict":
            try:
                bot.restrict_chat_member(chat_id, target_id, permissions=ChatPermissions(can_send_messages=False))
            except Exception:
                pass
            restrict_user(target_id, chat_id, actor)
            bot.answer_callback_query(call.id, "تم التقييد")
            bot.send_message(chat_id, f"• تم تقييد <a href=\"tg://user?id={target_id}\">{target_id}</a>")
        elif action == "ban":
            ban_user(target_id, chat_id, actor)
            try:
                bot.ban_chat_member(chat_id, target_id)
            except Exception as e:
                bot.answer_callback_query(call.id, f"فشل الحظر", show_alert=True)
                return
            bot.answer_callback_query(call.id, "تم الحظر")
            bot.send_message(chat_id, f"• تم حظر <a href=\"tg://user?id={target_id}\">{target_id}</a>")
        elif action == "tempmute":
            mute_user(target_id, chat_id, actor, minutes=10)
            try:
                bot.restrict_chat_member(
                    chat_id, target_id,
                    permissions=ChatPermissions(can_send_messages=False),
                    until_date=int(time.time()) + 10 * 60,
                )
            except Exception:
                pass
            bot.answer_callback_query(call.id, "كتم 10 دقائق")
            bot.send_message(chat_id, f"• تم كتم <a href=\"tg://user?id={target_id}\">{target_id}</a> لمدة 10 دقائق")
        else:
            bot.answer_callback_query(call.id, "غير معروف")
    except Exception as e:
        bot.answer_callback_query(call.id, f"خطأ: {str(e)[:80]}", show_alert=True)



# ====================== الأوامر الرئيسية ======================

def handle_commands(message, text: str):
    chat_id = message.chat.id
    user_id = message.from_user.id
    text_lower = text.lower().strip()

    # ---------- قفل الكل ----------
    if get_group_setting(chat_id, "lock_all_commands", 0) == 1 and not is_owner(user_id):
        # السماح فقط بفتح الكل للمطورين/الرتب العالية
        if text_lower not in ["فتح الكل", "فتح لكل"]:
            if get_rank_level(get_user_rank(user_id, chat_id)) < 8:
                bot.reply_to(message, "• كل الأوامر مقفلة حالياً")
                return

    # ---------- فحص قفل الأوامر (قروب + عام) ----------
    if not is_owner(user_id) and text_lower and not _is_dev_user(user_id):
        try:
            conn = __import__('sqlite3').connect("bot_data.db")
            conn.row_factory = __import__('sqlite3').Row
            c = conn.cursor()
            c.execute(
                "SELECT command, min_rank_level FROM locked_commands WHERE chat_id=? OR chat_id=0",
                (chat_id,),
            )
            locked_rows = c.fetchall()
            conn.close()
        except Exception:
            locked_rows = []

        user_lvl = get_rank_level(get_user_rank(user_id, chat_id))
        # مرادفات للأوامر المقفولة
        def _cmd_match(locked_cmd, msg):
            locked_cmd = (locked_cmd or "").strip().lower()
            if not locked_cmd:
                return False
            if msg == locked_cmd or msg.startswith(locked_cmd + " "):
                return True
            # ايدي ومرادفاتها
            id_set = {"ايدي", "آيدي", "أيدي", "ايديي", "آيديي", "أيدي", "يدي"}
            if locked_cmd in id_set and (msg in id_set or any(msg.startswith(x + " ") for x in id_set)):
                return True
            return False

        for row in locked_rows:
            locked_cmd = (row["command"] or "").strip().lower()
            min_lvl = row["min_rank_level"] or 0
            if min_lvl <= 0:
                continue
            if _cmd_match(locked_cmd, text_lower):
                if user_lvl < min_lvl:
                    req_name = "عضو"
                    for k, v in RANKS.items():
                        if v["level"] == min_lvl:
                            req_name = v["name"]
                            break
                    bot.reply_to(message, f"• هذا الامر يخص ↤ ｢ {req_name} ｣")
                    return
                break

    # ---------- رتبتي ----------
    if text_lower in ["رتبتي", "رتبتي؟"]:
        bot.reply_to(message, f"رتبتك هي ↤ {display_rank_name(user_id, chat_id)}")
        return

    # ---------- الألقاب (لقب المشرف من إعدادات القروب) ----------
    if text_lower in ["لقبي", "لقبي؟"]:
        title = get_admin_title(chat_id, user_id)
        if title:
            bot.reply_to(message, f"• لقبك ↤ {title}")
        else:
            bot.reply_to(message, "• ما عندك لقب مشرف")
        return

    if text_lower in ["لقبه", "لقبه؟"] or text_lower.startswith("لقبه "):
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص أو منشنه")
            return
        title = get_admin_title(chat_id, target.id)
        if title:
            bot.reply_to(message, f"• لقبه ↤ {title}")
        else:
            bot.reply_to(message, "• ما عنده لقب مشرف")
        return

    if text_lower.startswith("ضع لقب ") or text_lower.startswith("ضع لقب\n"):
        parts = text.split(maxsplit=2)
        if len(parts) < 3:
            bot.reply_to(message, "• اكتب اللقب بعد الأمر\nمثال: ضع لقب محمد")
            return
        nickname = parts[2].strip()
        # تيليجرام: أقصى 16 حرف للقب المشرف
        if not nickname or len(nickname) > 16:
            bot.reply_to(message, "• اللقب لازم يكون من 1 إلى 16 حرف (حد تيليجرام)")
            return
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص اللي تبي تحط له لقب\nمثال: (رد) ضع لقب محمد")
            return
        if not check_command_permission(user_id, chat_id, "ضع لقب", 3):
            reply_no_permission(message, "مدير")
            return
        ok, err = set_admin_title(chat_id, target.id, nickname)
        if ok:
            bot.reply_to(message, f"• تم وضع لقب {get_user_mention(target)}\n• لقبه ↤ {nickname}")
        else:
            bot.reply_to(message, f"• فشل وضع اللقب\n{err}")
        return

    if text_lower in ["مسح لقبي", "حذف لقبي"]:
        ok, err = set_admin_title(chat_id, user_id, "")
        if ok:
            bot.reply_to(message, "• تم مسح لقبك")
        else:
            bot.reply_to(message, f"• فشل المسح\n{err}")
        return
    if text_lower in ["مسح لقبه", "حذف لقبه"] or text_lower.startswith("مسح لقبه "):
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص أو منشنه")
            return
        if not check_command_permission(user_id, chat_id, "مسح لقبه", 3):
            reply_no_permission(message, "مدير")
            return
        ok, err = set_admin_title(chat_id, target.id, "")
        if ok:
            bot.reply_to(message, f"• تم مسح لقب {get_user_mention(target)}")
        else:
            bot.reply_to(message, f"• فشل المسح\n{err}")
        return

    # ---------- رتبته ----------
    if text_lower in ["رتبته", "رتبته؟"] or text_lower.startswith("رتبته "):
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص أو منشنه")
            return
        bot.reply_to(message, f"رتبته هي ↤ {display_rank_name(target.id, chat_id)}")
        return

    # ---------- صلاحياتي ----------
    if text_lower in ["صلاحياتي", "صلاحياتي؟"]:
        send_permissions(message, user_id)
        return

    # ---------- صلاحياته ----------
    if text_lower in ["صلاحياته", "صلاحياته؟"] or text_lower.startswith("صلاحياته "):
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص أو منشنه")
            return
        send_permissions(message, target.id, for_other=True)
        return

    # ---------- رفع القيود (قبل أوامر الرفع عشان ما يتلقط) ----------
    if text_lower == "رفع القيود" or text_lower.startswith("رفع القيود "):
        handle_lift_restrictions(message)
        return

    # ---------- الرفع والتنزيل ----------
    # رفع
    if text_lower.startswith("رفع ") and text_lower != "رفع مشرف" and not text_lower.startswith("رفع القيود"):
        # أولاً نجرب الرتب الحقيقية، لو ما كانت رتبة حقيقية = تسلية
        target = extract_target(message)
        if target:
            result = handle_promote(message, text)
            if result == "fun":
                mention = get_user_mention(target)
                rank_fun = text.split(maxsplit=1)[1].strip()
                rank_fun = re.sub(r'@[A-Za-z0-9_]+', '', rank_fun).strip()
                bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم رفعه {rank_fun} للتسلية")
            return
        else:
            bot.reply_to(message, "رد على الشخص اللي تبي ترفعه أو منشنه")
            return
    # تنزيل رتبة (ما يشمل تنزيل مشرف)
    if text_lower.startswith("تنزيل ") and not text_lower.startswith("تنزيل مشرف"):
        handle_demote(message, text)
        return
    if text_lower == "تنزيل مشرف" or text_lower.startswith("تنزيل مشرف "):
        handle_demote_admin(message)
        return

    # ---------- تفعيل / تعطيل ----------
    if text_lower in ["تعطيل الروابط", "تفعيل الروابط"]:
        toggle_setting(message, "links", "الروابط", text_lower.startswith("تفعيل"))
        return
    if text_lower in ["تعطيل الصوتيات", "تفعيل الصوتيات", "تعطيل الفويسات", "تفعيل الفويسات"]:
        toggle_setting(message, "voices", "الصوتيات", text_lower.startswith("تفعيل"))
        return
    if text_lower in ["تعطيل الملصقات", "تفعيل الملصقات"]:
        toggle_setting(message, "stickers", "الملصقات", text_lower.startswith("تفعيل"))
        return
    if text_lower in ["تعطيل الملصقات المميزه", "تفعيل الملصقات المميزه", "تعطيل الملصقات المميزة", "تفعيل الملصقات المميزة"]:
        toggle_setting(message, "premium_stickers", "الملصقات المميزة", text_lower.startswith("تفعيل"))
        return
    if text_lower in ["تعطيل التعديل", "تفعيل التعديل"]:
        toggle_setting(message, "edit", "التعديل", text_lower.startswith("تفعيل"))
        return
    if text_lower in ["تعطيل الوسائط", "تفعيل الوسائط", "تعطيل الصور", "تفعيل الصور"]:
        toggle_setting(message, "media", "الوسائط", text_lower.startswith("تفعيل"))
        return
    if text_lower in ["تعطيل التوجيه", "تفعيل التوجيه", "قفل التوجيه", "فتح التوجيه"]:
        enable = text_lower.startswith("تفعيل") or text_lower.startswith("فتح")
        toggle_setting(message, "forwards", "التوجيه", enable)
        return
    if text_lower in ["تعطيل الملفات", "تفعيل الملفات", "قفل الملفات", "فتح الملفات",
                      "تعطيل الجداول", "تفعيل الجداول", "قفل الجداول", "فتح الجداول"]:
        enable = text_lower.startswith("تفعيل") or text_lower.startswith("فتح")
        toggle_setting(message, "documents", "الملفات", enable)
        return
    if text_lower in ["قفل الانجليزي", "فتح الانجليزي", "قفل الإنجليزي", "فتح الإنجليزي",
                      "تعطيل الانجليزي", "تفعيل الانجليزي"]:
        enable = "فتح" in text_lower or text_lower.startswith("تفعيل")
        toggle_setting(message, "english", "الإنجليزي", enable)
        return
    if text_lower in ["تفعيل التحذير", "تعطيل التحذير", "فتح التحذير", "قفل التحذير"]:
        enable = text_lower.startswith("تفعيل") or text_lower.startswith("فتح")
        toggle_setting(message, "warnings_enabled", "نظام التحذير", enable)
        return
    if text_lower in ["تفعيل حد الرسائل", "تعطيل حد الرسائل", "فتح حد الرسائل", "قفل حد الرسائل"]:
        enable = text_lower.startswith("تفعيل") or text_lower.startswith("فتح")
        toggle_setting(message, "flood_enabled", "حد الرسائل", enable)
        return
    # تعيين حد الرسائل: حد الرسائل 5 10  → 5 رسائل كل 10 ثواني
    m_flood = re.match(r"حد الرسائل\s+(\d+)\s+(\d+)", text_lower)
    if m_flood:
        if not check_command_permission(user_id, chat_id, "حد الرسائل", 3):
            reply_no_permission(message, "مدير")
            return
        set_group_setting(chat_id, "flood_limit", int(m_flood.group(1)))
        set_group_setting(chat_id, "flood_seconds", int(m_flood.group(2)))
        set_group_setting(chat_id, "flood_enabled", 1)
        bot.reply_to(message, f"• تم تفعيل حد الرسائل: {m_flood.group(1)} رسالة كل {m_flood.group(2)} ثانية")
        return

    # قفل/فتح التكرار
    if text_lower in ["قفل التكرار", "فتح التكرار", "تعطيل التكرار", "تفعيل التكرار"]:
        # قفل = 0 (يحذف المكرر) | فتح = 1
        if "قفل" in text_lower or text_lower.startswith("تعطيل"):
            set_group_setting(chat_id, "repeat_filter", 0)
            bot.reply_to(message, "• تم قفل التكرار\nالرسائل المكررة بتنحذف")
        else:
            set_group_setting(chat_id, "repeat_filter", 1)
            bot.reply_to(message, "• تم فتح التكرار")
        return
    if text_lower in ["قفل القنوات", "فتح القنوات"]:
        enable = text_lower.startswith("فتح")
        toggle_setting(message, "channels", "القنوات", enable)
        return
    if text_lower in ["قفل السب", "فتح السب"]:
        enable = text_lower.startswith("فتح")
        toggle_setting(message, "profanity", "السب", enable)
        return
    if text_lower in ["قفل التشويش", "فتح التشويش"]:
        enable = text_lower.startswith("فتح")
        toggle_setting(message, "noise", "التشويش", enable)
        return
    if text_lower in ["قفل البوتات", "فتح البوتات"]:
        # bots_kick: 1 = يطرد البوتات
        if not check_command_permission(user_id, chat_id, "قفل البوتات", 3):
            reply_no_permission(message, "مدير")
            return
        if text_lower.startswith("قفل"):
            set_group_setting(chat_id, "bots_kick", 1)
            bot.reply_to(message, "• تم قفل البوتات (أي بوت يدخل ينطرد)")
        else:
            set_group_setting(chat_id, "bots_kick", 0)
            bot.reply_to(message, "• تم فتح البوتات")
        return
    if text_lower in ["قفل الاباحي", "فتح الاباحي", "قفل الإباحي", "فتح الإباحي"]:
        enable = text_lower.startswith("فتح")
        toggle_setting(message, "nsfw", "الاباحي", enable)
        return
    if text_lower in ["قفل المخدرات", "فتح المخدرات"]:
        if text_lower.startswith("قفل"):
            set_group_setting(chat_id, "drugs", 0)
            bot.reply_to(message, "• تم قفل المخدرات")
        else:
            set_group_setting(chat_id, "drugs", 1)
            bot.reply_to(message, "• تم فتح المخدرات")
        return
    if text_lower in ["قفل الارقام", "فتح الارقام", "قفل الأرقام", "فتح الأرقام"]:
        enable = text_lower.startswith("فتح")
        toggle_setting(message, "numbers", "الارقام", enable)
        return

    # تفعيل / تعطيل الحماية كاملة
    if text_lower in ["تفعيل الحمايه", "تفعيل الحماية"]:
        if not check_command_permission(user_id, chat_id, "تفعيل الحماية", 3):
            reply_no_permission(message, "مدير")
            return
        for key in ["links", "voices", "stickers", "premium_stickers", "edit", "media",
                    "forwards", "documents", "english", "repeat_filter", "channels",
                    "profanity", "noise", "nsfw", "drugs", "numbers"]:
            set_group_setting(chat_id, key, 0)  # 0 = مقفل/محمي
        bot.reply_to(message,
            f"• بواسطة ↤︎ {get_user_mention(message.from_user)}\n"
            f"• تم تفعيل الحماية")
        return
    if text_lower in ["تعطيل الحمايه", "تعطيل الحماية"]:
        if not check_command_permission(user_id, chat_id, "تعطيل الحماية", 3):
            reply_no_permission(message, "مدير")
            return
        for key in ["links", "voices", "stickers", "premium_stickers", "edit", "media",
                    "forwards", "documents", "english", "repeat_filter", "channels",
                    "profanity", "noise", "nsfw", "drugs", "numbers"]:
            set_group_setting(chat_id, key, 1)  # 1 = مفتوح
        bot.reply_to(message,
            f"• بواسطة ↤︎ {get_user_mention(message.from_user)}\n"
            f"• تم تعطيل الحماية")
        return

    # الرابط
    if text_lower == "الرابط":
        handle_group_link(message)
        return

    # استثناء
    if text_lower == "استثناء" and message.reply_to_message:
        if not check_command_permission(user_id, chat_id, "استثناء", 3):
            reply_no_permission(message, "مدير")
            return
        add_excepted(chat_id, message.reply_to_message.message_id)
        bot.reply_to(message, "• تم استثناء الرسالة من التنظيف")
        return

    # المطور
    if text_lower == "المطور":
        handle_developer(message)
        return

    # ---------- قفل / فتح الشات ----------
    if text_lower == "قفل الشات":
        if not check_command_permission(user_id, chat_id, "قفل الشات", 3):
            reply_no_permission(message, "مدير")
            return
        set_group_setting(chat_id, "chat_locked", 1)
        bot.reply_to(message, "• قفلت الشات")
        return

    if text_lower == "فتح الشات":
        if not check_command_permission(user_id, chat_id, "فتح الشات", 3):
            reply_no_permission(message, "مدير")
            return
        set_group_setting(chat_id, "chat_locked", 0)
        bot.reply_to(message, "• فتحت الشات")
        return

    # ---------- الكتم ----------
    if text_lower == "كتم" or text_lower.startswith("كتم "):
        handle_mute(message)
        return
    if text_lower == "الغاء الكتم" or text_lower.startswith("الغاء الكتم "):
        handle_unmute(message)
        return
    if text_lower == "المكتومين":
        handle_muted_list(message)
        return
    if text_lower == "مسح المكتومين":
        handle_clear_muted(message)
        return

    # ---------- الحظر ----------
    if text_lower in ["حظر", "بان"] or text_lower.startswith("حظر ") or text_lower.startswith("بان "):
        handle_ban(message)
        return
    if text_lower in ["الغاء الحظر", "الغاء البان", "فك الحظر"] or text_lower.startswith("الغاء الحظر ") or text_lower.startswith("فك الحظر "):
        handle_unban(message)
        return
    if text_lower == "المحظورين":
        handle_list_banned(message)
        return
    if text_lower == "مسح المحظورين":
        handle_clear_banned(message)
        return
    if text_lower == "رفع القيود" or text_lower.startswith("رفع القيود "):
        handle_lift_restrictions(message)
        return

    # ---------- التحذير ----------
    if text_lower == "تحذير" or text_lower.startswith("تحذير "):
        handle_warn(message)
        return
    if text_lower in ["تحذيراته", "تحذيراتي"] or text_lower.startswith("تحذيراته "):
        handle_warn_count(message)
        return
    if text_lower in ["مسح تحذيراته", "مسح تحذيراتي"] or text_lower.startswith("مسح تحذيراته "):
        handle_clear_warn(message)
        return

    # ---------- التقييد ----------
    if text_lower == "تقييد" or text_lower.startswith("تقييد "):
        handle_restrict(message)
        return
    if text_lower == "الغاء التقييد" or text_lower.startswith("الغاء التقييد "):
        handle_unrestrict(message)
        return
    if text_lower == "مسح المقيدين":
        handle_clear_restricted(message)
        return

    # ---------- مسح رسالة ----------
    if text_lower == "مسح" and message.reply_to_message:
        if check_command_permission(user_id, chat_id, "مسح", 2):
            try:
                bot.delete_message(chat_id, message.reply_to_message.message_id)
                bot.delete_message(chat_id, message.message_id)
            except:
                bot.reply_to(message, "ما قدرت أمسح الرسالة")
        return

    # ---------- الهمسة ----------
    if text_lower in ["اهمس", "همسه", "ه", "همسة"] or text_lower.startswith(("اهمس ", "همسه ", "همسة ")):
        handle_whisper_start(message)
        return

    # ---------- يوت / بحث ----------
    if text_lower.startswith("يوت "):
        query = text[4:].strip()
        if query:
            handle_youtube(message, query)
        return
    if text_lower.startswith("بحث "):
        query = text[4:].strip()
        if query:
            handle_youtube(message, query)
        return

    # ---------- ميوزك الكول ----------
    if text_lower.startswith("شغل "):
        query = text[4:].strip()
        if query:
            handle_music_play(message, query)
        return
    if text_lower in ["ايقاف", "إيقاف", "وقف"]:
        handle_music_stop(message)
        return
    if text_lower in ["تخطي", "سكب", "التالي"]:
        handle_music_skip(message)
        return
    if text_lower in ["كمل", "استئناف", "resume"]:
        handle_music_resume(message)
        return
    if text_lower in ["وقف مؤقت", "باوس", "pause"]:
        handle_music_pause(message)
        return

    # ---------- المتفاعلين ----------
    if text_lower in ["المتفاعلين", "المتفاعلون"]:
        handle_top_interactors(message)
        return

    # ---------- تفاعلي / تفاعله ----------
    if text_lower in ["تفاعلي", "تفاعلي؟"]:
        count = get_user_message_count(user_id, chat_id)
        bot.reply_to(message, f"• عدد رسائلك ↤ {count:,}")
        return
    if text_lower in ["تفاعله", "تفاعله؟"] or text_lower.startswith("تفاعله "):
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص أو منشنه")
            return
        count = get_user_message_count(target.id, chat_id)
        bot.reply_to(message, f"• عدد رسائل {get_user_mention(target)} ↤ {count:,}")
        return

    # ---------- المقيدين ----------
    if text_lower == "المقيدين":
        handle_list_restricted(message)
        return

    # ---------- قوائم الرتب ----------
    if text_lower in ["قائمة الرتب", "قائمه الرتب", "الرتب"]:
        handle_all_ranks_list(message)
        return

    rank_list_map = {
        "قائمة dev2": "dev2",
        "قائمة dev²": "dev2",
        "قائمة my": "myth_g",
        "قائمة m": "myth",
        "قائمة المالكين الاساسيين": "owner_m",
        "قائمة المالكين الأساسيين": "owner_m",
        "قائمة المالكين": "owner",
        "قائمة المدراء": "manager",
        "قائمة المميزين": "vip",
    }
    if text_lower in rank_list_map:
        handle_rank_list(message, rank_list_map[text_lower])
        return

    # تنظيف قائمة
    clean_map = {
        "تنظيف قائمة dev2": "dev2",
        "تنظيف قائمة dev²": "dev2",
        "تنظيف قائمة my": "myth_g",
        "تنظيف قائمة m": "myth",
        "تنظيف قائمة المالكين الاساسيين": "owner_m",
        "تنظيف قائمة المالكين الأساسيين": "owner_m",
        "تنظيف قائمة المالكين": "owner",
        "تنظيف قائمة المدراء": "manager",
        "تنظيف قائمة المميزين": "vip",
    }
    if text_lower in clean_map:
        handle_clean_rank_list(message, clean_map[text_lower])
        return

    # ---------- @all فقط (مو منشن) ----------
    if "@all" in text_lower:
        handle_mention_all(message, text)
        return

    # ---------- رفع / تنزيل مشرف ----------
    if text_lower == "رفع مشرف" or text_lower.startswith("رفع مشرف "):
        handle_promote_admin(message)
        return
    if text_lower == "تنزيل مشرف" or text_lower.startswith("تنزيل مشرف "):
        handle_demote_admin(message)
        return

    # ---------- التنظيف التلقائي ----------
    if text_lower == "تفعيل التنظيف التلقائي":
        handle_auto_clean_start(message)
        return
    if text_lower == "تعطيل التنظيف التلقائي":
        set_group_setting(chat_id, "auto_clean", 0)
        bot.reply_to(message, "• تم تعطيل التنظيف التلقائي")
        return
    if text_lower in ["اخفاء رساله التنظيف", "إخفاء رسالة التنظيف", "اخفاء رسالة التنظيف"]:
        if not check_command_permission(user_id, chat_id, "اخفاء رساله التنظيف", 3):
            reply_no_permission(message, "مدير")
            return
        set_group_setting(chat_id, "hide_clean_msg", 1)
        bot.reply_to(message, "• تم إخفاء رسالة التنظيف التلقائي")
        return
    if text_lower in ["اظهار رساله التنظيف", "إظهار رسالة التنظيف", "اظهار رسالة التنظيف"]:
        if not check_command_permission(user_id, chat_id, "اظهار رساله التنظيف", 3):
            reply_no_permission(message, "مدير")
            return
        set_group_setting(chat_id, "hide_clean_msg", 0)
        bot.reply_to(message, "• تم إظهار رسالة التنظيف التلقائي")
        return
    if text_lower in ["قفل الترحيب", "فتح الترحيب"]:
        if not check_command_permission(user_id, chat_id, "الترحيب", 3):
            reply_no_permission(message, "مدير")
            return
        if text_lower.startswith("قفل"):
            set_group_setting(chat_id, "welcome", 0)
            bot.reply_to(message, "• تم قفل الترحيب")
        else:
            set_group_setting(chat_id, "welcome", 1)
            bot.reply_to(message, "• تم فتح الترحيب")
        return

    # ---------- قفل / فتح أمر ----------
    if text_lower.startswith("قفل امر ") or text_lower.startswith("قفل أمر "):
        prefix = "قفل أمر " if text_lower.startswith("قفل أمر ") else "قفل امر "
        cmd = text[len(prefix):].strip()
        handle_lock_command(message, cmd)
        return
    if text_lower.startswith("فتح امر ") or text_lower.startswith("فتح أمر "):
        prefix = "فتح أمر " if text_lower.startswith("فتح أمر ") else "فتح امر "
        cmd = text[len(prefix):].strip()
        handle_unlock_command(message, cmd)
        return
    if text_lower in ["الاوامر المقفولة", "الأوامر المقفولة", "الاوامر المقفوله"]:
        try:
            conn = __import__('sqlite3').connect("bot_data.db")
            conn.row_factory = __import__('sqlite3').Row
            c = conn.cursor()
            c.execute("SELECT command, min_rank_level FROM locked_commands WHERE chat_id=?", (chat_id,))
            rows = c.fetchall()
            conn.close()
        except Exception:
            rows = []
        if not rows:
            bot.reply_to(message, "• ما في أوامر مقفولة")
            return
        lines = ["• الأوامر المقفولة:"]
        for r in rows:
            req = "عضو"
            for k, v in RANKS.items():
                if v["level"] == r["min_rank_level"]:
                    req = v["name"]
                    break
            lines.append(f"• {r['command']} ↤ {req}+")
        bot.reply_to(message, "\n".join(lines))
        return

    # ---------- اضف رد ----------
    if text_lower == "اضف رد":
        is_private = message.chat.type == "private"
        if is_private:
            if not _is_dev_user(user_id):
                bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
                return
            store_id = 0
            note = " (بكل القروبات)"
        else:
            if not check_command_permission(user_id, chat_id, "اضف رد", 3):
                reply_no_permission(message, "مدير")
                return
            store_id = chat_id
            note = " (بهالقروب)"
        user_states[user_id] = {"state": "add_reply_trigger", "chat_id": store_id}
        bot.reply_to(message, f"• وس الرد اللي تبي تضيفه{note}")
        return

    # ---------- حذف رد ----------
    if text_lower == "حذف رد":
        is_private = message.chat.type == "private"
        if is_private:
            if not _is_dev_user(user_id):
                bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
                return
            store_id = 0
        else:
            store_id = chat_id
        user_states[user_id] = {"state": "delete_reply", "chat_id": store_id}
        bot.reply_to(message, "• وش الرد اللي تبي تحذفه؟\nاكتب الكلمة اللي تفعل الرد")
        return

    # ---------- ايدي ----------
    if text_lower in ["ايدي", "آيدي", "أيدي", "ايديي", "آيديي", "أيدي"] or text_lower.startswith("ايدي ") or text_lower.startswith("آيدي "):
        handle_id_command(message)
        return

    # ---------- كشف ----------
    if text_lower == "كشف" or text_lower.startswith("كشف "):
        handle_kashf(message)
        return

    # ---------- اضف امر ----------
    if text_lower == "اضف امر":
        user_states[user_id] = {"state": "add_alias_original", "chat_id": chat_id}
        bot.reply_to(message, "• وش تبي الامر اللي تعدل عليه")
        return

    # ---------- اذاعة (خاص بالمطور) ----------
    if text_lower == "اذاعه" and message.chat.type == "private" and _is_dev_user(user_id):
        if message.reply_to_message:
            handle_broadcast(message)
        else:
            bot.reply_to(message, "رد على الرسالة اللي تبي تذيعها واكتب اذاعه")
        return

    # ---------- تنظيف الشات ----------
    if text_lower == "تنظيف الشات":
        handle_clean_chat(message)
        return

    # تنظيف بالأرقام
    if text_lower in ("1", "2", "3", "4", "5", "6"):
        type_map = {
            "1": ("media", "الوسائط"),
            "2": ("photo", "الصور"),
            "3": ("sticker", "الملصقات"),
            "4": ("premium_sticker", "الملصقات المميزة"),
            "5": ("voice", "الملفات الصوتية"),
            "6": ("edited", "الرسائل المعدلة"),
        }
        mtype, label = type_map[text_lower]
        handle_clean_by_type(message, mtype, label)
        return

    # ---------- مسح الشات ----------
    if text_lower == "مسح الشات":
        handle_clear_chat(message)
        return

    # ---------- مسح N رسالة ----------
    match = re.match(r"مسح\s+(\d+)\s*رساله?", text_lower)
    if match:
        num = int(match.group(1))
        handle_delete_messages(message, num)
        return

    # ---------- تثبيت ----------
    if text_lower == "تثبيت":
        handle_pin(message)
        return
    if text_lower in ["الغاء التثبيت", "إلغاء التثبيت"]:
        handle_unpin(message)
        return

    # ---------- كتم عام ----------
    if text_lower == "كتم عام" or text_lower.startswith("كتم عام "):
        handle_global_mute(message)
        return
    if text_lower == "مسح المكتومين عام":
        handle_clear_global_muted(message)
        return
    if text_lower == "المكتومين عام":
        handle_list_global_muted(message)
        return

    # ---------- الحماية المشددة ----------
    if text_lower in ["تفعيل الحمايه المشدده", "تفعيل الحماية المشددة", "الحماية المشددة", "الحمايه المشدده"]:
        handle_strict_menu(message)
        return

    # ---------- قفل الكل / فتح الكل ----------
    if text_lower in ["قفل الكل", "قفل لكل"]:
        if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 8:
            reply_no_permission(message, "Dev²")
            return
        set_group_setting(chat_id, "lock_all_commands", 1)
        bot.reply_to(message, "• تم قفل كل الأوامر")
        return
    if text_lower in ["فتح الكل", "فتح لكل"]:
        if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 8:
            reply_no_permission(message, "Dev²")
            return
        set_group_setting(chat_id, "lock_all_commands", 0)
        bot.reply_to(message, "• تم فتح كل الأوامر")
        return

    # ---------- قفل/فتح اللغات ----------
    if text_lower in ["قفل اللغات", "فتح اللغات"]:
        if not check_command_permission(user_id, chat_id, "اللغات", 3):
            reply_no_permission(message, "مدير")
            return
        if text_lower.startswith("قفل"):
            set_group_setting(chat_id, "languages", 0)
            bot.reply_to(message, "• تم قفل اللغات\n(مسموح عربي وإنجليزي فقط)")
        else:
            set_group_setting(chat_id, "languages", 1)
            bot.reply_to(message, "• تم فتح اللغات")
        return

    # ---------- منع كلمة / الغاء منع ----------
    if text_lower == "منع" or text_lower.startswith("منع "):
        if not check_command_permission(user_id, chat_id, "منع", 3):
            reply_no_permission(message, "مدير")
            return
        word = ""
        if message.reply_to_message:
            word = (message.reply_to_message.text or message.reply_to_message.caption or "").strip()
        if not word and text_lower.startswith("منع "):
            word = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        # أول كلمة فقط لو رد على جملة طويلة؟ نخلي النص كامل أو أول 40 حرف
        if not word:
            bot.reply_to(message, "• رد على رسالة فيها الكلمة واكتب: منع\nأو: منع الكلمة")
            return
        # لو الرسالة طويلة خذ أول سطر/كلمة ذات معنى
        word = word.split("\n")[0].strip()
        if len(word) > 60:
            word = word[:60]
        add_banned_word(chat_id, word)
        bot.reply_to(message, f"• تم منع 「{word}」")
        return

    if text_lower.startswith("الغاء منع ") or text_lower.startswith("إلغاء منع "):
        if not check_command_permission(user_id, chat_id, "الغاء منع", 3):
            reply_no_permission(message, "مدير")
            return
        word = text.split(maxsplit=2)
        if len(word) < 3:
            bot.reply_to(message, "• مثال: الغاء منع الكلمة")
            return
        word = word[2].strip()
        n = remove_banned_word(chat_id, word)
        if n:
            bot.reply_to(message, f"• تم إلغاء منع 「{word}」")
        else:
            bot.reply_to(message, f"• 「{word}」 مو في قائمة المنع")
        return
    if text_lower in ["الكلمات الممنوعة", "قائمة المنع"]:
        words = get_banned_words(chat_id)
        if not words:
            bot.reply_to(message, "• مافيه كلمات ممنوعة")
        else:
            bot.reply_to(message, "• الكلمات الممنوعة:\n" + "\n".join(f"• {w}" for w in words[:50]))
        return

    # ---------- تصفير المتفاعلين ----------
    if text_lower in ["تصفير المتفاعلين", "تصفير التفاعل"]:
        if not check_command_permission(user_id, chat_id, "تصفير المتفاعلين", 5):
            reply_no_permission(message, "مالك اساسي")
            return
        n = clear_chat_interactions(chat_id)
        bot.reply_to(message, f"• تم تصفير المتفاعلين\n• انصفر ({n}) سجل\n• الحساب يبدأ من جديد")
        return

    # ---------- إحصائيات عامة ----------
    if text_lower in ["احصائيات عامة", "إحصائيات عامة", "احصائيات", "إحصائيات"]:
        handle_general_stats(message)
        return

    # ---------- مسح رسايلي / رسايله ----------
    if text_lower in ["مسح رسايلي", "مسح رسائلي"]:
        handle_delete_user_messages(message, message.from_user.id, mine=True)
        return
    if text_lower in ["مسح رسايله", "مسح رسائله"]:
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: مسح رسايله")
            return
        handle_delete_user_messages(message, target.id, mine=False)
        return


    # ---------- تعديل الرتبة ----------
    if text_lower in ["تعديل الرتبه", "تعديل الرتبة"]:
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص واكتب: تعديل الرتبه")
            return
        if not _is_dev_user(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 5:
            reply_no_permission(message, "مالك اساسي")
            return
        user_states[user_id] = {
            "state": "edit_rank_name",
            "chat_id": chat_id,
            "target_id": target.id,
        }
        bot.reply_to(message, "• وش تبي تخلي اسم الرتبه؟")
        return
    if text_lower in ["الغاء التعديل", "إلغاء التعديل"]:
        target = extract_target(message)
        if not target:
            bot.reply_to(message, "• رد على الشخص واكتب: الغاء التعديل")
            return
        if not _is_dev_user(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 5:
            reply_no_permission(message, "مالك اساسي")
            return
        clear_custom_rank_name(target.id, chat_id)
        bot.reply_to(message, f"• تم إلغاء التعديل\n• رتبته الآن: {get_rank_name(get_user_rank(target.id, chat_id))}")
        return

    # ---------- توثيق القروب ----------
    if text_lower in ["توثيق القروب", "توثيق"]:
        if not _is_dev_user(user_id):
            bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        set_group_setting(chat_id, "verified", 1)
        bot.reply_to(message, "• تم توثيق القروب ✓")
        return
    if text_lower in ["الغاء التوثيق", "إلغاء التوثيق"]:
        if not _is_dev_user(user_id):
            bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        set_group_setting(chat_id, "verified", 0)
        bot.reply_to(message, "• تم إلغاء توثيق القروب")
        return
    if text_lower == "طلب توثيق":
        try:
            chat = bot.get_chat(chat_id)
            title = chat.title or str(chat_id)
            link = ""
            try:
                link = bot.export_chat_invite_link(chat_id)
            except Exception:
                link = "ما قدرت أجيب الرابط"
            bot.send_message(
                OWNER_ID,
                f"• طلب توثيق\n"
                f"• القروب: {title}\n"
                f"• الايدي: <code>{chat_id}</code>\n"
                f"• من: {get_user_mention(message.from_user)}\n"
                f"• الرابط: {link}\n\n"
                f"للتوثيق: روح القروب واكتب\n<code>توثيق القروب</code>"
            )
        except Exception:
            pass
        bot.reply_to(message, "• تم إرسال طلب التوثيق للمطور")
        return
    if text_lower == "المالك":
        handle_group_owner_cmd(message)
        return

    # ---------- الاوامر ----------
    if text_lower in ["الاوامر", "الأوامر", "اوامر", "أوامر"]:
        send_commands_menu(message)
        return
    if text_lower in ["م1", "م 1", "1."]:
        send_lock_commands_help(message)
        return
    if text_lower in ["م2", "م 2", "2."]:
        send_ranks_commands_help(message)
        return
    if text_lower in ["م3", "م 3", "3."]:
        send_manage_commands_help(message)
        return
    if text_lower in ["م4", "م 4", "4."]:
        send_fun_commands_help(message)
        return
    if text_lower in ["م5", "م 5", "5."]:
        send_dev_commands_help(message)
        return

    # ---------- ردود البوت ----------
    if text_lower in ["قفل ردود البوت", "فتح ردود البوت"]:
        if not check_command_permission(user_id, chat_id, "ردود البوت", 3):
            reply_no_permission(message, "مدير")
            return
        if text_lower.startswith("قفل"):
            set_group_setting(chat_id, "bot_replies", 0)
            bot.reply_to(message, "• تم قفل ردود البوت")
        else:
            set_group_setting(chat_id, "bot_replies", 1)
            bot.reply_to(message, "• تم فتح ردود البوت")
        return

    if int(get_group_setting(chat_id, "bot_replies", 1) or 0) == 1:
        if text_lower == "بوت":
            bot.reply_to(message, random.choice([
                "شتبي",
                "هلا",
                "طيب ؟",
                "عيوني ؟",
                "الله يرحم جدك يوم كان يحسب البوت اكله",
            ]))
            return
        if text_lower in ["احبك", "أحبك", "احبكِ", "أحبكِ"]:
            bot.reply_to(message, "اعشقك")
            return
        if text_lower in ["تعال خاص", "تعالي خاص", "تعالو خاص", "تعالو خاص"] or text_lower.startswith("تعال خاص"):
            bot.reply_to(message, "وش في بالخاص")
            return

    # ---------- بنك ----------
    if text_lower in ["اضف حساب بنكي", "أضف حساب بنكي"]:
        user_states[user_id] = {"state": "bank_name", "chat_id": chat_id}
        bot.reply_to(message, "• وش تبي يكون اسم حسابك البنكي؟\nمثال: الراجحي | الأهلي | الإنماء")
        return
    if text_lower in ["راتبي", "راتب"]:
        ensure_bank(user_id, chat_id)
        gain = random.randint(500, 5000)
        bal = add_balance(user_id, chat_id, gain)
        bot.reply_to(message, f"• راتبك: {gain:,}\n• رصيدك الحين: {bal:,}")
        return
    if text_lower in ["فلوسي", "رصيدي", "فلوسي؟"]:
        bal = get_balance(user_id, chat_id)
        row = get_bank(user_id, chat_id)
        name = row["bank_name"] if row else "ما عندك حساب"
        bot.reply_to(message, f"• البنك: {name}\n• فلوسك: {bal:,}")
        return
    if text_lower.startswith("مضاربه ") or text_lower.startswith("مضاربة "):
        handle_gamble(message, text, 0.5, "مضاربة")
        return
    if text_lower.startswith("حظ "):
        handle_gamble(message, text, 1.0, "حظ")
        return
    if text_lower.startswith("استثمار ") or text_lower.startswith("استثمر "):
        handle_invest(message, text)
        return

    # ---------- زواج ----------
    if text_lower.startswith("زواج ") or text_lower == "زواج":
        handle_marriage(message, text)
        return
    if text_lower in ["زوجتي", "زوجاتي"]:
        handle_my_wives(message)
        return
    if text_lower in ["خلع"] or text_lower.startswith("خلع "):
        handle_khula(message)
        return
    if text_lower.startswith("طلاق "):
        handle_divorce(message, text)
        return
    if text_lower == "زوجني":
        handle_random_marry(message)
        return

    # ---------- ألعاب ----------
    if text_lower in ["الجاسوس", "لعبة الجاسوس", "لعبه الجاسوس"]:
        handle_spy_start(message)
        return
    if text_lower in ["حجر ورقه", "حجر ورقة", "حجره ورقه مقص", "حجرة ورقة مقص"]:

        handle_rps_start(message)
        return
    if text_lower in ["اكس او", "أكس أو", "x o", "xo"]:
        handle_xo_start(message)
        return
    if text_lower == "كت":
        handle_kat(message)
        return




def handle_general_stats(message):
    user_id = message.from_user.id
    if not _is_dev_user(user_id) and get_rank_level(get_user_rank(user_id, message.chat.id)) < 5:
        # في القروب: إحصائيات بسيطة، عامة للمطور
        pass
    try:
        users = get_all_bot_users()
        n_users = len(users) if users else 0
    except Exception:
        n_users = 0
    try:
        n_groups = count_groups()
        n_ranked = count_ranked_users()
    except Exception:
        n_groups = 0
        n_ranked = 0
    text = (
        "• إحصائيات عامة\n"
        "━━━━━━━━━━\n"
        f"• القروبات: {n_groups}\n"
        f"• مستخدمي الإذاعة: {n_users}\n"
        f"• أصحاب الرتب: {n_ranked}\n"
    )
    if _is_dev_user(user_id):
        bot.reply_to(message, text)
    else:
        # إحصائيات القروب فقط لغير Dev
        chat_id = message.chat.id
        try:
            muted = get_muted_count(chat_id)
        except Exception:
            muted = 0
        bot.reply_to(message,
            f"• إحصائيات القروب\n"
            f"• المكتومين: {muted}\n"
        )

def handle_delete_user_messages(message, target_id: int, mine: bool = False):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not mine:
        if not check_command_permission(user_id, chat_id, "مسح رسايله", 3):
            reply_no_permission(message, "مدير")
            return
        if is_owner(target_id):
            bot.reply_to(message, "• ما تقدر تمسح رسايل المطور")
            return
    ids = get_tracked_messages(chat_id, target_id, limit=300)
    if not ids:
        bot.reply_to(message, "• ما عندي رسايل محفوظة لهذا الشخص\n(البوت يحذف اللي يتابعها بعد التشغيل)")
        return
    status = bot.reply_to(message, f"• جاري المسح... ({len(ids)})")
    deleted = 0
    for mid in ids:
        try:
            bot.delete_message(chat_id, mid)
            deleted += 1
        except Exception:
            pass
    clear_tracked_messages(chat_id, target_id)
    try:
        bot.edit_message_text(f"• تم مسح ({deleted}) رسالة", chat_id, status.message_id)
    except Exception:
        bot.reply_to(message, f"• تم مسح ({deleted}) رسالة")


# ====================== ترفيه وألعاب وقوائم ======================

def _cmds_home_text():
    return (
        "• أهلا بك عزيزي في قائمة الأوامر :\n"
        "━━━━━━━━━━━━━━━━\n"
        "- م 𝟭 ↤︎ أوامر القفل والفتح\n"
        "- م 𝟮 ↤︎ أوامر الرتب\n"
        "- م 𝟯 ↤︎ أوامر إدارة القروب وإعداداته\n"
        "- م 𝟰 ↤︎ أوامر التسلية والخدمية\n"
        "- م 𝟱 ↤︎ أوامر المطورين\n"
        "━━━━━━━━━━━━━━━━"
    )

def _cmds_page_text(page: int) -> str:
    pages = {
        1: (
            "• أهلا بك عزيزي في قسم القفل | الفتح\n"
            "━━━━━━━━━━━━━━━\n\n"
            "• قفل - فتح ↤ الكل\n"
            "• قفل - فتح ↤ الاباحي\n"
            "• قفل - فتح ↤ الوسائط\n"
            "• قفل - فتح ↤ الانجليزي\n"
            "• قفل - فتح ↤ الملصقات\n"
            "• قفل - فتح ↤ الملصقات المميزة\n"
            "• قفل - فتح ↤ الشات\n"
            "• قفل - فتح ↤ الصور\n"
            "• قفل - فتح ↤ الروابط\n"
            "• قفل - فتح ↤ التشويش\n"
            "• قفل - فتح ↤ التوجيه\n"
            "• قفل - فتح ↤ التعديل\n"
            "• قفل - فتح ↤ الصوت\n"
            "• قفل - فتح ↤ السب\n"
            "• قفل - فتح ↤ الملفات\n"
            "• قفل - فتح ↤ البوتات\n"
            "• قفل - فتح ↤ التكرار\n"
            "• قفل - فتح ↤ الارقام\n"
            "• قفل - فتح ↤ القنوات\n"
            "• قفل - فتح ↤ المخدرات\n"
            "• قفل - فتح ↤ اللغات\n"
            "• قفل - فتح ↤ الترحيب\n"
            "• منع | الغاء منع | الكلمات الممنوعة\n"
        ),
        2: (
            "• أهلا بك عزيزي في قسم الرتب\n"
            "━━━━━━━━━━━━━━━\n\n"
            "• رفع / تنزيل D ↤ Dev\n"
            "• رفع / تنزيل Dev ↤ Dev²\n"
            "• رفع / تنزيل MY ↤ Myth🎖\n"
            "• رفع / تنزيل M ↤ Myth\n"
            "• رفع / تنزيل مالك اساسي\n"
            "• رفع / تنزيل مالك\n"
            "• رفع / تنزيل مدير\n"
            "• رفع / تنزيل مميز\n"
            "• رتبتي | رتبته\n"
            "• تعديل الرتبه | الغاء التعديل\n"
            "• قائمة الرتب\n"
            "• رفع مشرف | تنزيل مشرف\n"
        ),
        3: (
            "• أهلا بك عزيزي في قسم الإدارة\n"
            "━━━━━━━━━━━━━━━\n\n"
            "• كتم | الغاء الكتم | المكتومين\n"
            "• حظر | الغاء الحظر | المحظورين\n"
            "• تقييد | الغاء التقييد\n"
            "• تحذير | مسح تحذيراته\n"
            "• رفع القيود\n"
            "• تثبيت | الغاء التثبيت\n"
            "• تنظيف الشات | 1-6\n"
            "• تفعيل / تعطيل التنظيف التلقائي\n"
            "• اخفاء / اظهار رساله التنظيف\n"
            "• مسح رسايلي | مسح رسايله\n"
            "• إحصائيات عامة\n"
            "• تصفير المتفاعلين\n"
            "• قفل / فتح الترحيب\n"
            "• الرابط | استثناء\n"
            "• تفعيل الحماية | تعطيل الحماية\n"
            "• الحماية المشددة\n"
        ),
        4: (
            "• أهلا بك عزيزي في قسم التسلية\n"
            "━━━━━━━━━━━━━━━\n\n"
            "• بوت\n"
            "• اضف حساب بنكي | راتبي | فلوسي\n"
            "• مضاربه [رقم] | حظ [رقم] | استثمار [رقم]\n"
            "• زواج [مبلغ] | زوجتي | خلع | طلاق 1-4 | زوجني\n"
            "• الجاسوس | حجر ورقه | اكس او | كت\n"
            "• يوت | بحث\n"
            "• اهمس (نص/فويس) | ايدي | كشف\n"
            "• المالك | طلب توثيق\n"
        ),
        5: (
            "• أهلا بك عزيزي في قسم المطورين\n"
            "━━━━━━━━━━━━━━━\n\n"
            "• اذاعه\n"
            "• كتم عام | مسح المكتومين عام\n"
            "• قفل الكل | فتح الكل\n"
            "• قفل امر | فتح امر\n"
            "• المطور\n"
            "• توثيق القروب | الغاء التوثيق\n"
            "• لوحة (بالخاص)\n"
        ),
        6: (
            "• أهلا بك عزيزي في قسم الإعدادات\n"
            "━━━━━━━━━━━━━━━\n\n"
            "• تفعيل / تعطيل الحماية\n"
            "• تفعيل الحماية المشددة\n"
            "• قفل / فتح لكل نوع (روابط، ملصقات...)\n"
            "• قفل امر [اسم الأمر]\n"
            "• فتح امر [اسم الأمر]\n"
            "• قفل الكل | فتح الكل\n"
        ),
    }
    return pages.get(page, _cmds_home_text())

def _cmds_nav_markup(page: int):
    """أزرار: رجوع | التالي | إلغاء + أزرار Dev والإعدادات في الصفحة الرئيسية"""
    markup = InlineKeyboardMarkup(row_width=3)
    if page == 0:
        # الصفحة الرئيسية
        markup.add(
            btn("1", style="primary", callback_data="cmds_page_1"),
            btn("2", style="primary", callback_data="cmds_page_2"),
        )
        markup.add(
            btn("3", style="primary", callback_data="cmds_page_3"),
            btn("4", style="primary", callback_data="cmds_page_4"),
        )
        # كبار وتحت بعض
        markup.add(btn("أوامر Dev", style="success", callback_data="cmds_page_5"))
        markup.add(btn("الإعدادات", style="danger", callback_data="cmds_page_6"))
        markup.add(
            btn("التالي", style="primary", callback_data="cmds_next_0"),
            btn("رجوع", style="primary", callback_data="cmds_prev_0"),
        )
        markup.add(btn("إلغاء", style="danger", callback_data="cmds_cancel"))
    else:
        prev_p = page - 1 if page > 1 else 6
        next_p = page + 1 if page < 6 else 1
        markup.add(
            btn("التالي", style="primary", callback_data=f"cmds_page_{next_p}"),
            btn("رجوع", style="primary", callback_data=f"cmds_page_{prev_p}"),
        )
        markup.add(btn("إلغاء", style="danger", callback_data="cmds_cancel"))
        markup.add(btn("القائمة الرئيسية", style="success", callback_data="cmds_home"))
    return markup

def send_commands_menu(message):
    bot.reply_to(message, _cmds_home_text(), reply_markup=_cmds_nav_markup(0))

def send_lock_commands_help(message):
    bot.reply_to(message, _cmds_page_text(1), reply_markup=_cmds_nav_markup(1))

def send_ranks_commands_help(message):
    bot.reply_to(message, _cmds_page_text(2), reply_markup=_cmds_nav_markup(2))

def send_manage_commands_help(message):
    bot.reply_to(message, _cmds_page_text(3), reply_markup=_cmds_nav_markup(3))

def send_fun_commands_help(message):
    bot.reply_to(message, _cmds_page_text(4), reply_markup=_cmds_nav_markup(4))

def send_dev_commands_help(message):
    bot.reply_to(message, _cmds_page_text(5), reply_markup=_cmds_nav_markup(5))

@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("cmds_"))
def cmds_menu_callback(call):
    data = call.data
    chat_id = call.message.chat.id
    mid = call.message.message_id

    if data == "cmds_cancel":
        bot.answer_callback_query(call.id)
        try:
            bot.delete_message(chat_id, mid)
        except Exception:
            try:
                bot.edit_message_text("• تم الإلغاء", chat_id, mid)
            except Exception:
                pass
        return

    if data == "cmds_home":
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(_cmds_home_text(), chat_id, mid, reply_markup=_cmds_nav_markup(0))
        except Exception:
            pass
        return

    # تنقل من الصفحة الرئيسية بالأسهم: التالي = صفحة 1، رجوع = صفحة 6
    if data == "cmds_next_0":
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(_cmds_page_text(1), chat_id, mid, reply_markup=_cmds_nav_markup(1))
        except Exception:
            pass
        return
    if data == "cmds_prev_0":
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(_cmds_page_text(6), chat_id, mid, reply_markup=_cmds_nav_markup(6))
        except Exception:
            pass
        return

    if data.startswith("cmds_page_"):
        try:
            page = int(data.replace("cmds_page_", ""))
        except Exception:
            page = 1
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(_cmds_page_text(page), chat_id, mid, reply_markup=_cmds_nav_markup(page))
        except Exception:
            pass
        return

    # توافق قديم
    bot.answer_callback_query(call.id)
    mapping = {"cmds_1": 1, "cmds_2": 2, "cmds_3": 3, "cmds_4": 4, "cmds_5": 5, "cmds_settings": 6}
    if data in mapping:
        page = mapping[data]
        try:
            bot.edit_message_text(_cmds_page_text(page), chat_id, mid, reply_markup=_cmds_nav_markup(page))
        except Exception:
            pass

def handle_gamble(message, text, mult_on_win, label):
    chat_id = message.chat.id
    user_id = message.from_user.id
    parts = text.split()
    amount = None
    if len(parts) >= 2:
        if parts[1] in ["فلوسي", "كل"]:
            amount = get_balance(user_id, chat_id)
        else:
            try:
                amount = int(parts[1].replace(",", ""))
            except Exception:
                amount = None
    if not amount or amount <= 0:
        bot.reply_to(message, f"• اكتب المبلغ\nمثال: {label} 1000")
        return
    bal = get_balance(user_id, chat_id)
    if amount > bal:
        bot.reply_to(message, "• ما عندك فلوس كافية")
        return
    win = random.choice([True, False])
    if win:
        gain = int(amount * mult_on_win)
        new_bal = add_balance(user_id, chat_id, gain)
        bot.reply_to(message, f"• ربحت {label}!\n• ربحت: {gain:,}\n• رصيدك: {new_bal:,}")
    else:
        new_bal = add_balance(user_id, chat_id, -amount)
        bot.reply_to(message, f"• خسرت {label}\n• خسرت: {amount:,}\n• رصيدك: {new_bal:,}")

def handle_invest(message, text):
    chat_id = message.chat.id
    user_id = message.from_user.id
    parts = text.split()
    amount = None
    if len(parts) >= 2:
        if parts[1] in ["فلوسي", "كل"]:
            amount = get_balance(user_id, chat_id)
        else:
            try:
                amount = int(parts[1].replace(",", ""))
            except Exception:
                amount = None
    if not amount or amount <= 0:
        bot.reply_to(message, "• مثال: استثمار 1000")
        return
    bal = get_balance(user_id, chat_id)
    if amount > bal:
        bot.reply_to(message, "• ما عندك فلوس كافية")
        return
    pct = random.choice([0.25, 0.50, 0.75])
    gain = int(amount * pct)
    new_bal = add_balance(user_id, chat_id, gain)
    bot.reply_to(message, f"• استثمار ناجح ({int(pct*100)}%)\n• ربحت: {gain:,}\n• رصيدك: {new_bal:,}")

def handle_marriage(message, text):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص واكتب: زواج 5000")
        return
    if target.id == user_id:
        bot.reply_to(message, "• ما تقدر تتزوج نفسك")
        return
    parts = text.split()
    price = 0
    for p in parts[1:]:
        try:
            price = int(p.replace(",", ""))
            break
        except Exception:
            continue
    if price <= 0:
        bot.reply_to(message, "• حط مبلغ الزواج\nمثال: زواج 3000")
        return
    bal = get_balance(user_id, chat_id)
    if price > bal:
        bot.reply_to(message, "• ما عندك فلوس كافية")
        return
    wives = get_marriages(user_id, chat_id)
    if len(wives) >= 4:
        bot.reply_to(message, "• عندك 4 زوجات خلاص")
        return
    add_balance(user_id, chat_id, -price)
    slot = add_marriage(chat_id, user_id, target.id, price)
    if not slot:
        add_balance(user_id, chat_id, price)
        bot.reply_to(message, "• ما قدرت أتم الزواج")
        return
    bot.reply_to(
        message,
        f"• تم الزواج\n"
        f"• زوجتك ↤︎「 {get_user_mention(target)} 」\n"
        f"• المهر: {price:,}\n"
        f"• الزوجة رقم: {slot}"
    )

def handle_my_wives(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    wives = get_marriages(user_id, chat_id)
    if not wives:
        bot.reply_to(message, "• ما عندك زوجات")
        return
    lines = ["• زوجاتك:"]
    for w in wives:
        try:
            u = bot.get_chat_member(chat_id, w["wife_id"]).user
            name = get_user_mention(u)
        except Exception:
            name = str(w["wife_id"])
        lines.append(f"• {w['slot']} ↤︎ {name} | المهر {w['price']:,}")
    bot.reply_to(message, "\n".join(lines))

def handle_khula(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على زوجك/زوجتك واكتب خلع")
        return
    # يفك الزواج من الطرفين
    remove_marriage_partner(chat_id, user_id, target.id)
    remove_marriage_partner(chat_id, target.id, user_id)
    bot.reply_to(message, f"• تم الخلع من {get_user_mention(target)}")

def handle_divorce(message, text):
    chat_id = message.chat.id
    user_id = message.from_user.id
    # طلاق 1 / طلاق الزوجه الاوله
    slot = None
    m = re.search(r"([1-4])", text)
    if m:
        slot = int(m.group(1))
    mapping = {"الاوله": 1, "الأولى": 1, "الثانيه": 2, "الثانية": 2, "الثالثه": 3, "الثالثة": 3, "الرابعه": 4, "الرابعة": 4}
    for k, v in mapping.items():
        if k in text:
            slot = v
    if not slot:
        bot.reply_to(message, "• مثال: طلاق 1  أو  طلاق الزوجه الثانيه")
        return
    wives = get_marriages(user_id, chat_id)
    wife = None
    for w in wives:
        if w["slot"] == slot:
            wife = w
            break
    if not wife:
        bot.reply_to(message, "• ما عندك زوجة بهالرقم")
        return
    remove_marriage_slot(chat_id, user_id, slot)
    try:
        u = bot.get_chat_member(chat_id, wife["wife_id"]).user
        name = get_user_mention(u)
    except Exception:
        name = str(wife["wife_id"])
    bot.reply_to(message, f"• طلقتك من {name}")

def handle_random_marry(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    top = get_top_interactors(chat_id, 50)
    candidates = [r["user_id"] for r in top if r["user_id"] != user_id]
    if not candidates:
        bot.reply_to(message, "• ما لقيت أحد بالقروب")
        return
    pick = random.choice(candidates)
    try:
        u = bot.get_chat_member(chat_id, pick).user
        bot.reply_to(message, f"• زوجتك\n{get_user_mention(u)}")
    except Exception:
        bot.reply_to(message, f"• زوجتك\n<code>{pick}</code>")


# ====================== لعبة الجاسوس ======================

SPY_WORDS = [
    "مطعم", "مدرسة", "مستشفى", "مطار", "شاطئ", "ملعب", "مسجد", "سوق",
    "قهوة", "حديقة", "سينما", "مكتبة", "مزرعة", "قصر", "جبل", "بحر",
    "قطار", "حافلة", "سفينة", "طائرة", "مطبخ", "غرفة نوم", "مكتب",
    "صالون حلاقة", "مغسلة", "مخبز", "صيدلية", "مركز شرطة", "محكمة",
]

def handle_spy_start(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    # لو فيه لعبة جارية بنفس القروب
    g = spy_games.get(chat_id)
    if g and g.get("phase") in ("lobby", "discuss", "vote"):
        bot.reply_to(message, "• فيه لعبة جاسوس شغالة الحين\n• انتظروا تخلص أو اضغطوا انضم")
        # أعد إرسال زر الانضمام
        if g.get("phase") == "lobby":
            _spy_send_lobby(chat_id, g)
        return

    spy_games[chat_id] = {
        "phase": "lobby",  # lobby | discuss | vote | done
        "host": user_id,
        "players": {},  # user_id -> name
        "spy_id": None,
        "word": None,
        "votes": {},  # voter_id -> target_id
        "msg_id": None,
    }
    # المضيف ينضم تلقائي
    name = get_user_name(message.from_user)
    spy_games[chat_id]["players"][user_id] = name
    _spy_send_lobby(chat_id, spy_games[chat_id], reply_to=message.message_id)


def _spy_send_lobby(chat_id, g, reply_to=None):
    n = len(g["players"])
    names = "\n".join([f"• {nm}" for nm in g["players"].values()]) or "• لا أحد بعد"
    text = (
        "• لعبة الجاسوس\n"
        f"• اللاعبين ({n}):\n{names}\n\n"
        "• الحد الأدنى 4 لاعبين — والعدد مفتوح\n"
        "• اضغط انضم للعبة\n"
        "• بعد 4 أو أكثر المضيف يضغط بدء"
    )
    markup = InlineKeyboardMarkup()
    markup.add(btn("اضغط للعبه", style="success", callback_data=f"spy_join_{chat_id}"))
    if n >= 4:
        markup.add(btn("بدء اللعبة", style="primary", callback_data=f"spy_start_{chat_id}"))
    markup.add(btn("إلغاء", style="danger", callback_data=f"spy_cancel_{chat_id}"))
    try:
        if g.get("msg_id"):
            bot.edit_message_text(text, chat_id, g["msg_id"], reply_markup=markup)
            return
    except Exception:
        pass
    try:
        if reply_to:
            msg = bot.send_message(chat_id, text, reply_markup=markup, reply_to_message_id=reply_to)
        else:
            msg = bot.send_message(chat_id, text, reply_markup=markup)
        g["msg_id"] = msg.message_id
    except Exception:
        pass


def _spy_begin(chat_id):
    g = spy_games.get(chat_id)
    if not g or len(g["players"]) < 4:
        return
    # كل المنضمين (4 فأكثر)
    pids = list(g["players"].keys())
    g["word"] = random.choice(SPY_WORDS)
    g["spy_id"] = random.choice(pids)
    g["phase"] = "discuss"
    g["votes"] = {}

    # أرسل الكلمة بالخاص
    for pid in pids:
        try:
            if pid == g["spy_id"]:
                bot.send_message(pid, "• أنت الجاسوس 🕵️\n• ما عندك كلمة\n• حاول تندمج وما تنكشف")
            else:
                bot.send_message(pid, f"• كلمتك السرية: 「 {g['word']} 」\n• لا تقولها مباشرة\n• لقّطوا الجاسوس")
        except Exception:
            # لو ما يقدر يرسل خاص
            try:
                bot.send_message(chat_id, f"• {g['players'][pid]} افتح الخاص مع البوت عشان توصلك الكلمة")
            except Exception:
                pass

    # أزرار التصويت بأسماء اللاعبين
    markup = InlineKeyboardMarkup(row_width=2)
    for pid, nm in g["players"].items():
        markup.add(btn(nm[:20], style="primary", callback_data=f"spy_vote_{chat_id}_{pid}"))
    markup.add(btn("إنهاء وكشف النتيجة", style="danger", callback_data=f"spy_reveal_{chat_id}"))

    text = (
        "• بدأت لعبة الجاسوس\n"
        "• تم إرسال الكلمة بالخاص\n"
        "• ناقشوا بالشات بدون ذكر الكلمة\n"
        "• بعد النقاش صوّتوا على الجاسوس من الأزرار تحت"
    )
    try:
        if g.get("msg_id"):
            bot.edit_message_text(text, chat_id, g["msg_id"], reply_markup=markup)
        else:
            msg = bot.send_message(chat_id, text, reply_markup=markup)
            g["msg_id"] = msg.message_id
    except Exception:
        msg = bot.send_message(chat_id, text, reply_markup=markup)
        g["msg_id"] = msg.message_id


@bot.callback_query_handler(func=lambda c: c.data.startswith("spy_"))
def spy_callbacks(call):
    data = call.data
    parts = data.split("_")
    # spy_join_{chat} | spy_start_{chat} | spy_cancel_{chat}
    # spy_vote_{chat}_{target} | spy_reveal_{chat}
    try:
        action = parts[1]
        chat_id = int(parts[2])
    except Exception:
        bot.answer_callback_query(call.id, "خطأ", show_alert=True)
        return

    g = spy_games.get(chat_id)
    if not g and action != "join":
        bot.answer_callback_query(call.id, "ما فيه لعبة", show_alert=True)
        return

    uid = call.from_user.id
    name = get_user_name(call.from_user)

    if action == "join":
        if not g or g.get("phase") != "lobby":
            bot.answer_callback_query(call.id, "ما فيه غرفة انضمام", show_alert=True)
            return
        if uid in g["players"]:
            bot.answer_callback_query(call.id, "أنت منضم أصلاً")
            return
        g["players"][uid] = name
        bot.answer_callback_query(call.id, "تم انضمامك")
        _spy_send_lobby(chat_id, g)
        return

    if action == "start":
        if not g or g.get("phase") != "lobby":
            bot.answer_callback_query(call.id, "ما فيه لوبي", show_alert=True)
            return
        if uid != g.get("host") and not is_owner(uid):
            bot.answer_callback_query(call.id, "بس المضيف يقدر يبدأ", show_alert=True)
            return
        if len(g["players"]) < 4:
            bot.answer_callback_query(call.id, "لازم 4 لاعبين على الأقل", show_alert=True)
            return
        bot.answer_callback_query(call.id, "بدأت")
        _spy_begin(chat_id)
        return

    if action == "cancel":
        if not g:
            bot.answer_callback_query(call.id, "ما فيه لعبة")
            return
        if uid != g.get("host") and not is_owner(uid) and get_rank_level(get_user_rank(uid, chat_id)) < 3:
            bot.answer_callback_query(call.id, "ما تقدر تلغي", show_alert=True)
            return
        spy_games.pop(chat_id, None)
        bot.answer_callback_query(call.id, "تم الإلغاء")
        try:
            bot.edit_message_text("• تم إلغاء لعبة الجاسوس", chat_id, call.message.message_id)
        except Exception:
            pass
        return

    if action == "vote":
        if not g or g.get("phase") not in ("discuss", "vote"):
            bot.answer_callback_query(call.id, "التصويت مو مفتوح", show_alert=True)
            return
        if uid not in g["players"]:
            bot.answer_callback_query(call.id, "أنت مو لاعب", show_alert=True)
            return
        try:
            target = int(parts[3])
        except Exception:
            bot.answer_callback_query(call.id, "هدف غلط", show_alert=True)
            return
        if target not in g["players"]:
            bot.answer_callback_query(call.id, "هذا مو لاعب", show_alert=True)
            return
        if target == uid:
            bot.answer_callback_query(call.id, "ما تصوت على نفسك", show_alert=True)
            return
        g["phase"] = "vote"
        g["votes"][uid] = target
        bot.answer_callback_query(call.id, f"صوّت على {g['players'].get(target, target)}")
        # تحديث عدد الأصوات
        counts = {}
        for t in g["votes"].values():
            counts[t] = counts.get(t, 0) + 1
        lines = [f"• {g['players'][pid]}: {counts.get(pid, 0)}" for pid in g["players"]]
        voted = len(g["votes"])
        total = len(g["players"])
        markup = InlineKeyboardMarkup(row_width=2)
        for pid, nm in g["players"].items():
            markup.add(btn(nm[:20], style="primary", callback_data=f"spy_vote_{chat_id}_{pid}"))
        markup.add(btn("إنهاء وكشف النتيجة", style="danger", callback_data=f"spy_reveal_{chat_id}"))
        text = (
            "• التصويت على الجاسوس\n"
            f"• صوّتوا: {voted}/{total}\n\n"
            + "\n".join(lines)
        )
        try:
            bot.edit_message_text(text, chat_id, call.message.message_id, reply_markup=markup)
        except Exception:
            pass
        # لو الكل صوّت كشف تلقائي
        if voted >= total:
            _spy_reveal(chat_id, call.message.message_id)
        return

    if action == "reveal":
        if not g:
            bot.answer_callback_query(call.id, "ما فيه لعبة")
            return
        if uid not in g["players"] and uid != g.get("host") and not is_owner(uid):
            bot.answer_callback_query(call.id, "مو لك", show_alert=True)
            return
        bot.answer_callback_query(call.id, "النتيجة")
        _spy_reveal(chat_id, call.message.message_id)
        return


def _spy_reveal(chat_id, msg_id=None):
    g = spy_games.get(chat_id)
    if not g:
        return
    spy_id = g.get("spy_id")
    spy_name = g["players"].get(spy_id, str(spy_id))
    word = g.get("word", "?")
    # عد الأصوات
    counts = {}
    for t in g.get("votes", {}).values():
        counts[t] = counts.get(t, 0) + 1
    top = None
    top_n = -1
    for pid, n in counts.items():
        if n > top_n:
            top_n = n
            top = pid
    if top is None:
        result = "• ما أحد صوّت"
        win = ""
    elif top == spy_id:
        result = f"• الأكثر أصواتاً: {g['players'].get(top, top)} ({top_n})\n• تم كشف الجاسوس ✓"
        win = "• فاز المدنيون 👥"
    else:
        result = f"• الأكثر أصواتاً: {g['players'].get(top, top)} ({top_n})\n• ما انكشف الجاسوس"
        win = "• فاز الجاسوس 🕵️"

    text = (
        "• نتيجة لعبة الجاسوس\n"
        f"• الجاسوس كان: {spy_name}\n"
        f"• الكلمة كانت: 「 {word} 」\n\n"
        f"{result}\n{win}"
    )
    try:
        if msg_id:
            bot.edit_message_text(text, chat_id, msg_id)
        else:
            bot.send_message(chat_id, text)
    except Exception:
        try:
            bot.send_message(chat_id, text)
        except Exception:
            pass
    spy_games.pop(chat_id, None)



def handle_rps_start(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    gid = f"{chat_id}_{user_id}_{message.message_id}"
    rps_games[gid] = {"p1": user_id, "p1_choice": None, "p2": None, "p2_choice": None, "chat_id": chat_id}
    markup = InlineKeyboardMarkup(row_width=3)
    markup.add(
        btn("حجر", callback_data=f"rps_{gid}_حجر"),
        btn("ورقة", callback_data=f"rps_{gid}_ورقة"),
        btn("مقص", callback_data=f"rps_{gid}_مقص"),
    )
    bot.reply_to(message, "• حجر ورقة مقص\n• اختر أنت والخصم من الأزرار", reply_markup=markup)

@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("rps_"))
def rps_callback(call):
    parts = call.data.split("_")
    # rps_{gid}_{choice} but gid has underscores
    if not call.data.startswith("rps_"):
        return
    rest = call.data[4:]
    # last part is choice
    for choice in ("حجر", "ورقة", "مقص"):
        if rest.endswith("_" + choice):
            gid = rest[: -(len(choice) + 1)]
            break
    else:
        bot.answer_callback_query(call.id, "خطأ")
        return
    game = rps_games.get(gid)
    if not game:
        bot.answer_callback_query(call.id, "انتهت اللعبة", show_alert=True)
        return
    uid = call.from_user.id
    if game["p1_choice"] is None:
        if uid != game["p1"]:
            # أول خصم
            game["p2"] = uid
            game["p2_choice"] = choice
            # انتظر p1
            bot.answer_callback_query(call.id, f"اخترت {choice}")
            bot.edit_message_text(
                f"• حجر ورقة مقص\n• اللاعب الثاني اختار\n• دور الأول",
                call.message.chat.id, call.message.message_id,
                reply_markup=call.message.reply_markup
            )
            return
        game["p1_choice"] = choice
        bot.answer_callback_query(call.id, f"اخترت {choice}")
    else:
        if uid == game["p1"]:
            bot.answer_callback_query(call.id, "اخترت قبل", show_alert=True)
            return
        game["p2"] = uid
        game["p2_choice"] = choice
        bot.answer_callback_query(call.id, f"اخترت {choice}")

    if game["p1_choice"] and game["p2_choice"]:
        c1, c2 = game["p1_choice"], game["p2_choice"]
        if c1 == c2:
            result = "• تعادل"
        elif (c1 == "حجر" and c2 == "مقص") or (c1 == "ورقة" and c2 == "حجر") or (c1 == "مقص" and c2 == "ورقة"):
            result = f"• فاز {get_user_mention(call.from_user) if uid == game['p1'] else 'اللاعب الأول'}"
            # simpler:
            result = "• فاز اللاعب الأول"
            try:
                u1 = bot.get_chat_member(game["chat_id"], game["p1"]).user
                result = f"• فاز {get_user_mention(u1)}"
            except Exception:
                pass
        else:
            result = "• فاز اللاعب الثاني"
            try:
                u2 = bot.get_chat_member(game["chat_id"], game["p2"]).user
                result = f"• فاز {get_user_mention(u2)}"
            except Exception:
                pass
        text = (
            f"• حجر ورقة مقص\n"
            f"• الأول: {c1}\n"
            f"• الثاني: {c2}\n"
            f"{result}"
        )
        try:
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        rps_games.pop(gid, None)

def handle_xo_start(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    board = [" "] * 9
    gid = f"xo_{chat_id}_{message.message_id}"
    xo_games[gid] = {"x": user_id, "o": None, "board": board, "turn": "x", "chat_id": chat_id}
    markup = _xo_markup(gid, board)
    bot.reply_to(
        message,
        f"• اكس او\n• X ↤︎ {get_user_mention(message.from_user)}\n• O ↤︎ ينتظر لاعب\n• دور: X",
        reply_markup=markup
    )

def _xo_markup(gid, board):
    markup = InlineKeyboardMarkup(row_width=3)
    row = []
    for i in range(9):
        label = board[i] if board[i] != " " else "·"
        row.append(btn(label, callback_data=f"xo_{gid}_{i}"))
        if len(row) == 3:
            markup.add(*row)
            row = []
    return markup

def _xo_winner(board):
    lines = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
    for a,b,c in lines:
        if board[a] != " " and board[a] == board[b] == board[c]:
            return board[a]
    if all(x != " " for x in board):
        return "draw"
    return None

@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("xo_xo_"))
def xo_callback(call):
    # data: xo_xo_{chat}_{mid}_{i}
    data = call.data[3:]  # remove first xo_
    # data = xo_{chat}_{mid}_{i}
    try:
        idx = int(data.rsplit("_", 1)[-1])
        gid = data.rsplit("_", 1)[0]
    except Exception:
        bot.answer_callback_query(call.id, "خطأ")
        return
    game = xo_games.get(gid)
    if not game:
        bot.answer_callback_query(call.id, "انتهت اللعبة", show_alert=True)
        return
    uid = call.from_user.id
    if game["o"] is None and uid != game["x"]:
        game["o"] = uid
    if game["turn"] == "x" and uid != game["x"]:
        bot.answer_callback_query(call.id, "دور X", show_alert=True)
        return
    if game["turn"] == "o" and uid != game["o"]:
        bot.answer_callback_query(call.id, "دور O", show_alert=True)
        return
    if game["board"][idx] != " ":
        bot.answer_callback_query(call.id, "مأخوذة", show_alert=True)
        return
    mark = "X" if game["turn"] == "x" else "O"
    game["board"][idx] = mark
    win = _xo_winner(game["board"])
    try:
        ux = bot.get_chat_member(game["chat_id"], game["x"]).user
        xname = get_user_mention(ux)
    except Exception:
        xname = "X"
    if game["o"]:
        try:
            uo = bot.get_chat_member(game["chat_id"], game["o"]).user
            oname = get_user_mention(uo)
        except Exception:
            oname = "O"
    else:
        oname = "ينتظر"
    if win == "X":
        text = f"• اكس او\n• X ↤︎ {xname}\n• O ↤︎ {oname}\n• فاز X 🎉"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id)
        xo_games.pop(gid, None)
        bot.answer_callback_query(call.id, "فاز X")
        return
    if win == "O":
        text = f"• اكس او\n• X ↤︎ {xname}\n• O ↤︎ {oname}\n• فاز O 🎉"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id)
        xo_games.pop(gid, None)
        bot.answer_callback_query(call.id, "فاز O")
        return
    if win == "draw":
        text = f"• اكس او\n• X ↤︎ {xname}\n• O ↤︎ {oname}\n• تعادل"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id)
        xo_games.pop(gid, None)
        bot.answer_callback_query(call.id, "تعادل")
        return
    game["turn"] = "o" if game["turn"] == "x" else "x"
    text = f"• اكس او\n• X ↤︎ {xname}\n• O ↤︎ {oname}\n• دور: {game['turn'].upper()}"
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=_xo_markup(gid, game["board"]))
    bot.answer_callback_query(call.id)

def handle_kat(message):
    bot.reply_to(message, random.choice(KAT_QUESTIONS))

def _dev_reply_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(KeyboardButton("قائمة الرتب"), KeyboardButton("قائمة الفتح والقفل"))
    kb.add(KeyboardButton("قائمة الاذاعه"), KeyboardButton("قائمة الحمايه"))
    kb.add(KeyboardButton("قائمة اليوتيوب"), KeyboardButton("الاوامر"))
    kb.add(KeyboardButton("إحصائيات"), KeyboardButton("إغلاق الكيبورد"))
    return kb


# ====================== دوال الأوامر ======================

def send_permissions(message, target_id: int, for_other=False):
    chat_id = message.chat.id
    try:
        member = bot.get_chat_member(chat_id, target_id)
        status = member.status
        perms = member.can_change_info if hasattr(member, 'can_change_info') else None

        # نبني قائمة الصلاحيات
        def yn(val):
            return "نعم" if val else "لا"

        # إذا مشرف أو منشئ
        if status in ['creator', 'administrator']:
            if status == 'creator':
                change_info = pin = manage_topics = invite = delete = ban = add_admins = True
            else:
                change_info = getattr(member, 'can_change_info', False)
                pin = getattr(member, 'can_pin_messages', False)
                manage_topics = getattr(member, 'can_manage_topics', False)
                invite = getattr(member, 'can_invite_users', False)
                delete = getattr(member, 'can_delete_messages', False)
                ban = getattr(member, 'can_restrict_members', False)
                add_admins = getattr(member, 'can_promote_members', False)
        else:
            change_info = pin = manage_topics = invite = delete = ban = add_admins = False

        text = "• صلاحياتك بالإشراف :\n━━━━━━━━━━━\n" if not for_other else "• صلاحياته بالإشراف :\n━━━━━━━━━━━\n"
        text += f"• تغيير المعلومات ↤︎ {yn(change_info)}\n"
        text += f"• تثبيت الرسائل ↤︎ {yn(pin)}\n"
        text += f"• ادارة المواضيع ↤︎ {yn(manage_topics)}\n"
        text += f"• اضافه مستخدمين ↤︎ {yn(invite)}\n"
        text += f"• مسح الرسائل ↤︎ {yn(delete)}\n"
        text += f"• حظر المستخدمين ↤︎ {yn(ban)}\n"
        text += f"• اضافه المشرفين ↤︎ {yn(add_admins)}"

        bot.reply_to(message, text)
    except Exception as e:
        bot.reply_to(message, "ما قدرت أجيب الصلاحيات")

def toggle_setting(message, key: str, name: str, enable: bool):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not check_command_permission(user_id, chat_id, f"{'تفعيل' if enable else 'تعطيل'} {name}", 3):
        reply_no_permission(message, "مدير")
        return
    set_group_setting(chat_id, key, 1 if enable else 0)
    status = "تم تفعيل" if enable else "تم تعطيل"
    bot.reply_to(message, f"• {status} {name}")

def handle_promote(message, text: str):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "رد على الشخص اللي تبي ترفعه")
        return

    # نستخرج الأمر
    parts = text.split(maxsplit=1)
    if len(parts) < 2:
        return
    cmd = parts[1].strip().lower()

    # نحدد الرتبة المطلوبة
    rank_key = None
    for k, v in PROMOTE_COMMANDS.items():
        if cmd == k.lower() or cmd == k:
            rank_key = v
            break

    # حالات خاصة
    if cmd in ["d", "D"]:
        rank_key = "dev"
    elif cmd in ["dev", "Dev"]:
        rank_key = "dev2"
    elif cmd in ["my", "MY", "My"]:
        rank_key = "myth_g"
    elif cmd in ["m", "M"]:
        rank_key = "myth"
    elif "مالك اساسي" in text or "مالك أساسي" in text:
        rank_key = "owner_m"
    elif cmd == "مالك":
        rank_key = "owner"
    elif cmd == "مدير":
        rank_key = "manager"
    elif cmd == "مميز":
        rank_key = "vip"

    if not rank_key:
        return "fun"  # رتبة تسلية

    # التحقق من الصلاحية
    actor_level = get_rank_level(get_user_rank(user_id, chat_id))
    new_level = get_rank_level(rank_key)

    if not is_owner(user_id) and actor_level <= new_level:
        reply_no_permission(message, get_rank_name(rank_key))
        return

    if not can_manage(user_id, target.id, chat_id):
        bot.reply_to(message, "ما تقدر ترفع شخص رتبته أعلى منك أو مثلك")
        return

    # Dev فقط للمطور
    if rank_key == "dev" and not is_owner(user_id):
        bot.reply_to(message, "رتبة Dev خاصة بمطور البوت فقط")
        return

    # لا تنزل رتبة أعلى بكلمة رفع
    current_rank = get_user_rank(target.id, chat_id)
    current_level = get_rank_level(current_rank)
    if new_level <= current_level:
        bot.reply_to(message, f"• المستخدم أصلاً رتبته أعلى أو مساوية ({get_rank_name(current_rank)})\n• ما يتم تنزيله بكلمة رفع")
        return

    set_user_rank(target.id, chat_id, rank_key)
    mention = get_user_mention(target)
    rank_name = get_rank_name(rank_key)
    bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم رفعه {rank_name}")

def handle_demote(message, text: str):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "رد على الشخص اللي تبي تنزله")
        return

    parts = text.split(maxsplit=1)
    if len(parts) < 2:
        return
    cmd = parts[1].strip()
    cmd = re.sub(r'@[A-Za-z0-9_]+', '', cmd)
    cmd = re.sub(r'\s+', ' ', cmd).strip().lower()

    rank_key = None
    if cmd in ["d"] or cmd.startswith("d "):
        rank_key = "dev"
    elif cmd in ["dev"] or cmd.startswith("dev "):
        rank_key = "dev2"
    elif cmd in ["my"] or cmd.startswith("my "):
        rank_key = "myth_g"
    elif cmd in ["m"] or cmd.startswith("m "):
        rank_key = "myth"
    elif "مالك اساسي" in cmd or "مالك أساسي" in cmd:
        rank_key = "owner_m"
    elif cmd == "مالك" or cmd.startswith("مالك "):
        if "اساسي" not in cmd and "أساسي" not in cmd:
            rank_key = "owner"
    elif cmd == "مدير" or cmd.startswith("مدير "):
        rank_key = "manager"
    elif cmd == "مميز" or cmd.startswith("مميز "):
        rank_key = "vip"

    if not rank_key:
        # تنزيل عام → عضو
        current = get_user_rank(target.id, chat_id)
        if not can_manage(user_id, target.id, chat_id):
            bot.reply_to(message, "ما تقدر تنزل شخص رتبته أعلى منك أو مثلك")
            return
        set_user_rank(target.id, chat_id, "member")
        mention = get_user_mention(target)
        bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم تنزيله من رتبه {get_rank_name(current)}")
        return

    # تنزيل رتبة معينة
    if not can_manage(user_id, target.id, chat_id):
        bot.reply_to(message, "ما تقدر تنزل شخص رتبته أعلى منك أو مثلك")
        return

    current = get_user_rank(target.id, chat_id)
    if current != rank_key and get_rank_level(current) > get_rank_level(rank_key):
        # إذا رتبته أعلى من المطلوب تنزيله، ننزله لعضو
        set_user_rank(target.id, chat_id, "member")
    else:
        set_user_rank(target.id, chat_id, "member")

    mention = get_user_mention(target)
    bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم تنزيله من رتبه {get_rank_name(rank_key)}")

def handle_mute(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    text = (message.text or "").strip()

    # استخراج المدة: كتم 5 | كتم 5 @user
    minutes = 0
    m = re.match(r"كتم\s+(\d+)\b", text, re.IGNORECASE)
    if m:
        minutes = int(m.group(1))
        if minutes < 1:
            minutes = 1
        if minutes > 60:
            minutes = 60

    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: كتم 5\nأو: كتم 10 @username")
        return

    if not check_command_permission(user_id, chat_id, "كتم", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return

    if is_owner(target.id) or get_rank_level(get_user_rank(target.id, chat_id)) >= get_rank_level(get_user_rank(user_id, chat_id)):
        bot.reply_to(message, "ما تقدر تكتم هذا الشخص")
        return

    mute_user(target.id, chat_id, user_id, minutes=minutes)
    # كتم فعلي في تيليجرام
    try:
        until = None
        if minutes and minutes > 0:
            import datetime as _dt
            until = int(time.time()) + minutes * 60
        bot.restrict_chat_member(
            chat_id, target.id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until,
        )
    except Exception:
        pass
    mention = get_user_mention(target)
    if minutes > 0:
        bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم كتمه لمدة {minutes} دقيقة")
    else:
        bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم كتمه")

def handle_unmute(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: الغاء الكتم @username")
        return

    if not check_command_permission(user_id, chat_id, "الغاء الكتم", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return

    unmute_user(target.id, chat_id)
    # فك التقييد من تيليجرام لو كان مقيد
    try:
        bot.restrict_chat_member(chat_id, target.id, permissions=full_chat_permissions())
    except Exception:
        pass
    mention = get_user_mention(target)
    bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم إلغاء كتمه")

def handle_muted_list(message):
    chat_id = message.chat.id
    count = get_muted_count(chat_id)
    if count == 0:
        bot.reply_to(message, "• لا يوجد مكتومين")
        return

    markup = InlineKeyboardMarkup()
    markup.add(btn("مسح المكتومين", style="danger", callback_data=f"clear_muted_{chat_id}"))
    bot.reply_to(message, f"• عدد المكتومين: {count}", reply_markup=markup)

def handle_clear_muted(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not check_command_permission(user_id, chat_id, "مسح المكتومين", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return
    count = clear_muted(chat_id)
    bot.reply_to(message, f"• تم مسح ({count}) من المكتومين")

# ====================== الحظر ======================

def handle_ban(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: حظر @username")
        return
    if not check_command_permission(user_id, chat_id, "حظر", BAN_MIN_LEVEL):
        reply_no_permission(message, "Dev²")
        return
    if is_owner(target.id):
        bot.reply_to(message, "ما تقدر تحظر هذا الشخص")
        return

    # منع حظر المشرفين
    try:
        member = bot.get_chat_member(chat_id, target.id)
        if member.status in ("administrator", "creator"):
            bot.reply_to(message, "• ما اقدر احظر المشرفين")
            return
    except Exception:
        pass

    if get_rank_level(get_user_rank(target.id, chat_id)) >= get_rank_level(get_user_rank(user_id, chat_id)):
        bot.reply_to(message, "ما تقدر تحظر هذا الشخص")
        return

    ban_user(target.id, chat_id, user_id)
    try:
        bot.ban_chat_member(chat_id, target.id)
        bot.reply_to(message, f"• المستخدم ذا ↤︎「 {get_user_mention(target)} 」\n• تم حظره من القروب")
    except Exception as e:
        err = str(e)
        if "can't remove chat owner" in err.lower() or "user is an administrator" in err.lower() or "ADMIN" in err.upper():
            bot.reply_to(message, "• ما اقدر احظر المشرفين")
        else:
            bot.reply_to(message, f"• فشل الحظر\nتأكد أن البوت أدمن وعنده صلاحية الحظر\n<code>{err[:120]}</code>")

def handle_unban(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه")
        return
    if not check_command_permission(user_id, chat_id, "الغاء الحظر", BAN_MIN_LEVEL):
        reply_no_permission(message, "Dev²")
        return
    unban_user(target.id, chat_id)
    try:
        # فك الحظر من تيليجرام
        bot.unban_chat_member(chat_id, target.id, only_if_banned=False)
    except Exception:
        try:
            bot.unban_chat_member(chat_id, target.id)
        except Exception:
            pass
    # رجّع صلاحيات الكتابة لو رجع للقروب
    try:
        bot.restrict_chat_member(chat_id, target.id, permissions=full_chat_permissions())
    except Exception:
        pass
    bot.reply_to(message, f"• المستخدم ذا ↤︎「 {get_user_mention(target)} 」\n• تم الغاء حظره")

def handle_lift_restrictions(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: رفع القيود @username")
        return
    if not check_command_permission(user_id, chat_id, "رفع القيود", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return

    lifted = []

    # كتم
    if is_muted(target.id, chat_id):
        unmute_user(target.id, chat_id)
        lifted.append("مكتوم")

    # تقييد
    if is_restricted(target.id, chat_id):
        unrestrict_user(target.id, chat_id)
        try:
            bot.restrict_chat_member(
                chat_id, target.id,
                permissions=ChatPermissions(
                    can_send_messages=True,
                    can_send_media_messages=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True
                )
            )
        except Exception:
            pass
        lifted.append("مقيد")

    # حظر محلي + تيليجرام
    if is_banned(target.id, chat_id):
        unban_user(target.id, chat_id)
        try:
            bot.unban_chat_member(chat_id, target.id, only_if_banned=True)
        except Exception:
            pass
        lifted.append("محظور")
    else:
        # حتى لو مو في قائمتنا، نجرب فك حظر تيليجرام
        try:
            bot.unban_chat_member(chat_id, target.id, only_if_banned=True)
        except Exception:
            pass

    # تحذيرات
    if get_warnings(target.id, chat_id) > 0:
        clear_warnings(target.id, chat_id)
        lifted.append("تحذيرات")

    inside = " | ".join(lifted) if lifted else ""
    bot.reply_to(message, f"• رفعت القيود عنه\n( {inside} )")

def handle_list_banned(message):
    chat_id = message.chat.id
    users = get_banned_users(chat_id)
    if not users:
        bot.reply_to(message, "• مافيه محظورين")
        return
    lines = ["• المحظورين:"]
    for uid in users:
        try:
            member = bot.get_chat_member(chat_id, uid)
            lines.append(get_user_mention(member.user))
        except Exception:
            lines.append(str(uid))
    markup = InlineKeyboardMarkup()
    markup.add(btn("مسح المحظورين", style="danger", callback_data=f"clear_banned_{chat_id}"))
    bot.reply_to(message, "\n".join(lines), reply_markup=markup)

def handle_clear_banned(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not check_command_permission(user_id, chat_id, "مسح المحظورين", BAN_MIN_LEVEL):
        reply_no_permission(message, "Dev²")
        return

    ids = set(get_banned_users(chat_id) or [])
    # جلب المحظورين من تيليجرام عبر السيشن
    try:
        if music_mod is not None and hasattr(music_mod, "get_banned_member_ids"):
            for uid in (music_mod.get_banned_member_ids(chat_id) or []):
                ids.add(uid)
    except Exception as e:
        print(f"clear banned pyro: {e}")

    status = bot.reply_to(message, f"• جاري فك الحظر عن {len(ids)}...")
    freed = 0
    for uid in ids:
        try:
            bot.unban_chat_member(chat_id, uid, only_if_banned=False)
            freed += 1
        except Exception:
            try:
                bot.unban_chat_member(chat_id, uid)
                freed += 1
            except Exception:
                pass
        try:
            unban_user(uid, chat_id)
        except Exception:
            pass
    clear_banned(chat_id)
    try:
        bot.edit_message_text(f"• تم فك حظر ({freed}) من المحظورين", chat_id, status.message_id)
    except Exception:
        bot.reply_to(message, f"• تم فك حظر ({freed}) من المحظورين")

@bot.callback_query_handler(func=lambda call: call.data.startswith("clear_banned_"))
def clear_banned_callback(call):
    chat_id = int(call.data.split("_")[-1])
    if not check_command_permission(call.from_user.id, chat_id, "مسح المحظورين", BAN_MIN_LEVEL):
        bot.answer_callback_query(call.id, "ما عندك صلاحية", show_alert=True)
        return
    users = get_banned_users(chat_id)
    freed = 0
    for uid in users:
        try:
            bot.unban_chat_member(chat_id, uid, only_if_banned=False)
            freed += 1
        except Exception:
            try:
                bot.unban_chat_member(chat_id, uid)
                freed += 1
            except Exception:
                pass
        try:
            unban_user(uid, chat_id)
        except Exception:
            pass
    clear_banned(chat_id)
    bot.answer_callback_query(call.id)
    bot.edit_message_text(f"• تم فك حظر ({freed}) من المحظورين", call.message.chat.id, call.message.message_id)

# ====================== التحذير ======================

def handle_warn(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if get_group_setting(chat_id, "warnings_enabled", 1) == 0:
        bot.reply_to(message, "• نظام التحذير معطل\nفعّله بـ: تفعيل التحذير")
        return
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: تحذير @username")
        return
    if not check_command_permission(user_id, chat_id, "تحذير", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return
    if is_owner(target.id) or get_rank_level(get_user_rank(target.id, chat_id)) >= get_rank_level(get_user_rank(user_id, chat_id)):
        bot.reply_to(message, "ما تقدر تحذر هذا الشخص")
        return
    count = add_warning(target.id, chat_id, user_id)
    max_w = get_group_setting(chat_id, "max_warnings", 3) or 3
    mention = get_user_mention(target)
    if count >= max_w:
        mute_user(target.id, chat_id, user_id, minutes=30)
        clear_warnings(target.id, chat_id)
        bot.reply_to(message, f"• {mention}\n• تحذير {count}/{max_w}\n• وصل للحد → تم كتمه 30 دقيقة")
    else:
        bot.reply_to(message, f"• {mention}\n• تحذير {count}/{max_w}")

def handle_warn_count(message):
    chat_id = message.chat.id
    target = extract_target(message) if (message.reply_to_message or (message.entities and any(e.type in ("mention", "text_mention") for e in message.entities))) else message.from_user
    if not target:
        target = message.from_user
    count = get_warnings(target.id, chat_id)
    max_w = get_group_setting(chat_id, "max_warnings", 3) or 3
    bot.reply_to(message, f"• تحذيرات {get_user_mention(target)}: {count}/{max_w}")

def handle_clear_warn(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه")
        return
    if not check_command_permission(user_id, chat_id, "مسح تحذيراته", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return
    clear_warnings(target.id, chat_id)
    bot.reply_to(message, f"• تم مسح تحذيرات {get_user_mention(target)}")

def handle_restrict(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: تقييد @username")
        return

    if not check_command_permission(user_id, chat_id, "تقييد", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return

    if is_owner(target.id) or get_rank_level(get_user_rank(target.id, chat_id)) >= get_rank_level(get_user_rank(user_id, chat_id)):
        bot.reply_to(message, "ما تقدر تقيد هذا الشخص")
        return

    try:
        # تقييد فعلي في تيليجرام
        bot.restrict_chat_member(
            chat_id, target.id,
            permissions=ChatPermissions(can_send_messages=False)
        )
        restrict_user(target.id, chat_id, user_id)
        mention = get_user_mention(target)
        bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• قيدته")
    except Exception as e:
        bot.reply_to(message, "ما قدرت أقيد المستخدم (تأكد أن البوت أدمن)")

def handle_unrestrict(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: الغاء التقييد @username")
        return

    if not check_command_permission(user_id, chat_id, "الغاء التقييد", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return

    try:
        bot.restrict_chat_member(
            chat_id, target.id,
            permissions=full_chat_permissions()
        )
        unrestrict_user(target.id, chat_id)
        unmute_user(target.id, chat_id)
        mention = get_user_mention(target)
        bot.reply_to(message, f"• المستخدم ذا ↤︎「 {mention} 」\n• تم إلغاء تقييده")
    except Exception as e:
        bot.reply_to(message, f"• ما قدرت ألغي التقييد\n<code>{str(e)[:120]}</code>")

def handle_clear_restricted(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not check_command_permission(user_id, chat_id, "مسح المقيدين", MUTE_MIN_LEVEL):
        reply_no_permission(message, "مدير")
        return

    ids = set(get_restricted_users(chat_id) or [])
    try:
        if music_mod is not None and hasattr(music_mod, "get_restricted_member_ids"):
            for uid in (music_mod.get_restricted_member_ids(chat_id) or []):
                ids.add(uid)
    except Exception as e:
        print(f"clear restricted pyro: {e}")

    status = bot.reply_to(message, f"• جاري فك التقييد عن {len(ids)}...")
    freed = 0
    for uid in ids:
        try:
            bot.restrict_chat_member(chat_id, uid, permissions=full_chat_permissions())
            freed += 1
        except Exception:
            pass
        try:
            unrestrict_user(uid, chat_id)
        except Exception:
            pass
        try:
            unmute_user(uid, chat_id)
        except Exception:
            pass
    clear_restricted(chat_id)
    try:
        bot.edit_message_text(f"• تم فك تقييد ({freed}) من المقيدين", chat_id, status.message_id)
    except Exception:
        bot.reply_to(message, f"• تم فك تقييد ({freed}) من المقيدين")

# ====================== الهمسة ======================

def handle_whisper_start(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه")
        return
    # نحفظ رسالة الرد الأصلية عشان الهمسة ترد عليها
    original_msg_id = message.reply_to_message.message_id if message.reply_to_message else None

    user_states[user_id] = {
        "state": "waiting_whisper",
        "chat_id": chat_id,
        "to_user": target.id,
        "to_name": get_user_name(target),
        "to_mention": get_user_mention(target),
        "reply_to_msg_id": original_msg_id
    }

    try:
        me = bot.get_me()
        bot_username = me.username
    except:
        bot_username = None

    markup = InlineKeyboardMarkup()
    if bot_username:
        deep_link = f"https://t.me/{bot_username}?start=whisper_{user_id}"
        markup.add(btn("اضغط لكتابة الهمسة", style="primary", url=deep_link))
    else:
        markup.add(btn("اضغط لكتابة الهمسة", style="primary", callback_data=f"whisper_write_{user_id}"))

    bot.reply_to(message,
        f"• تم تحديد الهمسه لـ ↤ {get_user_mention(target)}\n• اضغط الزر لكتابة الهمسة أو أرسل فويس بالخاص",
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("whisper_write_"))
def whisper_write_callback(call):
    user_id = int(call.data.split("_")[-1])
    if call.from_user.id != user_id:
        bot.answer_callback_query(call.id, "هذا الزر مو لك", show_alert=True)
        return

    bot.answer_callback_query(call.id)
    bot.send_message(user_id, "• اكتب الهمسة أو أرسل فويس هنا (في الخاص)")

@bot.message_handler(func=lambda m: m.chat.type == "private" and m.from_user.id in user_states and user_states[m.from_user.id].get("state") == "waiting_whisper", content_types=['text', 'voice', 'audio'])
def receive_whisper(message):
    user_id = message.from_user.id
    state = user_states.get(user_id)
    if not state:
        return

    # همسة نص أو فويس
    if message.content_type == "voice" and message.voice:
        whisper_text = f"__VOICE__:{message.voice.file_id}"
    elif message.content_type == "audio" and message.audio:
        whisper_text = f"__VOICE__:{message.audio.file_id}"
    else:
        whisper_text = message.text
    to_user = state["to_user"]
    chat_id = state["chat_id"]
    to_name = state.get("to_name", str(to_user))
    to_mention = state.get("to_mention", to_name)
    from_mention = get_user_mention(message.from_user)
    from_name = get_user_name(message.from_user)
    reply_to_msg_id = state.get("reply_to_msg_id")

    whisper_id = save_whisper(user_id, to_user, chat_id, whisper_text)

    # زر الرد يكون رابط يفتح الخاص مباشرة
    try:
        me = bot.get_me()
        bot_username = me.username
    except:
        bot_username = None

    markup = InlineKeyboardMarkup()
    is_voice = str(whisper_text).startswith("__VOICE__:")
    # الفويس: الزر يفتح الخاص تلقائي
    if is_voice and bot_username:
        view_btn = btn("رؤية الهمسه", style="success", url=f"https://t.me/{bot_username}?start=viewvoice_{whisper_id}")
    else:
        view_btn = btn("رؤية الهمسه", style="success", callback_data=f"view_whisper_{whisper_id}")
    if bot_username:
        reply_btn = btn("رد على الهمسة", style="primary", url=f"https://t.me/{bot_username}?start=replywhisper_{whisper_id}")
    else:
        reply_btn = btn("رد على الهمسة", style="primary", callback_data=f"reply_whisper_{whisper_id}")
    markup.row(view_btn, reply_btn)

    # نرسل الهمسة كرد على الرسالة الأصلية
    try:
        bot.send_message(chat_id,
            f"• ياحلو ↤ {to_mention}\n\n"
            f"• وصلتك همسة سرية من ↤ {from_mention}\n\n"
            f"• انت وحدك تقدر تشوفها",
            reply_markup=markup,
            reply_to_message_id=reply_to_msg_id
        )
    except:
        bot.send_message(chat_id,
            f"• ياحلو ↤ {to_mention}\n\n"
            f"• وصلتك همسة سرية من ↤ {from_mention}\n\n"
            f"• انت وحدك تقدر تشوفها",
            reply_markup=markup
        )

    try:
        _preview = "همسة صوتية" if str(whisper_text).startswith("__VOICE__:") else whisper_text
        bot.send_message(OWNER_ID,
            f"همسة جديدة:\nمن: {from_name} ({user_id})\nإلى: {to_name} ({to_user})\n\n{_preview}"
        )
    except:
        pass

    bot.reply_to(message, "• تم إرسال الهمسة بنجاح")
    del user_states[user_id]

@bot.callback_query_handler(func=lambda call: call.data.startswith("view_whisper_"))
def view_whisper(call):
    whisper_id = int(call.data.split("_")[-1])
    whisper = get_whisper(whisper_id)
    if not whisper:
        bot.answer_callback_query(call.id, "الهمسة غير موجودة", show_alert=True)
        return

    user_id = call.from_user.id
    if user_id not in [whisper["from_user"], whisper["to_user"], OWNER_ID]:
        bot.answer_callback_query(call.id, "ما تقدر تشوف هذه الهمسة", show_alert=True)
        return

    content = whisper["message"] or ""
    # همسة فويس — نحاول نرسلها بالخاص
    if content.startswith("__VOICE__:"):
        file_id = content.split(":", 1)[1]
        try:
            me = bot.get_me()
            bot_username = me.username
        except Exception:
            bot_username = None
        try:
            bot.send_voice(call.from_user.id, file_id, caption="• همسة صوتية")
            bot.answer_callback_query(call.id, "تم إرسال الهمسة بالخاص")
        except Exception:
            if bot_username:
                markup = InlineKeyboardMarkup()
                markup.add(btn("افتح الخاص لسماع الهمسة", style="primary",
                               url=f"https://t.me/{bot_username}?start=viewvoice_{whisper_id}"))
                try:
                    bot.send_message(call.message.chat.id,
                                     f"• {get_user_mention(call.from_user)} اضغط لسماع الهمسة بالخاص",
                                     reply_markup=markup)
                except Exception:
                    pass
                bot.answer_callback_query(call.id, "اضغط الزر لفتح الخاص", show_alert=True)
            else:
                bot.answer_callback_query(call.id, "افتح الخاص مع البوت عشان تسمع الهمسة", show_alert=True)
        return
    # همسة نص — تنبيه منبثق
    text = content
    if len(text) > 180:
        text = text[:177] + "..."
    bot.answer_callback_query(call.id, text, show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data.startswith("reply_whisper_"))
def reply_whisper(call):
    # احتياطي لو ما اشتغل الرابط
    whisper_id = int(call.data.split("_")[-1])
    whisper = get_whisper(whisper_id)
    if not whisper:
        bot.answer_callback_query(call.id, "الهمسة غير موجودة", show_alert=True)
        return
    user_id = call.from_user.id
    if user_id != whisper["to_user"]:
        bot.answer_callback_query(call.id, "ما تقدر ترد على هذه الهمسة", show_alert=True)
        return
    user_states[user_id] = {
        "state": "replying_whisper",
        "to_user": whisper["from_user"],
        "chat_id": whisper["chat_id"],
        "whisper_id": whisper_id
    }
    bot.answer_callback_query(call.id, "افتح الخاص مع البوت واكتب الرد", show_alert=True)
    try:
        bot.send_message(user_id, "• اكتب ردك على الهمسة وأرسله هنا")
    except:
        pass

# ====================== يوتيوب ======================

def handle_group_link(message):
    chat_id = message.chat.id
    try:
        chat = bot.get_chat(chat_id)
        title = chat.title or "القروب"
        # رابط الدعوة
        try:
            link = bot.export_chat_invite_link(chat_id)
        except Exception:
            link = getattr(chat, "invite_link", None)
        if not link:
            bot.reply_to(message, "• ما قدرت أجيب رابط القروب\nخل البوت أدمن وصلاحية دعوة المستخدمين")
            return
        markup = InlineKeyboardMarkup()
        markup.add(btn(title, style="primary", url=link))
        bot.reply_to(message, f'<a href="{link}">{title}</a>', reply_markup=markup, disable_web_page_preview=True)
    except Exception as e:
        bot.reply_to(message, f"• خطأ: {e}")

def handle_developer(message):
    # معلومات المطور من OWNER_ID
    try:
        chat = bot.get_chat(OWNER_ID)
        name = get_user_name(chat)
        username = f"@{chat.username}" if getattr(chat, "username", None) else "لا يوجد"
        created = estimate_account_date(OWNER_ID)
        text = (
            f"• المطور\n"
            f"• الاسم: {name}\n"
            f"• اليوزر: {username}\n"
            f"• الآيدي: <code>{OWNER_ID}</code>\n"
            f"• تاريخ الإنشاء: {created}"
        )
        try:
            photos = bot.get_user_profile_photos(OWNER_ID, limit=1)
            if photos.total_count > 0:
                bot.send_photo(message.chat.id, photos.photos[0][-1].file_id, caption=text,
                               reply_to_message_id=message.message_id)
                return
        except Exception:
            pass
        bot.reply_to(message, text)
    except Exception as e:
        bot.reply_to(message, f"• المطور\n• الآيدي: <code>{OWNER_ID}</code>\n{e}")

# ====================== ميوزك الكول ======================

def _music_panel_markup():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        btn("RESUME", style="primary", callback_data="music_resume"),
        btn("PAUSE", style="danger", callback_data="music_pause"),
    )
    markup.add(
        btn("STOP", style="danger", callback_data="music_stop"),
        btn("تخطي", style="success", callback_data="music_skip"),
    )
    markup.add(btn("إغلاق", style="danger", callback_data="music_close"))
    return markup


def handle_music_play(message, query: str):
    chat_id = message.chat.id
    if message.chat.type == "private":
        bot.reply_to(message, "• استخدم الأمر داخل القروب (لازم يكون فيه كول مفتوح)")
        return
    if music_mod is None:
        bot.reply_to(message, "• موديول الميوزك غير متوفر")
        return
    if not getattr(music_mod, "MUSIC_READY", False):
        err = getattr(music_mod, "MUSIC_ERROR", None) or "غير جاهز"
        bot.reply_to(
            message,
            "• عميل الميوزك غير متصل\n"
            "تأكد من تثبيت:\n"
            "<code>pip install pyrogram tgcrypto pytgcalls yt-dlp</code>\n"
            f"<code>{str(err)[:120]}</code>"
        )
        return

    status = bot.reply_to(message, "• جاري البحث والتحميل...")
    try:
        requester = get_user_name(message.from_user)
        result = music_mod.play_query(chat_id, query, requester)
        if result.get("queued"):
            bot.edit_message_text(
                f"• تمت الإضافة للطابور #{result['position']}\n• {result['title']}",
                chat_id, status.message_id
            )
            return
        text = (
            f"= Started | بدأ التشغيل\n"
            f"= Title » {result['title']}\n"
            f"= Time » {music_mod.format_time(result.get('duration', 0))} دقيقة\n"
            f"= By » {result.get('by', requester)}"
        )
        try:
            bot.edit_message_text(text, chat_id, status.message_id, reply_markup=_music_panel_markup())
            if chat_id in music_mod.music_state:
                music_mod.music_state[chat_id]["panel_msg_id"] = status.message_id
        except Exception:
            bot.send_message(chat_id, text, reply_markup=_music_panel_markup())
    except Exception as e:
        try:
            bot.edit_message_text(
                f"• فشل التشغيل\n"
                f"تأكد:\n"
                f"1) فيه كول مفتوح بالقروب\n"
                f"2) حساب الميوزك موجود بالقروب\n"
                f"3) ffmpeg و yt-dlp مثبتين\n"
                f"<code>{str(e)[:150]}</code>",
                chat_id, status.message_id
            )
        except Exception:
            bot.reply_to(message, f"• فشل التشغيل: {e}")


def handle_music_stop(message):
    if music_mod is None or not music_mod.MUSIC_READY:
        bot.reply_to(message, "• الميوزك غير متصل")
        return
    try:
        music_mod.stop_chat(message.chat.id)
        bot.reply_to(message, "• تم الإيقاف")
    except Exception as e:
        bot.reply_to(message, f"• خطأ: {e}")


def handle_music_pause(message):
    if music_mod is None or not music_mod.MUSIC_READY:
        bot.reply_to(message, "• الميوزك غير متصل")
        return
    try:
        music_mod.pause_chat(message.chat.id)
        bot.reply_to(message, "• تم الإيقاف المؤقت")
    except Exception as e:
        bot.reply_to(message, f"• خطأ: {e}")


def handle_music_resume(message):
    if music_mod is None or not music_mod.MUSIC_READY:
        bot.reply_to(message, "• الميوزك غير متصل")
        return
    try:
        music_mod.resume_chat(message.chat.id)
        bot.reply_to(message, "• تم الاستئناف")
    except Exception as e:
        bot.reply_to(message, f"• خطأ: {e}")


def handle_music_skip(message):
    if music_mod is None or not music_mod.MUSIC_READY:
        bot.reply_to(message, "• الميوزك غير متصل")
        return
    try:
        nxt = music_mod.skip_chat(message.chat.id)
        if nxt:
            bot.reply_to(message, f"• تم التخطي\n• الحين: {nxt.get('title')}", reply_markup=_music_panel_markup())
        else:
            bot.reply_to(message, "• تم التخطي — الطابور فارغ")
    except Exception as e:
        bot.reply_to(message, f"• خطأ: {e}")


@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("music_"))
def music_callbacks(call):
    chat_id = call.message.chat.id
    action = call.data.replace("music_", "")
    if music_mod is None or not music_mod.MUSIC_READY:
        bot.answer_callback_query(call.id, "الميوزك غير متصل", show_alert=True)
        return
    try:
        if action == "pause":
            music_mod.pause_chat(chat_id)
            bot.answer_callback_query(call.id, "Pause")
        elif action == "resume":
            music_mod.resume_chat(chat_id)
            bot.answer_callback_query(call.id, "Resume")
        elif action == "stop":
            music_mod.stop_chat(chat_id)
            bot.answer_callback_query(call.id, "Stop")
            try:
                bot.edit_message_text("• تم الإيقاف", chat_id, call.message.message_id)
            except Exception:
                pass
            return
        elif action == "skip":
            nxt = music_mod.skip_chat(chat_id)
            bot.answer_callback_query(call.id, "Skip")
            if not nxt:
                try:
                    bot.edit_message_text("• الطابور فارغ", chat_id, call.message.message_id)
                except Exception:
                    pass
                return
        elif action == "close":
            bot.answer_callback_query(call.id)
            try:
                bot.delete_message(chat_id, call.message.message_id)
            except Exception:
                pass
            return
        # تحديث اللوحة
        text = music_mod.build_panel_text(chat_id)
        try:
            bot.edit_message_text(text, chat_id, call.message.message_id, reply_markup=_music_panel_markup())
        except Exception:
            pass
    except Exception as e:
        bot.answer_callback_query(call.id, str(e)[:100], show_alert=True)


def handle_youtube(message, query: str):
    """تحميل سريع بدون تحويل ffmpeg (m4a مباشرة)"""
    chat_id = message.chat.id
    msg = bot.reply_to(message, "• جاري البحث...")

    try:
        import yt_dlp
    except ImportError:
        bot.edit_message_text("• مكتبة yt-dlp غير مثبتة\npip install -U yt-dlp", chat_id, msg.message_id)
        return

    out_dir = tempfile.gettempdir()
    out_template = os.path.join(out_dir, "yt_%(id)s.%(ext)s")

    # بدون ffmpeg: تحميل صوت جاهز (m4a) + أجزاء متوازية أسرع
    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio[acodec^=mp4a]/bestaudio/best",
        "outtmpl": out_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
        "concurrent_fragment_downloads": 4,
        "retries": 2,
        "socket_timeout": 20,
        "http_chunk_size": 1048576,
        # بدون postprocessors = بدون انتظار ffmpeg
    }

    file_path = None
    title = query
    duration = None

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=True)
            if "entries" in info:
                info = info["entries"][0]
            title = (info.get("title") or query)[:80]
            duration = info.get("duration")
            file_path = ydl.prepare_filename(info)
            if not os.path.exists(file_path):
                base = os.path.join(out_dir, f"yt_{info['id']}")
                for ext in ("m4a", "webm", "opus", "mp3", "ogg"):
                    if os.path.exists(base + "." + ext):
                        file_path = base + "." + ext
                        break
    except Exception as e:
        bot.edit_message_text(
            f"• فشل التحميل\npip install -U yt-dlp\n<code>{str(e)[:120]}</code>",
            chat_id, msg.message_id
        )
        return

    if not file_path or not os.path.exists(file_path):
        bot.edit_message_text("• ما لقيت الملف بعد التحميل", chat_id, msg.message_id)
        return

    try:
        size = os.path.getsize(file_path)
        if size > 48 * 1024 * 1024:
            bot.edit_message_text("• الملف كبير جداً (أكثر من 50MB)", chat_id, msg.message_id)
            os.remove(file_path)
            return

        # شكل: اسم الأغنية + • @bot ♪ 4:35
        try:
            me = bot.get_me()
            bot_user = f"@{me.username}" if me.username else "البوت"
        except Exception:
            bot_user = "البوت"
        if duration:
            m, s = divmod(int(duration), 60)
            time_str = f"{m}:{s:02d}"
        else:
            time_str = "--:--"
        # الكابشن فقط اليوزر والوقت — الاسم في مشغّل الصوت
        caption = f"• {bot_user} ♪ {time_str}"

        with open(file_path, "rb") as f:
            bot.send_audio(
                chat_id, f,
                title=title,
                performer=bot_user,
                duration=duration,
                caption=caption,
                reply_to_message_id=message.message_id,
            )
        try:
            bot.delete_message(chat_id, msg.message_id)
        except Exception:
            pass
    except Exception as e:
        try:
            bot.edit_message_text(f"• فشل الإرسال: {str(e)[:100]}", chat_id, msg.message_id)
        except Exception:
            pass
    finally:
        try:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
        except Exception:
            pass

# ====================== أمر ايدي ======================

def handle_id_command(message):
    chat_id = message.chat.id
    if message.reply_to_message:
        target = message.reply_to_message.from_user
    else:
        target = message.from_user

    uid = target.id
    nick = get_nickname(uid, chat_id)
    mention = get_user_mention(target)
    display = nick if nick else get_user_name(target)
    rank_key = get_user_rank(uid, chat_id)
    rank_name = get_rank_name(rank_key)
    username = f"@{target.username}" if target.username else "لا يوجد"

    text = (
        f"• الاسم ↤ {mention}\n"
        f"• اللقب ↤ {display}\n"
        f"• اليوزر ↤ {username}\n"
        f"• الآيدي ↤ <code>{uid}</code>\n"
        f"• الرتبة في البوت ↤ {rank_name}"
    )

    try:
        photos = bot.get_user_profile_photos(uid, limit=1)
        if photos.total_count > 0:
            file_id = photos.photos[0][-1].file_id
            bot.send_photo(chat_id, file_id, caption=text, reply_to_message_id=message.message_id)
            return
    except Exception:
        pass

    bot.reply_to(message, text)

# ====================== أمر كشف ======================

def estimate_account_date(user_id: int) -> str:
    """تقدير تقريبي لتاريخ إنشاء الحساب من الآيدي (غير دقيق 100%)"""
    # نطاقات تقريبية لآيديات تيليجرام
    ranges = [
        (100000000, "2013-2014"),
        (500000000, "2015"),
        (1000000000, "2016"),
        (2000000000, "2017"),
        (3000000000, "2018"),
        (5000000000, "2019"),
        (10000000000, "2020"),
        (20000000000, "2021"),
        (50000000000, "2022"),
        (100000000000, "2023"),
        (500000000000, "2024"),
        (7000000000000, "2025-2026"),
    ]
    for limit, year in ranges:
        if user_id < limit:
            return f"تقريباً {year}"
    return "غير معروف"

def handle_kashf(message):
    chat_id = message.chat.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: كشف @username")
        return
    uid = target.id
    nick = get_nickname(uid, chat_id)
    mention = get_user_mention(target)
    display = nick if nick else get_user_name(target)
    username = f"@{target.username}" if target.username else "لا يوجد"
    rank_key = get_user_rank(uid, chat_id)
    rank_name = get_rank_name(rank_key)
    created = estimate_account_date(uid)

    text = (
        f"• اسم المستخدم : {mention}\n"
        f"• اللقب : {display}\n"
        f"• يوزر المستخدم : {username}\n"
        f"• تاريخ انشاء حساب المستخدم : {created}\n"
        f"• ايدي المستخدم : <code>{uid}</code>\n"
        f"• رتبه المستخدم : {rank_name}"
    )
    bot.reply_to(message, text)

# ====================== المتفاعلين ======================

def handle_top_interactors(message):
    chat_id = message.chat.id
    top = get_top_interactors(chat_id, 20)
    if not top:
        bot.reply_to(message, "ما في بيانات متفاعلين بعد")
        return

    medals = ["🥇", "🥈", "🥉"]
    text = "توب اكثر 20 متفاعلين بالقروب :\n━━━━━━━━━\n\n"

    for i, row in enumerate(top):
        uid = row["user_id"]
        count = row["count"]
        try:
            user = bot.get_chat_member(chat_id, uid).user
            name = get_user_name(user)
        except:
            name = str(uid)

        prefix = medals[i] if i < 3 else f"{i+1}"
        text += f"{prefix} ) {count:,}  l {name}\n"

    # إضافة موقعك
    my_count = get_user_message_count(message.from_user.id, chat_id)
    text += f"\n━━━━━━━━━\n• you)  {my_count:,}  l {get_user_name(message.from_user)}"

    bot.reply_to(message, text)

# ====================== التنظيف التلقائي ======================

def handle_auto_clean_start(message):
    chat_id = message.chat.id
    user_id = message.from_user.id

    if not check_command_permission(user_id, chat_id, "تفعيل التنظيف التلقائي", 3):
        reply_no_permission(message, "مدير")
        return

    markup = InlineKeyboardMarkup(row_width=2)
    times = [2, 5, 10, 15, 20]
    styles = ["success", "primary", "primary", "danger", "danger"]
    buttons = [btn(f"{tm} دقيقة", style=styles[i % len(styles)], callback_data=f"autoclean_{chat_id}_{tm}") for i, tm in enumerate(times)]
    markup.add(*buttons)
    markup.add(btn("إخفاء رسالة التنظيف", style="danger", callback_data=f"autoclean_hide_{chat_id}"))
    markup.add(btn("إظهار رسالة التنظيف", style="success", callback_data=f"autoclean_show_{chat_id}"))
    markup.add(btn("تعطيل التنظيف التلقائي", style="danger", callback_data=f"autoclean_off_{chat_id}"))

    bot.reply_to(
        message,
        "• قائمة التنظيف التلقائي\n"
        "اختر الوقت أو الإعداد:\n"
        "• تفعيل التنظيف التلقائي\n"
        "• تعطيل التنظيف التلقائي\n"
        "• اخفاء رساله التنظيف\n"
        "• اظهار رساله التنظيف",
        reply_markup=markup,
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("autoclean_"))
def auto_clean_callback(call):
    parts = call.data.split("_")
    # autoclean_hide_{chat} | autoclean_show_{chat} | autoclean_off_{chat} | autoclean_{chat}_{min}
    if len(parts) >= 2 and parts[1] in ("hide", "show", "off"):
        action = parts[1]
        chat_id = int(parts[2])
        if action == "hide":
            set_group_setting(chat_id, "hide_clean_msg", 1)
            bot.answer_callback_query(call.id, "تم الإخفاء")
            bot.edit_message_text("• تم إخفاء رسالة التنظيف التلقائي", call.message.chat.id, call.message.message_id)
        elif action == "show":
            set_group_setting(chat_id, "hide_clean_msg", 0)
            bot.answer_callback_query(call.id, "تم الإظهار")
            bot.edit_message_text("• تم إظهار رسالة التنظيف التلقائي", call.message.chat.id, call.message.message_id)
        else:
            set_group_setting(chat_id, "auto_clean", 0)
            bot.answer_callback_query(call.id, "تم التعطيل")
            bot.edit_message_text("• تم تعطيل التنظيف التلقائي", call.message.chat.id, call.message.message_id)
        return
    chat_id = int(parts[1])
    minutes = int(parts[2])
    set_group_setting(chat_id, "auto_clean", 1)
    set_group_setting(chat_id, "auto_clean_minutes", minutes)
    bot.answer_callback_query(call.id)
    bot.edit_message_text(f"• تم تفعيل التنظيف التلقائي كل {minutes} دقيقة", call.message.chat.id, call.message.message_id)

# ====================== قفل الأوامر ======================

def handle_lock_command(message, cmd: str):
    chat_id = message.chat.id
    user_id = message.from_user.id

    # بالخاص = قفل عام لكل القروبات (Dev فقط)
    is_private = message.chat.type == "private"
    if is_private:
        if not _is_dev_user(user_id):
            bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        store_chat_id = 0  # عام
    else:
        if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 5:
            reply_no_permission(message, "مالك اساسي")
            return
        store_chat_id = chat_id

    cmd = cmd.strip().lower()
    # إصلاح لو انقص حرف الألف بالغلط من قبل
    if cmd in ("يدي", "يديي") or cmd.startswith("يدي"):
        cmd = "ا" + cmd

    if not cmd:
        bot.reply_to(message, "• اكتب اسم الأمر بعد قفل امر\nمثال: قفل امر ايدي")
        return

    aliases_map = {
        "ايدي": ["ايدي", "آيدي", "أيدي", "ايديي", "آيديي", "أيدي"],
        "آيدي": ["ايدي", "آيدي", "أيدي", "ايديي", "آيديي", "أيدي"],
        "أيدي": ["ايدي", "آيدي", "أيدي", "ايديي", "آيديي", "أيدي"],
        "كتم": ["كتم"],
        "حظر": ["حظر", "بان"],
        "بان": ["حظر", "بان"],
        "تقييد": ["تقييد"],
        "تحذير": ["تحذير"],
        "كشف": ["كشف"],
        "همسه": ["همسه", "اهمس", "همسة", "ه"],
        "اهمس": ["همسه", "اهمس", "همسة", "ه"],
    }
    cmds = aliases_map.get(cmd, [cmd])

    user_states[user_id] = {
        "state": "lock_cmd_rank",
        "chat_id": store_chat_id,
        "command": cmd,
        "commands": cmds,
        "is_global": is_private,
    }
    scope = "بكل القروبات" if is_private else "بهالقروب"
    bot.reply_to(message,
        f"• حدد الرتبة المطلوبة لاستخدام أمر 「{cmd}」 ({scope})\n"
        f"اكتب اسم الرتبة:\n"
        f"Dev | Dev2 | Myth | مالك اساسي | مالك | مدير | مميز | عضو")

@bot.message_handler(func=lambda m: m.from_user.id in user_states and user_states[m.from_user.id].get("state") == "lock_cmd_rank")
def receive_lock_rank(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    rank_text = message.text.strip()

    rank_key = None
    for k, v in RANKS.items():
        if rank_text.lower() in [k, v["name"].lower(), v["name"]]:
            rank_key = k
            break

    if not rank_key:
        # محاولة تطابق
        mapping = {
            "dev": "dev", "ديف": "dev",
            "dev2": "dev2", "ديف2": "dev2",
            "myth": "myth_g", "ميث": "myth_g",
            "مالك اساسي": "owner_m", "مالك أساسي": "owner_m",
            "مالك": "owner",
            "مدير": "manager",
            "مميز": "vip",
            "عضو": "member"
        }
        rank_key = mapping.get(rank_text.lower())

    if not rank_key:
        bot.reply_to(message, "رتبة غير معروفة، جرب مرة ثانية")
        return

    level = get_rank_level(rank_key)
    cmds = state.get("commands") or [state["command"]]
    for c in cmds:
        lock_command(state["chat_id"], c, level)
    scope = "بكل القروبات" if state.get("is_global") or state["chat_id"] == 0 else "بهالقروب"
    bot.reply_to(message, f"• تم قفل أمر ({state['command']}) لرتبة {get_rank_name(rank_key)} وأعلى\n• النطاق: {scope}")
    del user_states[user_id]

def handle_unlock_command(message, cmd: str):
    chat_id = message.chat.id
    user_id = message.from_user.id
    cmd = (cmd or "").strip().lower()
    if cmd in ("يدي", "يديي"):
        cmd = "ا" + cmd

    is_private = message.chat.type == "private"
    if is_private:
        if not _is_dev_user(user_id):
            bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        store_id = 0
        scope = "بكل القروبات"
    else:
        if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 5:
            reply_no_permission(message, "مالك اساسي")
            return
        store_id = chat_id
        scope = "بهالقروب"

    aliases = {
        "ايدي": ["ايدي", "آيدي", "أيدي", "ايديي", "آيديي", "أيدي"],
        "آيدي": ["ايدي", "آيدي", "أيدي", "ايديي", "آيديي", "أيدي"],
    }
    for c in aliases.get(cmd, [cmd]):
        unlock_command(store_id, c)
    bot.reply_to(message, f"• تم فتح أمر ({cmd})\n• النطاق: {scope}")

# ====================== اضف رد ======================

@bot.message_handler(func=lambda m: m.from_user.id in user_states and user_states[m.from_user.id].get("state") == "add_reply_trigger")
def add_reply_trigger(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    trigger = message.text.strip()
    user_states[user_id] = {"state": "add_reply_text", "chat_id": state["chat_id"], "trigger": trigger}
    bot.reply_to(message, "• طيب عطني الرد اللي تبيني ارد فيه")

@bot.message_handler(func=lambda m: m.from_user.id in user_states and user_states[m.from_user.id].get("state") == "add_reply_text")
def add_reply_text(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    reply = message.text.strip()
    add_custom_reply(state["chat_id"], state["trigger"], reply)
    bot.reply_to(message, f"• تم إضافة الرد\nكل ما ينكتب 「{state['trigger']}」 البوت بيرد 「{reply}」")
    del user_states[user_id]

# ====================== اضف امر ======================

@bot.message_handler(func=lambda m: m.from_user.id in user_states and user_states[m.from_user.id].get("state") == "add_alias_original")
def add_alias_original(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    original = message.text.strip()
    user_states[user_id] = {"state": "add_alias_new", "chat_id": state["chat_id"], "original": original}
    bot.reply_to(message, "• ممتاز وش تبي تخلي الكلمه اللي بتجي بدالها")

@bot.message_handler(func=lambda m: m.from_user.id in user_states and user_states[m.from_user.id].get("state") == "add_alias_new")
def add_alias_new(message):
    user_id = message.from_user.id
    state = user_states[user_id]
    alias = message.text.strip()
    add_command_alias(state["chat_id"], state["original"], alias)
    bot.reply_to(message, f"• تم\nالحين تقدر تكتب 「{alias}」 بدل 「{state['original']}」")
    del user_states[user_id]

# ====================== اذاعة ======================

def handle_broadcast(message):
    if not _is_dev_user(message.from_user.id):
        bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
        return
    if not message.reply_to_message:
        bot.reply_to(message, "• رد على الرسالة اللي تبي تذيعها واكتب اذاعه")
        return

    # تسجيل المرسل أيضاً
    try:
        add_bot_user(message.from_user.id)
    except Exception:
        pass

    users = get_all_bot_users()
    # إزالة تكرار
    users = list(dict.fromkeys(users))
    if not users:
        bot.reply_to(message, "• ما في مستخدمين محفوظين بعد\n(أي شخص يضغط /start بالخاص ينحفظ للإذاعة)")
        return

    status = bot.reply_to(message, f"• جاري الإذاعة لـ {len(users)} مستخدم\n• لا تقفل البوت...")
    success = 0
    fail = 0
    reply_msg = message.reply_to_message

    def _send_one(uid):
        ct = reply_msg.content_type
        if ct == "text":
            bot.send_message(uid, reply_msg.text or reply_msg.html_text or "")
        elif ct == "photo":
            bot.send_photo(uid, reply_msg.photo[-1].file_id, caption=reply_msg.caption)
        elif ct == "video":
            bot.send_video(uid, reply_msg.video.file_id, caption=reply_msg.caption)
        elif ct == "document":
            bot.send_document(uid, reply_msg.document.file_id, caption=reply_msg.caption)
        elif ct == "voice":
            bot.send_voice(uid, reply_msg.voice.file_id, caption=reply_msg.caption)
        elif ct == "audio":
            bot.send_audio(uid, reply_msg.audio.file_id, caption=reply_msg.caption)
        elif ct == "sticker":
            bot.send_sticker(uid, reply_msg.sticker.file_id)
        elif ct == "animation":
            bot.send_animation(uid, reply_msg.animation.file_id, caption=reply_msg.caption)
        elif ct == "video_note":
            bot.send_video_note(uid, reply_msg.video_note.file_id)
        else:
            bot.forward_message(uid, message.chat.id, reply_msg.message_id)

    for i, uid in enumerate(users):
        try:
            _send_one(uid)
            success += 1
        except Exception:
            # محاولة ثانية بعد ثانية
            try:
                time.sleep(0.3)
                _send_one(uid)
                success += 1
            except Exception:
                fail += 1
        # تأخير خفيف عشان ما ينحظر البوت
        time.sleep(0.07)
        if (i + 1) % 25 == 0:
            try:
                bot.edit_message_text(
                    f"• جاري الإذاعة... {i+1}/{len(users)}\n• نجح: {success} | فشل: {fail}",
                    message.chat.id, status.message_id,
                )
            except Exception:
                pass

    try:
        bot.edit_message_text(
            f"• تمت الإذاعة\n• المستهدفين: {len(users)}\n• نجح: {success}\n• فشل: {fail}\n\n"
            f"• الفشل غالباً لأن المستخدم حظر البوت أو ما سوّى /start",
            message.chat.id, status.message_id,
        )
    except Exception:
        bot.reply_to(message, f"• تمت الإذاعة\n• نجح: {success}\n• فشل: {fail}")

# ====================== المقيدين ======================

def handle_list_restricted(message):
    chat_id = message.chat.id
    users = get_restricted_users(chat_id)
    if not users:
        bot.reply_to(message, "• مافيه مقيدين")
        return
    lines = []
    for uid in users:
        try:
            member = bot.get_chat_member(chat_id, uid)
            u = member.user
            if u.username:
                lines.append(f"@{u.username}")
            else:
                lines.append(get_user_mention(u))
        except:
            lines.append(str(uid))
    bot.reply_to(message, "• المقيدين:\n" + "\n".join(lines))

# ====================== قوائم الرتب ======================

def handle_all_ranks_list(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 5:
        reply_no_permission(message, "مالك اساسي")
        return

    # كل الرتب ما عدا عضو و dev (المطور)
    ranks_to_show = [
        ("dev2", "Dev²🎖"),
        ("myth_g", "Myth🎖"),
        ("myth", "Myth"),
        ("owner_m", "مالك اساسي"),
        ("owner", "مالك"),
        ("manager", "مدير"),
        ("vip", "مميز"),
    ]

    lines = ["• قائمة الرتب\n━━━━━━━━━━━"]
    for key, name in ranks_to_show:
        users = get_users_by_rank(chat_id, key)
        count = len(users)
        lines.append(f"• {name} ↤ {count}")
        if users:
            for uid in users[:8]:  # نعرض أول 8 فقط عشان ما تطول
                try:
                    member = bot.get_chat_member(chat_id, uid)
                    lines.append(f"   └ {get_user_mention(member.user)}")
                except:
                    lines.append(f"   └ {uid}")
            if count > 8:
                lines.append(f"   └ ... و {count - 8} غيرهم")

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        btn("تنظيف Dev²", style="danger", callback_data=f"clean_rank_{chat_id}_dev2"),
        btn("تنظيف MY", style="danger", callback_data=f"clean_rank_{chat_id}_myth_g"),
    )
    markup.add(
        btn("تنظيف M", style="danger", callback_data=f"clean_rank_{chat_id}_myth"),
        btn("تنظيف مالك اساسي", style="danger", callback_data=f"clean_rank_{chat_id}_owner_m"),
    )
    markup.add(
        btn("تنظيف مالك", style="danger", callback_data=f"clean_rank_{chat_id}_owner"),
        btn("تنظيف مدير", style="danger", callback_data=f"clean_rank_{chat_id}_manager"),
    )
    markup.add(
        btn("تنظيف مميز", style="danger", callback_data=f"clean_rank_{chat_id}_vip"),
    )

    bot.reply_to(message, "\n".join(lines), reply_markup=markup)

def handle_rank_list(message, rank_key):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 8:
        reply_no_permission(message, "Dev²")
        return

    users = get_users_by_rank(chat_id, rank_key)
    rank_name = get_rank_name(rank_key)
    if not users:
        bot.reply_to(message, f"• لا يوجد أحد برتبة {rank_name}")
        return

    lines = [f"• قائمة {rank_name} ({len(users)}):\n"]
    for uid in users:
        try:
            member = bot.get_chat_member(chat_id, uid)
            lines.append(get_user_mention(member.user))
        except:
            lines.append(str(uid))

    markup = InlineKeyboardMarkup()
    markup.add(btn("تنظيف القائمة", style="danger", callback_data=f"clean_rank_{chat_id}_{rank_key}"))
    bot.reply_to(message, "\n".join(lines), reply_markup=markup)

def handle_clean_rank_list(message, rank_key):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 8:
        reply_no_permission(message, "Dev²")
        return
    count = demote_all_by_rank(chat_id, rank_key)
    bot.reply_to(message, f"• تم تنزيل ({count}) من رتبة {get_rank_name(rank_key)}")

@bot.callback_query_handler(func=lambda call: call.data.startswith("clean_rank_"))
def clean_rank_callback(call):
    parts = call.data.split("_")
    chat_id = int(parts[2])
    rank_key = parts[3]
    user_id = call.from_user.id
    if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 8:
        bot.answer_callback_query(call.id, "ما عندك صلاحية", show_alert=True)
        return
    count = demote_all_by_rank(chat_id, rank_key)
    bot.answer_callback_query(call.id)
    bot.edit_message_text(f"• تم تنزيل ({count}) من رتبة {get_rank_name(rank_key)}",
                          call.message.chat.id, call.message.message_id)

# ====================== رفع / تنزيل مشرف ======================

def handle_promote_admin(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: رفع مشرف @username")
        return

    if target.id == user_id:
        bot.reply_to(message, "• ما تقدر ترفع نفسك مشرف")
        return

    if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 5:
        reply_no_permission(message, "مالك اساسي")
        return

    # حفظ الهدف في الحالة
    user_states[user_id] = {
        "state": "promote_admin_perms",
        "chat_id": chat_id,
        "target_id": target.id,
        "perms": {
            "can_change_info": False,
            "can_delete_messages": False,
            "can_invite_users": False,
            "can_restrict_members": False,
            "can_pin_messages": False,
            "can_promote_members": False,
            "can_manage_topics": False,
        }
    }
    send_admin_perm_keyboard(message, user_id)

def send_admin_perm_keyboard(message, user_id):
    st = user_states.get(user_id)
    if not st:
        return
    perms = st["perms"]
    labels = {
        "can_change_info": "تغيير المعلومات",
        "can_delete_messages": "مسح الرسائل",
        "can_invite_users": "إضافة مستخدمين",
        "can_restrict_members": "حظر المستخدمين",
        "can_pin_messages": "تثبيت الرسائل",
        "can_promote_members": "إضافة مشرفين",
        "can_manage_topics": "إدارة المواضيع",
    }
    markup = InlineKeyboardMarkup(row_width=1)
    for key, label in labels.items():
        status = "✅" if perms[key] else "❌"
        markup.add(btn(f"{status} {label}", style="success" if perms[key] else "danger", callback_data=f"aperm_{key}"))
    markup.add(btn("تأكيد الرفع", style="success", callback_data="aperm_confirm"))
    markup.add(btn("إلغاء", style="danger", callback_data="aperm_cancel"))

    try:
        bot.edit_message_text("• حدد الصلاحيات ثم اضغط تأكيد:",
                              message.chat.id, message.message_id, reply_markup=markup)
    except:
        bot.reply_to(message, "• حدد الصلاحيات ثم اضغط تأكيد:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("aperm_"))
def admin_perm_callback(call):
    user_id = call.from_user.id
    if user_id not in user_states or user_states[user_id].get("state") != "promote_admin_perms":
        bot.answer_callback_query(call.id, "انتهت الجلسة", show_alert=True)
        return

    action = call.data.replace("aperm_", "")
    st = user_states[user_id]

    if action == "cancel":
        del user_states[user_id]
        bot.answer_callback_query(call.id)
        bot.edit_message_text("• تم الإلغاء", call.message.chat.id, call.message.message_id)
        return

    if action == "confirm":
        chat_id = st["chat_id"]
        target_id = st["target_id"]
        p = st["perms"]
        try:
            # نجيب صلاحيات البوت نفسه عشان ما نعطي صلاحية ما يملكها
            me = bot.get_me()
            bot_member = bot.get_chat_member(chat_id, me.id)

            def bot_has(attr):
                return bool(getattr(bot_member, attr, False))

            # فقط الصلاحيات اللي البوت يملكها
            kwargs = {
                "can_change_info": p["can_change_info"] and bot_has("can_change_info"),
                "can_delete_messages": p["can_delete_messages"] and bot_has("can_delete_messages"),
                "can_invite_users": p["can_invite_users"] and bot_has("can_invite_users"),
                "can_restrict_members": p["can_restrict_members"] and bot_has("can_restrict_members"),
                "can_pin_messages": p["can_pin_messages"] and bot_has("can_pin_messages"),
                "can_promote_members": p["can_promote_members"] and bot_has("can_promote_members"),
            }

            # مواضيع (لو متاحة)
            if bot_has("can_manage_topics"):
                kwargs["can_manage_topics"] = p.get("can_manage_topics", False)

            bot.promote_chat_member(chat_id, target_id, **kwargs)

            try:
                member = bot.get_chat_member(chat_id, target_id)
                mention = get_user_mention(member.user)
            except:
                mention = str(target_id)
            bot.edit_message_text(f"• تم رفع {mention} مشرف بالصلاحيات المحددة",
                                  call.message.chat.id, call.message.message_id)
        except Exception as e:
            err = str(e)
            tip = ""
            if "RIGHT_FORBIDDEN" in err or "not enough rights" in err.lower():
                tip = "\n\nتأكد إن البوت أدمن و\n• عنده صلاحية إضافة مشرفين\n• ومنشأه من المالك مباشرة (مو من مشرف ثاني)"
            bot.edit_message_text(f"• فشل الرفع{tip}\n<code>{err}</code>",
                                  call.message.chat.id, call.message.message_id)
        del user_states[user_id]
        bot.answer_callback_query(call.id)
        return

    # تبديل صلاحية
    if action in st["perms"]:
        st["perms"][action] = not st["perms"][action]
        bot.answer_callback_query(call.id)
        send_admin_perm_keyboard(call.message, user_id)

def handle_demote_admin(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: تنزيل مشرف @username")
        return

    if not is_owner(user_id) and get_rank_level(get_user_rank(user_id, chat_id)) < 5:
        reply_no_permission(message, "مالك اساسي")
        return

    if is_owner(target.id):
        bot.reply_to(message, "ما تقدر تنزل المطور من الإشراف")
        return

    try:
        member = bot.get_chat_member(chat_id, target.id)
        if member.status == "creator":
            bot.reply_to(message, "• ما أقدر أنزل مالك القروب")
            return
        if member.status not in ("administrator",):
            bot.reply_to(message, "• هذا الشخص مو مشرف بالقروب")
            return
    except Exception:
        pass

    try:
        # تنزيل من إشراف تيليجرام (كل الصلاحيات = False)
        kwargs = dict(
            chat_id=chat_id,
            user_id=target.id,
            can_change_info=False,
            can_post_messages=False,
            can_edit_messages=False,
            can_delete_messages=False,
            can_invite_users=False,
            can_restrict_members=False,
            can_pin_messages=False,
            can_promote_members=False,
            can_manage_video_chats=False,
            can_manage_chat=False,
            can_manage_topics=False,
            is_anonymous=False,
        )
        try:
            bot.promote_chat_member(**kwargs)
        except TypeError:
            # نسخ قديمة بدون بعض الحقول
            bot.promote_chat_member(
                chat_id, target.id,
                can_change_info=False,
                can_delete_messages=False,
                can_invite_users=False,
                can_restrict_members=False,
                can_pin_messages=False,
                can_promote_members=False,
            )
        bot.reply_to(message, f"• تم تنزيل {get_user_mention(target)} من إشراف القروب")
    except Exception as e:
        err = str(e)
        if "CHAT_ADMIN_REQUIRED" in err or "not enough rights" in err.lower():
            bot.reply_to(message, "• فشل التنزيل\nالبوت لازم يكون أدمن وعنده صلاحية إضافة مشرفين، وما يكون المشرف أعلى من البوت")
        else:
            bot.reply_to(message, f"• فشل التنزيل من الإشراف\n<code>{err[:150]}</code>")

# ====================== منشن الكل ======================


def handle_group_owner_cmd(message):
    chat_id = message.chat.id
    verified = int(get_group_setting(chat_id, "verified", 0) or 0)
    if not verified:
        markup = InlineKeyboardMarkup()
        # رابط المطور
        try:
            dev = bot.get_chat(OWNER_ID)
            if getattr(dev, "username", None):
                markup.add(btn("تواصل مع المطور", style="primary", url=f"https://t.me/{dev.username}"))
            else:
                markup.add(btn("تواصل مع المطور", style="primary", url=f"tg://user?id={OWNER_ID}"))
        except Exception:
            markup.add(btn("تواصل مع المطور", style="primary", url=f"tg://user?id={OWNER_ID}"))
        text = (
            "• عذرًا عزيزي هذا الأمر متاح للقروبات الموثقة من قبل مطور البوت\n\n"
            "- لتوثيق قروبك اكتب : طلب توثيق\n"
            "• أو تواصل مع المطور بالأسفل\n\n"
            "• يجب ان يتواصل مع المطور مالك القروب الأساسي\n"
            "- ويجب ان يكون حسابه غير وهمي\n\n"
            "- ويقدم رابط القروب بالرسالة\n"
            "-"
        )
        bot.reply_to(message, text, reply_markup=markup)
        return

    # موثق — عرض بيانات المالك
    owner = None
    try:
        for adm in bot.get_chat_administrators(chat_id):
            if adm.status == "creator":
                owner = adm.user
                break
    except Exception:
        owner = None
    if not owner:
        bot.reply_to(message, "• ما قدرت أجيب بيانات المالك")
        return

    name = get_user_name(owner)
    uname = f"@{owner.username}" if owner.username else "لا يوجد"
    rank = display_rank_name(owner.id, chat_id)
    uid = owner.id
    # تاريخ إنشاء الحساب غير متوفر رسمياً من تيليجرام
    created = "غير متاح من تيليجرام"

    caption = (
        f"• اسم المالك : {get_user_mention(owner)}\n"
        f"• اليوزر : {uname}\n"
        f"• الرتبة : {rank}\n"
        f"• الايدي : <code>{uid}</code>\n"
        f"• تاريخ إنشاء الحساب : {created}"
    )
    try:
        photos = bot.get_user_profile_photos(owner.id, limit=1)
        if photos.total_count > 0:
            file_id = photos.photos[0][-1].file_id
            bot.send_photo(chat_id, file_id, caption=caption, reply_to_message_id=message.message_id)
            return
    except Exception:
        pass
    bot.reply_to(message, caption)


def handle_mention_all(message, original_text=""):
    chat_id = message.chat.id
    user_id = message.from_user.id

    if not check_command_permission(user_id, chat_id, "@all", 4):
        reply_no_permission(message, "مالك")
        return

    prefix = ""
    if original_text:
        prefix = re.sub(r'@all', '', original_text, flags=re.IGNORECASE).strip()
        if prefix:
            prefix = prefix + "\n"

    # رد على نفس الرسالة لو الأمر بالرد
    reply_id = None
    if message.reply_to_message:
        reply_id = message.reply_to_message.message_id

    users_map = {}  # user_id -> mention

    def _put(uid, mention):
        try:
            uid = int(uid)
        except Exception:
            return
        if uid and mention and uid not in users_map:
            users_map[uid] = mention

    pyro_err = None
    # 1) السيشن — المصدر الأساسي لكل الأعضاء
    try:
        if music_mod is None:
            raise RuntimeError("موديول الميوزك/السيشن مو محمّل (pyrogram)")
        detailed = music_mod.get_all_chat_members_detailed(chat_id)
        for item in (detailed or []):
            uid = item.get("id")
            un = item.get("username")
            fn = (item.get("name") or str(uid)).replace("<", "").replace(">", "")
            mention = f"@{un}" if un else f'<a href="tg://user?id={uid}">{fn}</a>'
            _put(uid, mention)
            try:
                upsert_chat_member(chat_id, uid, username=un, full_name=fn)
            except Exception:
                pass
    except Exception as e:
        pyro_err = str(e)
        print(f"@all pyrogram error: {e}")

    # 2) المحفوظين مسبقاً
    try:
        for row in get_chat_members_list(chat_id):
            uid = row["user_id"]
            un = row["username"]
            fn = (row["full_name"] or str(uid)).replace("<", "").replace(">", "")
            mention = f"@{un}" if un else f'<a href="tg://user?id={uid}">{fn}</a>'
            _put(uid, mention)
    except Exception:
        pass

    # 3) الأدمن
    try:
        for adm in bot.get_chat_administrators(chat_id):
            u = adm.user
            if u.is_bot:
                continue
            mention = f"@{u.username}" if u.username else get_user_mention(u)
            _put(u.id, mention)
    except Exception:
        pass

    # 4) المتفاعلين
    try:
        for row in get_top_interactors(chat_id, 3000):
            uid = row["user_id"]
            if uid in users_map:
                continue
            try:
                u = bot.get_chat_member(chat_id, uid).user
                if u.is_bot:
                    continue
                mention = f"@{u.username}" if u.username else get_user_mention(u)
                _put(uid, mention)
            except Exception:
                _put(uid, f'<a href="tg://user?id={uid}">{uid}</a>')
    except Exception:
        pass

    all_mentions = list(users_map.values())
    if not all_mentions:
        err = f"\n<code>{pyro_err[:180]}</code>" if pyro_err else ""
        bot.reply_to(message, "• ما قدرت أجيب الأعضاء" + err)
        return

    # الشكل المطلوب:
    # #all
    # @user1 , @user2
    head = prefix  # ممكن يكون فاضي أو كلام + سطر
    batch = []
    first = True
    for i, m in enumerate(all_mentions):
        batch.append(m)
        if len(batch) == 10 or i == len(all_mentions) - 1:
            body = " , ".join(batch)
            if first:
                text = f"{head}#all\n{body}"
                first = False
            else:
                text = f"#all\n{body}"
            try:
                bot.send_message(
                    chat_id,
                    text,
                    disable_web_page_preview=True,
                    reply_to_message_id=reply_id,
                )
            except Exception:
                try:
                    bot.send_message(chat_id, text, disable_web_page_preview=True)
                except Exception:
                    pass
            batch = []
            time.sleep(0.35)


# ====================== تنظيف حسب النوع ======================

def handle_clean_by_type(message, mtype: str, label: str):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not check_command_permission(user_id, chat_id, "تنظيف الشات", 3):
        reply_no_permission(message, "مدير")
        return
    rows = get_cleanable(chat_id)
    count = 0
    for row in rows:
        if row["msg_type"] != mtype:
            continue
        mid = row["message_id"]
        if is_excepted(chat_id, mid):
            remove_cleanable(chat_id, mid)
            continue
        try:
            bot.delete_message(chat_id, mid)
            count += 1
        except Exception:
            pass
        remove_cleanable(chat_id, mid)
    bot.reply_to(message, f"تم مسح ({count}) من {label}")

def handle_pin(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not message.reply_to_message:
        bot.reply_to(message, "• رد على الرسالة اللي تبي تثبتها")
        return
    if not check_command_permission(user_id, chat_id, "تثبيت", 3):
        reply_no_permission(message, "مدير")
        return
    try:
        bot.pin_chat_message(chat_id, message.reply_to_message.message_id, disable_notification=False)
        bot.reply_to(message, "• تم تثبيت الرسالة")
    except Exception as e:
        bot.reply_to(message, f"• فشل التثبيت\nتأكد صلاحية تثبيت الرسائل للبوت\n<code>{str(e)[:100]}</code>")

def handle_unpin(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not check_command_permission(user_id, chat_id, "تثبيت", 3):
        reply_no_permission(message, "مدير")
        return
    try:
        if message.reply_to_message:
            bot.unpin_chat_message(chat_id, message.reply_to_message.message_id)
        else:
            bot.unpin_chat_message(chat_id)
        bot.reply_to(message, "• تم إلغاء التثبيت")
    except Exception as e:
        bot.reply_to(message, f"• فشل: {e}")

def handle_global_mute(message):
    user_id = message.from_user.id
    if not is_owner(user_id):
        reply_no_permission(message, "Dev")
        return
    target = extract_target(message)
    if not target:
        bot.reply_to(message, "• رد على الشخص أو منشنه\nمثال: كتم عام @username")
        return
    if is_owner(target.id):
        bot.reply_to(message, "ما تقدر تكتم المطور")
        return
    global_mute_user(target.id, user_id)
    bot.reply_to(message, f"• تم كتم {get_user_mention(target)} عام\n(بكل القروبات)")

def handle_clear_global_muted(message):
    if not is_owner(message.from_user.id):
        reply_no_permission(message, "Dev")
        return
    count = clear_global_muted()
    bot.reply_to(message, f"• تم مسح ({count}) من المكتومين عام")

def handle_list_global_muted(message):
    if not is_owner(message.from_user.id):
        reply_no_permission(message, "Dev")
        return
    users = get_global_muted_users()
    if not users:
        bot.reply_to(message, "• مافيه مكتومين عام")
        return
    lines = ["• المكتومين عام:"]
    for uid in users:
        lines.append(f"• <code>{uid}</code>")
    bot.reply_to(message, "\n".join(lines))

def handle_strict_menu(message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    if not check_command_permission(user_id, chat_id, "الحماية المشددة", 5):
        reply_no_permission(message, "مالك اساسي")
        return
    strict = get_group_setting(chat_id, "strict_protection", 0) == 1
    anti = get_group_setting(chat_id, "anti_mass_ban", 0) == 1
    markup = InlineKeyboardMarkup()
    markup.add(btn(
        f"الحماية العامة {'✅' if strict else '❌'}",
        style="success" if strict else "danger",
        callback_data="strict_toggle_protection"
    ))
    markup.add(btn(
        f"منع حظر الأعضاء المتكرر {'✅' if anti else '❌'}",
        style="success" if anti else "danger",
        callback_data="strict_toggle_massban"
    ))
    bot.reply_to(
        message,
        "• أوامر الحماية المشددة\n"
        "اضغط الزر للتفعيل/التعطيل\n"
        "🟢 مفعّل | 🔴 معطّل",
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("strict_toggle_"))
def strict_callbacks(call):
    chat_id = call.message.chat.id
    user_id = call.from_user.id
    if not check_command_permission(user_id, chat_id, "الحماية المشددة", 5):
        bot.answer_callback_query(call.id, "ما عندك صلاحية", show_alert=True)
        return
    key = "strict_protection" if call.data.endswith("protection") else "anti_mass_ban"
    cur = get_group_setting(chat_id, key, 0)
    set_group_setting(chat_id, key, 0 if cur == 1 else 1)
    bot.answer_callback_query(call.id, "تم")
    # إعادة رسم القائمة
    strict = get_group_setting(chat_id, "strict_protection", 0) == 1
    anti = get_group_setting(chat_id, "anti_mass_ban", 0) == 1
    markup = InlineKeyboardMarkup()
    markup.add(btn(
        f"الحماية العامة {'✅' if strict else '❌'}",
        style="success" if strict else "danger",
        callback_data="strict_toggle_protection"
    ))
    markup.add(btn(
        f"منع حظر الأعضاء المتكرر {'✅' if anti else '❌'}",
        style="success" if anti else "danger",
        callback_data="strict_toggle_massban"
    ))
    try:
        bot.edit_message_reply_markup(chat_id, call.message.message_id, reply_markup=markup)
    except Exception:
        pass

# تتبع الحظر المتكرر
_mass_ban_track = {}  # admin_id -> [timestamps]

@bot.chat_member_handler(func=lambda m: True)
def on_chat_member_update(update):
    try:
        chat_id = update.chat.id
        if get_group_setting(chat_id, "anti_mass_ban", 0) != 1:
            return
        old = update.old_chat_member
        new = update.new_chat_member
        # اكتشاف حظر
        if old and new and old.status not in ("kicked", "left") and new.status == "kicked":
            actor = update.from_user
            if not actor or actor.is_bot or is_owner(actor.id):
                return
            now = time.time()
            arr = _mass_ban_track.setdefault(actor.id, [])
            arr.append(now)
            _mass_ban_track[actor.id] = [t for t in arr if now - t < 120]
            if len(_mass_ban_track[actor.id]) >= 3:
                mentions = []
                try:
                    for adm in bot.get_chat_administrators(chat_id):
                        if adm.status in ("creator", "administrator") and not adm.user.is_bot:
                            mentions.append(get_user_mention(adm.user))
                except Exception:
                    pass
                # محاولة تنزيل إشرافه + تقييده
                demoted = False
                restricted = False
                try:
                    bot.promote_chat_member(
                        chat_id, actor.id,
                        can_change_info=False,
                        can_delete_messages=False,
                        can_invite_users=False,
                        can_restrict_members=False,
                        can_pin_messages=False,
                        can_promote_members=False,
                        can_manage_chat=False,
                        can_manage_video_chats=False,
                    )
                    demoted = True
                except Exception:
                    pass
                try:
                    bot.restrict_chat_member(
                        chat_id, actor.id,
                        permissions=ChatPermissions(can_send_messages=False),
                    )
                    restricted = True
                    try:
                        restrict_user(actor.id, chat_id, 0)
                    except Exception:
                        pass
                except Exception:
                    pass
                status_bits = []
                if demoted:
                    status_bits.append("تم تنزيله من الإشراف")
                if restricted:
                    status_bits.append("تم تقييده")
                if not status_bits:
                    status_bits.append("ما قدرت أنزله/أقيده — تدخلوا المشرفين")
                text = (
                    f"⚠️ تحذيررر: حظر متكرر\n"
                    f"• بواسطة {get_user_mention(actor)}\n"
                    f"• أكثر من 3 حظر خلال دقيقتين\n"
                    f"• {' | '.join(status_bits)}\n\n"
                    + " ".join(mentions[:15])
                )
                try:
                    bot.send_message(chat_id, text)
                except Exception:
                    pass
                _mass_ban_track[actor.id] = []
    except Exception:
        pass

# ====================== تنظيف الشات ======================

def handle_clean_chat(message):
    chat_id = message.chat.id
    user_id = message.from_user.id

    if not check_command_permission(user_id, chat_id, "تنظيف الشات", 3):
        reply_no_permission(message, "مدير")
        return

    status = bot.reply_to(message, "• جاري تنظيف الشات...")

    counts = {"media": 0, "sticker": 0, "voice": 0, "link": 0, "edited": 0, "mention": 0}
    rows = get_cleanable(chat_id)

    for row in rows:
        mid = row["message_id"]
        mtype = row["msg_type"]
        if is_excepted(chat_id, mid):
            remove_cleanable(chat_id, mid)
            continue
        try:
            bot.delete_message(chat_id, mid)
            counts[mtype] = counts.get(mtype, 0) + 1
            remove_cleanable(chat_id, mid)
        except:
            remove_cleanable(chat_id, mid)

    clear_cleanable(chat_id)

    text = (
        f"تم حذف ({counts.get('media', 0)}) من الوسائط\n"
        f"تم حذف ({counts.get('sticker', 0)}) من الملصقات\n"
        f"تم حذف ({counts.get('voice', 0)}) من الصوتيات\n"
        f"تم حذف ({counts.get('link', 0)}) من الروابط\n"
        f"تم حذف ({counts.get('edited', 0)}) من الرسائل المعدلة\n"
        f"تم حذف ({counts.get('mention', 0)}) من المنشنات"
    )
    try:
        bot.edit_message_text(text, chat_id, status.message_id)
    except:
        bot.send_message(chat_id, text)

def handle_clear_chat(message):
    chat_id = message.chat.id
    user_id = message.from_user.id

    if not check_command_permission(user_id, chat_id, "مسح الشات", 5):
        reply_no_permission(message, "مالك اساسي")
        return

    bot.reply_to(message, "• مسح الشات بالكامل غير مدعوم مباشرة من تيليجرام للبوتات بشكل آمن.\nاستخدم تنظيف الشات أو امسح يدوياً.")

def handle_delete_messages(message, num: int):
    chat_id = message.chat.id
    user_id = message.from_user.id

    if not check_command_permission(user_id, chat_id, "مسح رسائل", 3):
        reply_no_permission(message, "مدير")
        return

    if num > 200:
        num = 200

    bot.reply_to(message, f"• جاري محاولة مسح {num} رسالة...\n(تيليجرام يحد من الحذف الجماعي)")

# ====================== لوحة Dev ======================

def _dev_panel_markup():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        btn("إذاعة", style="primary", callback_data="dev_broadcast"),
        btn("المكتومين عام", style="danger", callback_data="dev_global_muted"),
    )
    markup.add(
        btn("مسح المكتومين عام", style="danger", callback_data="dev_clear_gmuted"),
        btn("إحصائيات", style="success", callback_data="dev_stats"),
    )
    markup.add(btn("إغلاق", style="danger", callback_data="dev_close"))
    return markup


def _is_dev_user(user_id: int) -> bool:
    if is_owner(user_id):
        return True
    return get_user_rank(user_id, 0) == "dev"


@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("dev_"))
def dev_panel_callbacks(call):
    user_id = call.from_user.id
    if not _is_dev_user(user_id):
        bot.answer_callback_query(call.id, "هذا الامر يخص Dev🎖", show_alert=True)
        try:
            bot.send_message(user_id, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
        except Exception:
            pass
        return

    action = call.data.replace("dev_", "")
    if action == "close":
        bot.answer_callback_query(call.id)
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        return

    if action == "broadcast":
        bot.answer_callback_query(call.id)
        bot.send_message(user_id, "• للإذاعة: أرسل الرسالة هنا ثم ارد عليها واكتب:\n<code>اذاعه</code>")
        return

    if action == "global_muted":
        bot.answer_callback_query(call.id)
        users = get_global_muted_users()
        if not users:
            bot.send_message(user_id, "• مافيه مكتومين عام")
        else:
            lines = ["• المكتومين عام:"] + [f"• <code>{u}</code>" for u in users]
            bot.send_message(user_id, "\n".join(lines))
        return

    if action == "clear_gmuted":
        bot.answer_callback_query(call.id)
        count = clear_global_muted()
        bot.send_message(user_id, f"• تم مسح ({count}) من المكتومين عام")
        return

    if action == "stats":
        bot.answer_callback_query(call.id)
        try:
            users = get_all_bot_users()
            n = len(users) if users else 0
        except Exception:
            n = 0
        bot.send_message(user_id, f"• المستخدمين المسجلين للإذاعة: {n}")
        return


# ====================== الخاص ======================

def handle_private(message):
    user_id = message.from_user.id
    text = (message.text or "").strip()

    # تسجيل المستخدم للإذاعة
    try:
        add_bot_user(user_id)
    except:
        pass

    text_lower = text.lower().strip() if text else ""

    # قفل/فتح أمر عام من الخاص (Dev)
    if text_lower.startswith("قفل امر ") or text_lower.startswith("قفل أمر "):
        prefix = "قفل أمر " if text_lower.startswith("قفل أمر ") else "قفل امر "
        handle_lock_command(message, text[len(prefix):].strip())
        return
    if text_lower.startswith("فتح امر ") or text_lower.startswith("فتح أمر "):
        prefix = "فتح أمر " if text_lower.startswith("فتح أمر ") else "فتح امر "
        handle_unlock_command(message, text[len(prefix):].strip())
        return
    if text_lower == "اضف رد":
        if not _is_dev_user(user_id):
            bot.send_message(user_id, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        user_states[user_id] = {"state": "add_reply_trigger", "chat_id": 0}
        bot.send_message(user_id, "• وس الرد اللي تبي تضيفه (بكل القروبات)")
        return
    if text_lower == "حذف رد":
        if not _is_dev_user(user_id):
            bot.send_message(user_id, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        user_states[user_id] = {"state": "delete_reply", "chat_id": 0}
        bot.send_message(user_id, "• وش الرد اللي تبي تحذفه؟\nاكتب الكلمة اللي تفعل الرد")
        return

    # دعم /start
    if text.startswith("/start"):
        # همسة صوتية — فتح الخاص وإرسال الفويس
        if "viewvoice_" in text:
            try:
                whisper_id = int(text.split("viewvoice_")[-1].split()[0])
                whisper = get_whisper(whisper_id)
                if not whisper:
                    bot.send_message(user_id, "• الهمسة غير موجودة")
                    return
                if user_id not in [whisper["from_user"], whisper["to_user"], OWNER_ID]:
                    bot.send_message(user_id, "• ما تقدر تشوف هذه الهمسة")
                    return
                content = whisper["message"] or ""
                if content.startswith("__VOICE__:"):
                    file_id = content.split(":", 1)[1]
                    bot.send_voice(user_id, file_id, caption="• همسة صوتية")
                else:
                    bot.send_message(user_id, f"• الهمسة:\n{content}")
            except Exception as e:
                bot.send_message(user_id, f"• فشل عرض الهمسة")
            return
        if "whisper_" in text:
            if user_id in user_states and user_states[user_id].get("state") == "waiting_whisper":
                bot.send_message(user_id, "• اكتب الهمسة أو أرسل فويس هنا")
                return
        if "replywhisper_" in text:
            try:
                whisper_id = int(text.split("replywhisper_")[-1].split()[0])
                whisper = get_whisper(whisper_id)
                if whisper and user_id == whisper["to_user"]:
                    user_states[user_id] = {
                        "state": "replying_whisper",
                        "to_user": whisper["from_user"],
                        "chat_id": whisper["chat_id"],
                        "whisper_id": whisper_id
                    }
                    bot.send_message(user_id, "• اكتب ردك على الهمسة وأرسله هنا")
                    return
            except:
                pass
        if "replywhisper" in text:
            if user_id in user_states and user_states[user_id].get("state") == "replying_whisper":
                bot.send_message(user_id, "• اكتب ردك على الهمسة وأرسله هنا")
                return
        # لوحة Dev فقط
        if _is_dev_user(user_id):
            bot.send_message(
                user_id,
                "• أهلاً بك مطور\n• لوحة تحكم Dev🎖\nاختر من الكيبورد تحت",
                reply_markup=_dev_reply_keyboard()
            )
        else:
            bot.send_message(user_id, "• أهلاً بك\nالبوت مخصص للمجموعات.\nتم تسجيلك لاستقبال الإذاعات.")
        return

    # لوحة من الخاص بالأمر + أزرار الكيبورد
    if text in ["اوامر", "أوامر", "لوحة", "اللوحة"]:
        if _is_dev_user(user_id):
            bot.send_message(user_id, "• لوحة تحكم Dev🎖", reply_markup=_dev_reply_keyboard())
        else:
            bot.send_message(user_id, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
        return
    if text == "إغلاق الكيبورد":
        bot.send_message(user_id, "• تم", reply_markup=ReplyKeyboardRemove())
        return
    if text in ["قائمة الرتب", "قائمة الفتح والقفل", "قائمة الاذاعه", "قائمة الحمايه", "قائمة اليوتيوب", "الاوامر", "إحصائيات"]:
        if not _is_dev_user(user_id):
            bot.send_message(user_id, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        if text == "قائمة الرتب":
            send_ranks_commands_help(message)
        elif text == "قائمة الفتح والقفل":
            send_lock_commands_help(message)
        elif text == "قائمة الاذاعه":
            bot.send_message(user_id, "• للإذاعة: أرسل رسالة ثم ارد عليها واكتب\n<code>اذاعه</code>")
        elif text == "قائمة الحمايه":
            send_manage_commands_help(message)
        elif text == "قائمة اليوتيوب":
            bot.send_message(user_id, "• يوت اسم الاغنية\n• بحث اسم الاغنية\n• شغل اسم الاغنية (بالكول على السيرفر)")
        elif text == "الاوامر":
            send_commands_menu(message)
        elif text == "إحصائيات":
            try:
                users = get_all_bot_users()
                n = len(users) if users else 0
            except Exception:
                n = 0
            bot.send_message(user_id, f"• المستخدمين المسجلين للإذاعة: {n}")
        return

    # حالات الانتظار
    if user_id in user_states:
        state = user_states[user_id].get("state")
        if state == "waiting_whisper":
            receive_whisper(message)
            return
        if state == "replying_whisper":
            # الرد يتحول لهمسة عادية في المجموعة
            st = user_states[user_id]
            to_user = st["to_user"]
            chat_id = st["chat_id"]
            from_mention = get_user_mention(message.from_user)
            try:
                to_member = bot.get_chat_member(chat_id, to_user)
                to_mention = get_user_mention(to_member.user)
            except:
                to_mention = str(to_user)

            new_whisper_id = save_whisper(user_id, to_user, chat_id, text)

            try:
                me = bot.get_me()
                bot_username = me.username
            except:
                bot_username = None

            markup = InlineKeyboardMarkup()
            view_btn = btn("رؤية الهمسه", style="success", callback_data=f"view_whisper_{new_whisper_id}")
            if bot_username:
                reply_btn = btn("رد على الهمسة", style="primary", url=f"https://t.me/{bot_username}?start=replywhisper_{new_whisper_id}")
            else:
                reply_btn = btn("رد على الهمسة", style="primary", callback_data=f"reply_whisper_{new_whisper_id}")
            markup.row(view_btn, reply_btn)

            bot.send_message(chat_id,
                f"• ياحلو ↤ {to_mention}\n\n"
                f"• وصلتك همسة سرية من ↤ {from_mention}\n\n"
                f"• انت وحدك تقدر تشوفها",
                reply_markup=markup
            )

            try:
                bot.send_message(OWNER_ID,
                    f"رد همسة:\nمن: {get_user_name(message.from_user)} ({user_id})\nإلى: {to_user}\n\n{text}"
                )
            except:
                pass

            bot.reply_to(message, "• تم إرسال الرد كهمسة في المجموعة")
            del user_states[user_id]
            return

    if text.strip() in ["اذاعه", "إذاعة", "اذاعة"]:
        if not _is_dev_user(user_id):
            bot.reply_to(message, "• هذا الامر يخص ↤ ｢ Dev🎖 ｣")
            return
        if message.reply_to_message:
            handle_broadcast(message)
        else:
            bot.reply_to(message, "• رد على الرسالة اللي تبي تذيعها واكتب اذاعه")
        return
    if _is_dev_user(user_id):
        bot.reply_to(message, "مرحبا مطور البوت 🎖")
    else:
        bot.reply_to(message, "هذا البوت مخصص للمجموعات.\nإذا جيت من همسة، اكتب الهمسة مباشرة.")

# ====================== كول باك مسح المكتومين ======================

@bot.callback_query_handler(func=lambda call: call.data.startswith("clear_muted_"))
def clear_muted_callback(call):
    chat_id = int(call.data.split("_")[-1])
    user_id = call.from_user.id

    if not check_command_permission(user_id, chat_id, "مسح المكتومين", MUTE_MIN_LEVEL):
        bot.answer_callback_query(call.id, "ما عندك صلاحية", show_alert=True)
        return

    count = clear_muted(chat_id)
    bot.answer_callback_query(call.id)
    bot.edit_message_text(f"• تم مسح ({count}) من المكتومين", call.message.chat.id, call.message.message_id)

# ====================== التنظيف التلقائي (خلفية) ======================

def auto_clean_worker():
    """خيط خلفي: تنظيف تلقائي + فك الكتم المنتهي"""
    while True:
        try:
            try:
                cleanup_expired_mutes()
            except Exception:
                pass

            conn = __import__('sqlite3').connect("bot_data.db")
            conn.row_factory = __import__('sqlite3').Row
            c = conn.cursor()
            c.execute("SELECT chat_id, auto_clean_minutes, hide_clean_msg FROM group_settings WHERE auto_clean=1")
            groups = c.fetchall()
            conn.close()

            for g in groups:
                chat_id = g["chat_id"]
                minutes = g["auto_clean_minutes"] or 5
                hide_msg = 0
                try:
                    hide_msg = g["hide_clean_msg"] or 0
                except Exception:
                    hide_msg = int(get_group_setting(chat_id, "hide_clean_msg", 0) or 0)
                older = minutes * 60
                rows = get_cleanable(chat_id, older_than_seconds=older)
                counts = {
                    "media": 0, "photo": 0, "voice": 0, "edited": 0,
                    "sticker": 0, "link": 0, "mention": 0, "other": 0,
                }
                for row in rows:
                    mid = row["message_id"]
                    mtype = (row["msg_type"] if "msg_type" in row.keys() else "other") or "other"
                    if is_excepted(chat_id, mid):
                        remove_cleanable(chat_id, mid)
                        continue
                    try:
                        bot.delete_message(chat_id, mid)
                        if mtype in counts:
                            counts[mtype] += 1
                        else:
                            counts["other"] += 1
                    except Exception:
                        pass
                    remove_cleanable(chat_id, mid)

                total = sum(counts.values())
                if total > 0 and not hide_msg:
                    from datetime import datetime
                    now = datetime.now()
                    time_str = now.strftime("%H:%M:%S")
                    text = (
                        f"• تم مسح ↤ ({counts['media'] + counts['photo']}) من الوسائط\n"
                        f"• وتم مسح ↤ ({counts['voice']}) من صوتيات البوت\n"
                        f"• وتم مسح ↤ ({counts['edited']}) من الرسائل المعدلة\n"
                        f"• وتم مسح ↤ ({counts['link'] + counts['mention'] + counts['other']}) من الانتهاكات النصية\n"
                        f"• في الساعة ↤ {time_str}\n"
                        f"• تقدر تعطل الميزة عن طريق ↤ تعطيل التنظيف التلقائي\n"
                        f"• تقدر تخفي هالإشعار ↤ اخفاء رساله التنظيف"
                    )
                    try:
                        bot.send_message(chat_id, text)
                    except Exception:
                        pass
        except Exception as e:
            print(f"Auto-clean error: {e}")
        time.sleep(20)

# ====================== دخول أعضاء / بوتات ======================

@bot.message_handler(content_types=['new_chat_members'])
def on_new_members(message):
    chat_id = message.chat.id

    # ترحيب الأعضاء
    if int(get_group_setting(chat_id, "welcome", 1) or 0) == 1:
        from datetime import datetime
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        date_str = now.strftime("%Y/%m/%d")
        # زر المالك
        owner_btn = None
        try:
            for adm in bot.get_chat_administrators(chat_id):
                if adm.status == "creator":
                    owner = adm.user
                    markup = InlineKeyboardMarkup()
                    if owner.username:
                        markup.add(btn("المالك", style="primary",
                                       url=f"https://t.me/{owner.username}"))
                    else:
                        markup.add(btn("المالك", style="primary",
                                       url=f"tg://user?id={owner.id}"))
                    owner_btn = markup
                    break
        except Exception:
            owner_btn = None

        for member in message.new_chat_members:
            if member.is_bot:
                continue
            try:
                upsert_chat_member(
                    chat_id, member.id,
                    username=getattr(member, "username", None),
                    full_name=((member.first_name or "") + (" " + member.last_name if member.last_name else "")).strip() or None,
                )
            except Exception:
                pass
            name = get_user_mention(member)
            user_line = f"@{member.username}" if member.username else "لا يوجد"
            text = (
                "كن كغيمة مرّت، رَوَت، و ذهبت 🫶🏻\n\n"
                f"- Name : {name}\n"
                f"- User : {user_line}\n\n"
                f"{time_str}\n"
                f"{date_str}\n"
                "-"
            )
            try:
                bot.send_message(chat_id, text, reply_markup=owner_btn, disable_web_page_preview=True)
            except Exception:
                try:
                    bot.send_message(chat_id, text, disable_web_page_preview=True)
                except Exception:
                    pass

    if get_group_setting(chat_id, "bots_kick", 0) != 1:
        return
    for member in message.new_chat_members:
        if not member.is_bot:
            continue
        if member.id == bot.get_me().id:
            continue
        kicked = False
        try:
            bot.ban_chat_member(chat_id, member.id)
            bot.unban_chat_member(chat_id, member.id)
            kicked = True
        except Exception:
            kicked = False
        if kicked:
            try:
                bot.reply_to(message, f"• تم طرد البوت {get_user_mention(member)}")
            except Exception:
                pass
        else:
            # منشن Dev و Dev2 و Myth
            mentions = []
            for rank_key in ["dev", "dev2", "myth_g"]:
                for uid in get_users_by_rank(chat_id, rank_key):
                    try:
                        u = bot.get_chat_member(chat_id, uid).user
                        mentions.append(get_user_mention(u))
                    except Exception:
                        mentions.append(str(uid))
            # المطور
            mentions.append(f'<a href="tg://user?id={OWNER_ID}">المطور</a>')
            warn = (
                "⚠️ تحذير: دخل بوت للقروب وما قدرت أطرده\n"
                f"البوت: {get_user_mention(member)}\n\n"
                + " ".join(mentions)
                + "\n\nلازم أحد المشرفين يطرده يدوياً ويعطي البوت صلاحية حظر الأعضاء."
            )
            try:
                bot.send_message(chat_id, warn)
            except Exception:
                pass

# ====================== تشغيل البوت ======================

if __name__ == "__main__":
    print("جاري تهيئة قاعدة البيانات...")
    init_db()
    print("تم تهيئة قاعدة البيانات")

    # تشغيل خيط التنظيف التلقائي
    t = threading.Thread(target=auto_clean_worker, daemon=True)
    t.start()
    print("خيط التنظيف التلقائي شغال")

    # تشغيل عميل الميوزك (كول)
    if music_mod is not None:
        print("جاري تشغيل عميل الميوزك...")
        try:
            mt = threading.Thread(target=music_mod.start_music_background, daemon=True)
            mt.start()
        except Exception as e:
            print(f"Music thread error: {e}")

    print("البوت شغال...")
    bot.infinity_polling(
        timeout=60,
        long_polling_timeout=60,
        allowed_updates=[
            "message", "edited_message", "callback_query",
            "chat_member", "my_chat_member",
        ],
    )
