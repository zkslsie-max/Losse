import sqlite3
import json
import time
from datetime import datetime
from config import RANKS, OWNER_ID

DB_NAME = "bot_data.db"

def get_conn():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()

    # الرتب
    c.execute("""
        CREATE TABLE IF NOT EXISTS ranks (
            user_id INTEGER,
            chat_id INTEGER,
            rank_key TEXT DEFAULT 'member',
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # أسماء رتب مخصصة
    c.execute("""
        CREATE TABLE IF NOT EXISTS custom_rank_names (
            user_id INTEGER,
            chat_id INTEGER,
            custom_name TEXT,
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # إعدادات المجموعة
    c.execute("""
        CREATE TABLE IF NOT EXISTS group_settings (
            chat_id INTEGER PRIMARY KEY,
            links INTEGER DEFAULT 1,
            voices INTEGER DEFAULT 1,
            stickers INTEGER DEFAULT 1,
            premium_stickers INTEGER DEFAULT 1,
            edit INTEGER DEFAULT 1,
            media INTEGER DEFAULT 1,
            chat_locked INTEGER DEFAULT 0,
            auto_clean INTEGER DEFAULT 0,
            auto_clean_minutes INTEGER DEFAULT 5,
            forwards INTEGER DEFAULT 1,
            documents INTEGER DEFAULT 1,
            english INTEGER DEFAULT 1,
            warnings_enabled INTEGER DEFAULT 1,
            flood_enabled INTEGER DEFAULT 0,
            flood_limit INTEGER DEFAULT 5,
            flood_seconds INTEGER DEFAULT 10,
            max_warnings INTEGER DEFAULT 3
        )
    """)
    # ترقية الأعمدة الجديدة
    for col, default in [
        ("forwards", 1), ("documents", 1), ("english", 1),
        ("warnings_enabled", 1), ("flood_enabled", 0),
        ("flood_limit", 5), ("flood_seconds", 10), ("max_warnings", 3),
        ("repeat_filter", 1), ("channels", 1), ("profanity", 1),
        ("noise", 1), ("bots_kick", 0), ("nsfw", 1), ("drugs", 1), ("numbers", 1),
        ("strict_protection", 0), ("anti_mass_ban", 1), ("lock_all_commands", 0),
        ("bot_replies", 1),
        ("languages", 1),
        ("welcome", 1),
        ("hide_clean_msg", 0),
        ("verified", 0),
    ]:
        try:
            c.execute(f"ALTER TABLE group_settings ADD COLUMN {col} INTEGER DEFAULT {default}")
        except Exception:
            pass

    # رسائل مستثناة من التنظيف
    c.execute("""
        CREATE TABLE IF NOT EXISTS excepted_messages (
            chat_id INTEGER,
            message_id INTEGER,
            PRIMARY KEY (chat_id, message_id)
        )
    """)

    # تتبع رسائل الأعضاء لمسحها لاحقاً
    c.execute("""
        CREATE TABLE IF NOT EXISTS tracked_messages (
            chat_id INTEGER,
            user_id INTEGER,
            message_id INTEGER,
            PRIMARY KEY (chat_id, message_id)
        )
    """)

    # آخر رسالة لكل مستخدم (لمكافحة التكرار)
    c.execute("""
        CREATE TABLE IF NOT EXISTS last_messages (
            user_id INTEGER,
            chat_id INTEGER,
            text TEXT,
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # الألقاب
    c.execute("""
        CREATE TABLE IF NOT EXISTS nicknames (
            user_id INTEGER,
            chat_id INTEGER,
            nickname TEXT,
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # المكتومين
    c.execute("""
        CREATE TABLE IF NOT EXISTS muted (
            user_id INTEGER,
            chat_id INTEGER,
            muted_by INTEGER,
            date TEXT,
            until_ts REAL DEFAULT 0,
            PRIMARY KEY (user_id, chat_id)
        )
    """)
    # ترقية للجداول القديمة
    try:
        c.execute("ALTER TABLE muted ADD COLUMN until_ts REAL DEFAULT 0")
    except Exception:
        pass

    # كتم عام (كل القروبات)
    c.execute("""
        CREATE TABLE IF NOT EXISTS global_muted (
            user_id INTEGER PRIMARY KEY,
            muted_by INTEGER,
            date TEXT
        )
    """)


    c.execute("""
        CREATE TABLE IF NOT EXISTS global_restricted (
            user_id INTEGER PRIMARY KEY,
            restricted_by INTEGER,
            date TEXT
        )
    """)

    # بنك وترفيه
    c.execute("""
        CREATE TABLE IF NOT EXISTS bank (
            user_id INTEGER,
            chat_id INTEGER,
            bank_name TEXT,
            balance INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, chat_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS marriages (
            chat_id INTEGER,
            husband_id INTEGER,
            wife_id INTEGER,
            price INTEGER DEFAULT 0,
            slot INTEGER DEFAULT 1,
            PRIMARY KEY (chat_id, husband_id, slot)
        )
    """)


    # المقيدين
    c.execute("""
        CREATE TABLE IF NOT EXISTS restricted (
            user_id INTEGER,
            chat_id INTEGER,
            restricted_by INTEGER,
            date TEXT,
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # المحظورين (بان محلي)
    c.execute("""
        CREATE TABLE IF NOT EXISTS banned (
            user_id INTEGER,
            chat_id INTEGER,
            banned_by INTEGER,
            reason TEXT,
            date TEXT,
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # التحذيرات
    c.execute("""
        CREATE TABLE IF NOT EXISTS warnings (
            user_id INTEGER,
            chat_id INTEGER,
            count INTEGER DEFAULT 0,
            last_by INTEGER,
            date TEXT,
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # تتبع السبام (حد الرسائل)
    c.execute("""
        CREATE TABLE IF NOT EXISTS flood_track (
            user_id INTEGER,
            chat_id INTEGER,
            timestamps TEXT DEFAULT '[]',
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # الردود التلقائية
    c.execute("""
        CREATE TABLE IF NOT EXISTS banned_words (
            chat_id INTEGER,
            word TEXT,
            PRIMARY KEY (chat_id, word)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS custom_replies (
            chat_id INTEGER,
            trigger TEXT,
            reply TEXT,
            PRIMARY KEY (chat_id, trigger)
        )
    """)

    # أوامر مخصصة (aliases)
    c.execute("""
        CREATE TABLE IF NOT EXISTS command_aliases (
            chat_id INTEGER,
            original TEXT,
            alias TEXT,
            PRIMARY KEY (chat_id, alias)
        )
    """)

    # قفل الأوامر حسب الرتبة
    c.execute("""
        CREATE TABLE IF NOT EXISTS locked_commands (
            chat_id INTEGER,
            command TEXT,
            min_rank_level INTEGER,
            PRIMARY KEY (chat_id, command)
        )
    """)

    # عداد الرسائل (للمتفاعلين)
    c.execute("""
        CREATE TABLE IF NOT EXISTS chat_members (
            chat_id INTEGER,
            user_id INTEGER,
            username TEXT,
            full_name TEXT,
            PRIMARY KEY (chat_id, user_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS message_count (
            user_id INTEGER,
            chat_id INTEGER,
            count INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, chat_id)
        )
    """)

    # الهمسات
    c.execute("""
        CREATE TABLE IF NOT EXISTS whispers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user INTEGER,
            to_user INTEGER,
            chat_id INTEGER,
            message TEXT,
            created_at TEXT
        )
    """)

    # رسائل قابلة للتنظيف
    c.execute("""
        CREATE TABLE IF NOT EXISTS cleanable_messages (
            chat_id INTEGER,
            message_id INTEGER,
            msg_type TEXT,
            created_at REAL,
            PRIMARY KEY (chat_id, message_id)
        )
    """)

    # مستخدمي البوت (للإذاعة)
    c.execute("""
        
        CREATE TABLE IF NOT EXISTS custom_protections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cmd_name TEXT UNIQUE,
            description TEXT,
            media_type TEXT,
            require_rank INTEGER DEFAULT 0,
            min_level INTEGER DEFAULT 1,
            enabled INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS custom_help_pages (
            page_key TEXT PRIMARY KEY,
            content TEXT
        );

        CREATE TABLE IF NOT EXISTS bot_users (
            user_id INTEGER PRIMARY KEY,
            first_seen TEXT
        )
    """)

    conn.commit()
    conn.close()

# ====================== رتب ======================

def get_user_rank(user_id: int, chat_id: int) -> str:
    if user_id == OWNER_ID:
        return "dev"
    conn = get_conn()
    c = conn.cursor()
    # Dev عامة بكل القروبات
    c.execute("SELECT 1 FROM ranks WHERE user_id=? AND rank_key='dev' LIMIT 1", (user_id,))
    if c.fetchone():
        conn.close()
        return "dev"
    c.execute("SELECT rank_key FROM ranks WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return row["rank_key"] if row else "member"

def set_user_rank(user_id: int, chat_id: int, rank_key: str):
    conn = get_conn()
    c = conn.cursor()
    if rank_key == "dev":
        # رفع Dev → يُحفظ هنا ويُعتبر عام في كل القروبات
        c.execute("""
            INSERT INTO ranks (user_id, chat_id, rank_key) VALUES (?, ?, 'dev')
            ON CONFLICT(user_id, chat_id) DO UPDATE SET rank_key='dev'
        """, (user_id, chat_id))
    else:
        # إذا كان Dev عام، نشيل كل سجلات Dev عشان ما تبقى عامة
        c.execute("SELECT 1 FROM ranks WHERE user_id=? AND rank_key='dev' LIMIT 1", (user_id,))
        if c.fetchone():
            c.execute("DELETE FROM ranks WHERE user_id=? AND rank_key='dev'", (user_id,))
        c.execute("""
            INSERT INTO ranks (user_id, chat_id, rank_key) VALUES (?, ?, ?)
            ON CONFLICT(user_id, chat_id) DO UPDATE SET rank_key=excluded.rank_key
        """, (user_id, chat_id, rank_key))
    conn.commit()
    conn.close()

def get_rank_level(rank_key: str) -> int:
    return RANKS.get(rank_key, RANKS["member"])["level"]

def get_rank_name(rank_key: str) -> str:
    return RANKS.get(rank_key, RANKS["member"])["name"]

# ====================== إعدادات المجموعة ======================

def get_group_setting(chat_id: int, key: str, default=1):
    conn = get_conn()
    c = conn.cursor()
    c.execute(f"SELECT {key} FROM group_settings WHERE chat_id=?", (chat_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return row[key]
    return default

def set_group_setting(chat_id: int, key: str, value: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO group_settings (chat_id) VALUES (?)", (chat_id,))
    c.execute(f"UPDATE group_settings SET {key}=? WHERE chat_id=?", (value, chat_id))
    conn.commit()
    conn.close()

# ====================== كتم ======================

def mute_user(user_id: int, chat_id: int, muted_by: int, minutes: int = 0):
    """minutes=0 يعني كتم دائم"""
    until_ts = (time.time() + minutes * 60) if minutes and minutes > 0 else 0
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO muted (user_id, chat_id, muted_by, date, until_ts)
        VALUES (?, ?, ?, ?, ?)
    """, (user_id, chat_id, muted_by, datetime.now().isoformat(), until_ts))
    conn.commit()
    conn.close()

def unmute_user(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM muted WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    conn.commit()
    conn.close()

def is_muted(user_id: int, chat_id: int) -> bool:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT until_ts FROM muted WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    if not row:
        conn.close()
        return False
    until_ts = row["until_ts"] or 0
    # إذا انتهى الوقت → فك الكتم
    if until_ts > 0 and time.time() >= until_ts:
        c.execute("DELETE FROM muted WHERE user_id=? AND chat_id=?", (user_id, chat_id))
        conn.commit()
        conn.close()
        return False
    conn.close()
    return True

def cleanup_expired_mutes():
    """يفك كل المكتومين اللي انتهى وقتهم"""
    conn = get_conn()
    c = conn.cursor()
    now = time.time()
    c.execute("SELECT user_id, chat_id FROM muted WHERE until_ts > 0 AND until_ts <= ?", (now,))
    rows = c.fetchall()
    c.execute("DELETE FROM muted WHERE until_ts > 0 AND until_ts <= ?", (now,))
    conn.commit()
    conn.close()
    return rows

def get_muted_count(chat_id: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM muted WHERE chat_id=?", (chat_id,))
    row = c.fetchone()
    conn.close()
    return row["cnt"] if row else 0

def clear_muted(chat_id: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM muted WHERE chat_id=?", (chat_id,))
    count = c.fetchone()["cnt"]
    c.execute("DELETE FROM muted WHERE chat_id=?", (chat_id,))
    conn.commit()
    conn.close()
    return count

# ====================== تقييد ======================

def restrict_user(user_id: int, chat_id: int, restricted_by: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO restricted (user_id, chat_id, restricted_by, date)
        VALUES (?, ?, ?, ?)
    """, (user_id, chat_id, restricted_by, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def unrestrict_user(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM restricted WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    conn.commit()
    conn.close()

def is_restricted(user_id: int, chat_id: int) -> bool:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT 1 FROM restricted WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return bool(row)

def clear_restricted(chat_id: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM restricted WHERE chat_id=?", (chat_id,))
    count = c.fetchone()["cnt"]
    c.execute("DELETE FROM restricted WHERE chat_id=?", (chat_id,))
    conn.commit()
    conn.close()
    return count

# ====================== ردود مخصصة ======================

def add_custom_reply(chat_id: int, trigger: str, reply: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO custom_replies (chat_id, trigger, reply)
        VALUES (?, ?, ?)
    """, (chat_id, trigger.lower(), reply))
    conn.commit()
    conn.close()

def get_custom_reply(chat_id: int, text: str):
    """Local then global custom reply."""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT reply FROM custom_replies WHERE chat_id=? AND trigger=?", (chat_id, text.lower()))
    row = c.fetchone()
    if not row:
        c.execute("SELECT reply FROM custom_replies WHERE chat_id=0 AND trigger=?", (text.lower(),))
        row = c.fetchone()
    conn.close()
    return row["reply"] if row else None

# ====================== أوامر مخصصة ======================

def add_command_alias(chat_id: int, original: str, alias: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO command_aliases (chat_id, original, alias)
        VALUES (?, ?, ?)
    """, (chat_id, original, alias.lower()))
    conn.commit()
    conn.close()

def get_original_command(chat_id: int, alias: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT original FROM command_aliases WHERE chat_id=? AND alias=?", (chat_id, alias.lower()))
    row = c.fetchone()
    conn.close()
    return row["original"] if row else None

# ====================== قفل الأوامر ======================

def lock_command(chat_id: int, command: str, min_level: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO locked_commands (chat_id, command, min_rank_level)
        VALUES (?, ?, ?)
    """, (chat_id, command.lower(), min_level))
    conn.commit()
    conn.close()

def unlock_command(chat_id: int, command: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM locked_commands WHERE chat_id=? AND command=?", (chat_id, command.lower()))
    conn.commit()
    conn.close()

def get_command_min_level(chat_id: int, command: str) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT min_rank_level FROM locked_commands WHERE chat_id=? AND command=?", (chat_id, command.lower()))
    row = c.fetchone()
    conn.close()
    return row["min_rank_level"] if row else 0

# ====================== عداد الرسائل ======================

def increment_message_count(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO message_count (user_id, chat_id, count) VALUES (?, ?, 1)
        ON CONFLICT(user_id, chat_id) DO UPDATE SET count = count + 1
    """, (user_id, chat_id))
    conn.commit()
    conn.close()

def get_top_interactors(chat_id: int, limit: int = 20):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT user_id, count FROM message_count
        WHERE chat_id=?
        ORDER BY count DESC
        LIMIT ?
    """, (chat_id, limit))
    rows = c.fetchall()
    conn.close()
    return rows

def get_user_message_count(user_id: int, chat_id: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT count FROM message_count WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return row["count"] if row else 0

def clear_chat_interactions(chat_id: int) -> int:
    """تصفير عداد رسايل المتفاعلين بالقروب"""
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM message_count WHERE chat_id=?", (chat_id,))
    n = c.fetchone()["cnt"]
    c.execute("DELETE FROM message_count WHERE chat_id=?", (chat_id,))
    conn.commit()
    conn.close()
    return n

# ====================== همسات ======================

def save_whisper(from_user: int, to_user: int, chat_id: int, message: str) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO whispers (from_user, to_user, chat_id, message, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (from_user, to_user, chat_id, message, datetime.now().isoformat()))
    whisper_id = c.lastrowid
    conn.commit()
    conn.close()
    return whisper_id

def get_whisper(whisper_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM whispers WHERE id=?", (whisper_id,))
    row = c.fetchone()
    conn.close()
    return row

# ====================== رسائل قابلة للتنظيف ======================

def add_cleanable(chat_id: int, message_id: int, msg_type: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO cleanable_messages (chat_id, message_id, msg_type, created_at)
        VALUES (?, ?, ?, ?)
    """, (chat_id, message_id, msg_type, time.time()))
    conn.commit()
    conn.close()

def get_cleanable(chat_id: int, older_than_seconds: int = 0):
    conn = get_conn()
    c = conn.cursor()
    if older_than_seconds > 0:
        cutoff = time.time() - older_than_seconds
        c.execute("""
            SELECT message_id, msg_type FROM cleanable_messages
            WHERE chat_id=? AND created_at < ?
        """, (chat_id, cutoff))
    else:
        c.execute("""
            SELECT message_id, msg_type FROM cleanable_messages
            WHERE chat_id=?
        """, (chat_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def remove_cleanable(chat_id: int, message_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM cleanable_messages WHERE chat_id=? AND message_id=?", (chat_id, message_id))
    conn.commit()
    conn.close()

def clear_cleanable(chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM cleanable_messages WHERE chat_id=?", (chat_id,))
    conn.commit()
    conn.close()

# ====================== مستخدمي البوت ======================

def add_bot_user(user_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO bot_users (user_id, first_seen) VALUES (?, ?)",
              (user_id, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_all_bot_users():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id FROM bot_users")
    rows = c.fetchall()
    conn.close()
    return [r["user_id"] for r in rows]

# ====================== قوائم الرتب ======================

def get_users_by_rank(chat_id: int, rank_key: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id FROM ranks WHERE chat_id=? AND rank_key=?", (chat_id, rank_key))
    rows = c.fetchall()
    conn.close()
    return [r["user_id"] for r in rows]

def demote_all_by_rank(chat_id: int, rank_key: str) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM ranks WHERE chat_id=? AND rank_key=?", (chat_id, rank_key))
    count = c.fetchone()["cnt"]
    c.execute("UPDATE ranks SET rank_key='member' WHERE chat_id=? AND rank_key=?", (chat_id, rank_key))
    conn.commit()
    conn.close()
    return count

def get_restricted_users(chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id FROM restricted WHERE chat_id=?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    return [r["user_id"] for r in rows]

# ====================== الحظر ======================

def ban_user(user_id: int, chat_id: int, banned_by: int, reason: str = ""):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO banned (user_id, chat_id, banned_by, reason, date)
        VALUES (?, ?, ?, ?, ?)
    """, (user_id, chat_id, banned_by, reason, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def unban_user(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM banned WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    conn.commit()
    conn.close()

def is_banned(user_id: int, chat_id: int) -> bool:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT 1 FROM banned WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return bool(row)

def get_banned_users(chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id FROM banned WHERE chat_id=?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    return [r["user_id"] for r in rows]

def clear_banned(chat_id: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM banned WHERE chat_id=?", (chat_id,))
    count = c.fetchone()["cnt"]
    c.execute("DELETE FROM banned WHERE chat_id=?", (chat_id,))
    conn.commit()
    conn.close()
    return count

# ====================== التحذيرات ======================

def add_warning(user_id: int, chat_id: int, by_user: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT count FROM warnings WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    if row:
        new_count = row["count"] + 1
        c.execute("""
            UPDATE warnings SET count=?, last_by=?, date=? WHERE user_id=? AND chat_id=?
        """, (new_count, by_user, datetime.now().isoformat(), user_id, chat_id))
    else:
        new_count = 1
        c.execute("""
            INSERT INTO warnings (user_id, chat_id, count, last_by, date)
            VALUES (?, ?, 1, ?, ?)
        """, (user_id, chat_id, by_user, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    return new_count

def get_warnings(user_id: int, chat_id: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT count FROM warnings WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return row["count"] if row else 0

def clear_warnings(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM warnings WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    conn.commit()
    conn.close()

# ====================== حد الرسائل (سبام) ======================

def check_flood(user_id: int, chat_id: int, limit: int, seconds: int) -> bool:
    """يرجع True إذا تجاوز الحد (سبام)"""
    import json
    now = time.time()
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT timestamps FROM flood_track WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    stamps = []
    if row and row["timestamps"]:
        try:
            stamps = json.loads(row["timestamps"])
        except Exception:
            stamps = []
    # نحتفظ فقط بالرسائل خلال النافذة الزمنية
    stamps = [t for t in stamps if now - t <= seconds]
    stamps.append(now)
    c.execute("""
        INSERT OR REPLACE INTO flood_track (user_id, chat_id, timestamps)
        VALUES (?, ?, ?)
    """, (user_id, chat_id, json.dumps(stamps)))
    conn.commit()
    conn.close()
    return len(stamps) > limit

# ====================== استثناء من التنظيف ======================

def add_excepted(chat_id: int, message_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO excepted_messages (chat_id, message_id) VALUES (?, ?)", (chat_id, message_id))
    conn.commit()
    conn.close()

def is_excepted(chat_id: int, message_id: int) -> bool:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT 1 FROM excepted_messages WHERE chat_id=? AND message_id=?", (chat_id, message_id))
    row = c.fetchone()
    conn.close()
    return bool(row)

# ====================== تكرار الرسائل ======================

def is_repeat_message(user_id: int, chat_id: int, text: str) -> bool:
    """True إذا نفس النص اتكرر من نفس الشخص في نفس القروب"""
    if not text:
        return False
    norm = " ".join(text.strip().split())
    if len(norm) < 1:
        return False
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT text FROM last_messages WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    same = bool(row and row["text"] == norm)
    c.execute("""
        INSERT OR REPLACE INTO last_messages (user_id, chat_id, text) VALUES (?, ?, ?)
    """, (user_id, chat_id, norm))
    conn.commit()
    conn.close()
    return same

# ====================== الألقاب ======================

def set_nickname(user_id: int, chat_id: int, nickname: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO nicknames (user_id, chat_id, nickname)
        VALUES (?, ?, ?)
    """, (user_id, chat_id, nickname.strip()))
    conn.commit()
    conn.close()

def get_nickname(user_id: int, chat_id: int) -> str:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT nickname FROM nicknames WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return row["nickname"] if row and row["nickname"] else ""

def clear_nickname(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM nicknames WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    conn.commit()
    conn.close()

# ====================== كتم عام ======================

def global_mute_user(user_id: int, muted_by: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO global_muted (user_id, muted_by, date)
        VALUES (?, ?, ?)
    """, (user_id, muted_by, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def global_unmute_user(user_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM global_muted WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()

def is_global_muted(user_id: int) -> bool:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT 1 FROM global_muted WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return bool(row)

def clear_global_muted() -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM global_muted")
    count = c.fetchone()["cnt"]
    c.execute("DELETE FROM global_muted")
    conn.commit()
    conn.close()
    return count

def get_global_muted_users():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id FROM global_muted")
    rows = c.fetchall()
    conn.close()
    return [r["user_id"] for r in rows]


# ====================== بنك ======================

def get_bank(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM bank WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return row

def ensure_bank(user_id: int, chat_id: int, bank_name: str = ""):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT 1 FROM bank WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    if not c.fetchone():
        c.execute("INSERT INTO bank (user_id, chat_id, bank_name, balance) VALUES (?, ?, ?, 0)",
                  (user_id, chat_id, bank_name or "بنك"))
    elif bank_name:
        c.execute("UPDATE bank SET bank_name=? WHERE user_id=? AND chat_id=?",
                  (bank_name, user_id, chat_id))
    conn.commit()
    conn.close()

def add_balance(user_id: int, chat_id: int, amount: int) -> int:
    ensure_bank(user_id, chat_id)
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE bank SET balance = balance + ? WHERE user_id=? AND chat_id=?",
              (amount, user_id, chat_id))
    c.execute("SELECT balance FROM bank WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    bal = c.fetchone()["balance"]
    conn.commit()
    conn.close()
    return bal

def set_balance(user_id: int, chat_id: int, amount: int):
    ensure_bank(user_id, chat_id)
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE bank SET balance=? WHERE user_id=? AND chat_id=?",
              (max(0, amount), user_id, chat_id))
    conn.commit()
    conn.close()

def get_balance(user_id: int, chat_id: int) -> int:
    row = get_bank(user_id, chat_id)
    return int(row["balance"]) if row else 0

def get_marriages(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM marriages WHERE chat_id=? AND husband_id=? ORDER BY slot", (chat_id, user_id))
    rows = c.fetchall()
    conn.close()
    return rows

def add_marriage(chat_id: int, husband_id: int, wife_id: int, price: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT slot FROM marriages WHERE chat_id=? AND husband_id=? ORDER BY slot", (chat_id, husband_id))
    used = {r["slot"] for r in c.fetchall()}
    slot = 1
    while slot in used and slot <= 4:
        slot += 1
    if slot > 4:
        conn.close()
        return 0
    c.execute("""
        INSERT INTO marriages (chat_id, husband_id, wife_id, price, slot)
        VALUES (?, ?, ?, ?, ?)
    """, (chat_id, husband_id, wife_id, price, slot))
    conn.commit()
    conn.close()
    return slot

def remove_marriage_slot(chat_id: int, husband_id: int, slot: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM marriages WHERE chat_id=? AND husband_id=? AND slot=?",
              (chat_id, husband_id, slot))
    conn.commit()
    conn.close()

def remove_marriage_partner(chat_id: int, husband_id: int, wife_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM marriages WHERE chat_id=? AND husband_id=? AND wife_id=?",
              (chat_id, husband_id, wife_id))
    conn.commit()
    conn.close()


# ====================== تتبع رسائل الأعضاء ======================

def track_message(chat_id: int, user_id: int, message_id: int):
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute(
            "INSERT OR IGNORE INTO tracked_messages (chat_id, user_id, message_id) VALUES (?, ?, ?)",
            (chat_id, user_id, message_id),
        )
        conn.commit()
    except Exception:
        pass
    conn.close()

def get_tracked_messages(chat_id: int, user_id: int, limit: int = 200):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT message_id FROM tracked_messages WHERE chat_id=? AND user_id=? ORDER BY message_id DESC LIMIT ?",
        (chat_id, user_id, limit),
    )
    rows = [r["message_id"] for r in c.fetchall()]
    conn.close()
    return rows

def clear_tracked_messages(chat_id: int, user_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM tracked_messages WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    conn.commit()
    conn.close()

def count_groups() -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM group_settings")
    n = c.fetchone()["cnt"]
    conn.close()
    return n

def count_ranked_users() -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM ranks WHERE rank_key != 'member'")
    n = c.fetchone()["cnt"]
    conn.close()
    return n


# ====================== اسم رتبة مخصص ======================

def set_custom_rank_name(user_id: int, chat_id: int, name: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO custom_rank_names (user_id, chat_id, custom_name)
        VALUES (?, ?, ?)
    """, (user_id, chat_id, name.strip()))
    conn.commit()
    conn.close()

def get_custom_rank_name(user_id: int, chat_id: int) -> str:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT custom_name FROM custom_rank_names WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    row = c.fetchone()
    conn.close()
    return row["custom_name"] if row and row["custom_name"] else ""

def clear_custom_rank_name(user_id: int, chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM custom_rank_names WHERE user_id=? AND chat_id=?", (user_id, chat_id))
    conn.commit()
    conn.close()


# ====================== أعضاء القروب (للمنشن) ======================

def upsert_chat_member(chat_id: int, user_id: int, username: str = None, full_name: str = None):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO chat_members (chat_id, user_id, username, full_name)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(chat_id, user_id) DO UPDATE SET
            username=COALESCE(excluded.username, chat_members.username),
            full_name=COALESCE(excluded.full_name, chat_members.full_name)
    """, (chat_id, user_id, username, full_name))
    conn.commit()
    conn.close()

def get_chat_members_list(chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id, username, full_name FROM chat_members WHERE chat_id=?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def count_chat_members(chat_id: int) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM chat_members WHERE chat_id=?", (chat_id,))
    n = c.fetchone()["cnt"]
    conn.close()
    return n


# ====================== كلمات ممنوعة ======================

def add_banned_word(chat_id: int, word: str):
    word = (word or "").strip().lower()
    if not word:
        return
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO banned_words (chat_id, word) VALUES (?, ?)", (chat_id, word))
    conn.commit()
    conn.close()

def remove_banned_word(chat_id: int, word: str):
    word = (word or "").strip().lower()
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM banned_words WHERE chat_id=? AND word=?", (chat_id, word))
    n = c.rowcount
    conn.commit()
    conn.close()
    return n

def get_banned_words(chat_id: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT word FROM banned_words WHERE chat_id=?", (chat_id,))
    rows = [r["word"] for r in c.fetchall()]
    conn.close()
    return rows

def is_text_banned(chat_id: int, text: str) -> str:
    """يرجع الكلمة الممنوعة إن وُجدت وإلا فارغ"""
    if not text:
        return ""
    tlow = text.lower()
    for w in get_banned_words(chat_id):
        if w and w in tlow:
            return w
    return ""


# ====================== تقييد عام ======================

def global_restrict_user(user_id: int, restricted_by: int):
    conn = get_conn(); c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO global_restricted (user_id, restricted_by, date) VALUES (?,?,datetime('now'))",
        (user_id, restricted_by),
    )
    conn.commit(); conn.close()

def global_unrestrict_user(user_id: int):
    conn = get_conn(); c = conn.cursor()
    c.execute("DELETE FROM global_restricted WHERE user_id=?", (user_id,))
    conn.commit(); conn.close()

def is_global_restricted(user_id: int) -> bool:
    conn = get_conn(); c = conn.cursor()
    c.execute("SELECT 1 FROM global_restricted WHERE user_id=?", (user_id,))
    r = c.fetchone(); conn.close()
    return r is not None

def clear_global_restricted() -> int:
    conn = get_conn(); c = conn.cursor()
    c.execute("SELECT COUNT(*) as cnt FROM global_restricted")
    try:
        n = c.fetchone()["cnt"]
    except Exception:
        n = c.fetchone()[0]
    c.execute("DELETE FROM global_restricted")
    conn.commit(); conn.close()
    return int(n or 0)

def get_global_restricted_users():
    conn = get_conn(); c = conn.cursor()
    c.execute("SELECT user_id FROM global_restricted")
    rows = c.fetchall(); conn.close()
    out = []
    for r in rows:
        try: out.append(r["user_id"])
        except Exception: out.append(r[0])
    return out


def add_custom_protection(cmd_name, description, media_type, require_rank=0, min_level=1):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """INSERT OR REPLACE INTO custom_protections
           (cmd_name, description, media_type, require_rank, min_level, enabled)
           VALUES (?, ?, ?, ?, ?, 1)""",
        (cmd_name.strip().lower(), description, media_type, int(require_rank), int(min_level)),
    )
    conn.commit()
    conn.close()

def list_custom_protections():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM custom_protections ORDER BY id")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

def get_custom_protection(cmd_name):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM custom_protections WHERE cmd_name=?", (cmd_name.strip().lower(),))
    r = c.fetchone()
    conn.close()
    return dict(r) if r else None

def set_custom_protection_enabled(cmd_name, enabled: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE custom_protections SET enabled=? WHERE cmd_name=?",
              (1 if enabled else 0, cmd_name.strip().lower()))
    conn.commit()
    conn.close()

def delete_custom_protection(cmd_name):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM custom_protections WHERE cmd_name=?", (cmd_name.strip().lower(),))
    conn.commit()
    conn.close()

def get_enabled_custom_protections():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM custom_protections WHERE enabled=1")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

def set_help_page(page_key, content):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO custom_help_pages (page_key, content) VALUES (?, ?)",
              (page_key, content))
    conn.commit()
    conn.close()

def get_help_page(page_key):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT content FROM custom_help_pages WHERE page_key=?", (page_key,))
    r = c.fetchone()
    conn.close()
    return r["content"] if r else None


def save_custom_protection(cmd_name: str, description: str, media_type: str, require_rank: int = 0, min_level: int = 1):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS custom_protections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cmd_name TEXT UNIQUE,
            description TEXT,
            media_type TEXT,
            require_rank INTEGER DEFAULT 0,
            min_level INTEGER DEFAULT 1,
            enabled INTEGER DEFAULT 1
        )
    """)
    c.execute("""
        INSERT OR REPLACE INTO custom_protections (cmd_name, description, media_type, require_rank, min_level, enabled)
        VALUES (?, ?, ?, ?, ?, 1)
    """, (cmd_name.strip().lower(), description, media_type, require_rank, min_level))
    conn.commit()
    conn.close()

def list_custom_protections():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS custom_protections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cmd_name TEXT UNIQUE,
            description TEXT,
            media_type TEXT,
            require_rank INTEGER DEFAULT 0,
            min_level INTEGER DEFAULT 1,
            enabled INTEGER DEFAULT 1
        )
    """)
    c.execute("SELECT cmd_name, description, media_type, require_rank, min_level, enabled FROM custom_protections ORDER BY id")
    rows = c.fetchall()
    conn.close()
    return rows

def get_enabled_custom_protections():
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("SELECT cmd_name, description, media_type, require_rank, min_level FROM custom_protections WHERE enabled=1")
        rows = c.fetchall()
    except Exception:
        rows = []
    conn.close()
    return rows

def delete_custom_protection(cmd_name: str) -> bool:
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM custom_protections WHERE cmd_name=?", (cmd_name.strip().lower(),))
    n = c.rowcount
    conn.commit()
    conn.close()
    return n > 0

def save_help_extra(page_key: str, content: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS custom_help_pages (
            page_key TEXT PRIMARY KEY,
            content TEXT
        )
    """)
    c.execute("INSERT OR REPLACE INTO custom_help_pages (page_key, content) VALUES (?, ?)", (page_key, content))
    conn.commit()
    conn.close()

def get_help_extra(page_key: str = "main"):
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("SELECT content FROM custom_help_pages WHERE page_key=?", (page_key,))
        row = c.fetchone()
    except Exception:
        row = None
    conn.close()
    return row["content"] if row else None


def list_help_lines(page=None):
    return []

def add_help_line(line_text, page=1):
    pass

def clear_help_lines():
    pass
