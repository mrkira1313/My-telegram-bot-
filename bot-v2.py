import os
import sqlite3
import telebot
from telebot import types

# ==================== SOZLAMALAR ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "8318167396:AAFWwj6MyQW-_sBSRtC3czw2D5w2lcbp3Mk")
ADMIN_ID = int(os.getenv("ADMIN_ID", "6505655178"))

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
DB_NAME = "kino_bot.db"


# ==================== BAZA ====================
def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS movies (
                code TEXT PRIMARY KEY,
                file_id TEXT NOT NULL,
                title TEXT,
                caption TEXT,
                views INTEGER DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS channels (
                channel_id TEXT PRIMARY KEY,
                invite_link TEXT NOT NULL,
                name TEXT
            )
        """)
        conn.commit()


def add_user(user_id: int):
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        conn.commit()


def get_channels():
    with sqlite3.connect(DB_NAME) as conn:
        return conn.execute("SELECT channel_id, invite_link, name FROM channels").fetchall()


def check_subscription(user_id: int):
    if user_id == ADMIN_ID:
        return True, []
    not_joined = []
    for ch_id, link, name in get_channels():
        try:
            member = bot.get_chat_member(ch_id, user_id)
            if member.status in ("left", "kicked"):
                not_joined.append((link, name or "Kanal"))
        except Exception:
            continue
    return len(not_joined) == 0, not_joined


def sub_markup(not_joined):
    markup = types.InlineKeyboardMarkup(row_width=1)
    for link, name in not_joined:
        markup.add(types.InlineKeyboardButton(f"📢 {name}", url=link))
    markup.add(types.InlineKeyboardButton("✅ Obunani tekshirish", callback_data="check_sub"))
    return markup


def admin_markup():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🎬 Kino qo'shish"),
        types.KeyboardButton("🗑 Kino o'chirish"),
        types.KeyboardButton("📢 Kanal qo'shish"),
        types.KeyboardButton("❌ Kanal o'chirish"),
        types.KeyboardButton("📊 Statistika"),
        types.KeyboardButton("✉️ Xabar tarqatish"),
        types.KeyboardButton("🔙 Chiqish"),
    )
    return markup


# ==================== START & OBUNA ====================
@bot.message_handler(commands=["start"])
def start_cmd(message):
    user_id = message.from_user.id
    add_user(user_id)
    ok, not_joined = check_subscription(user_id)
    if not ok:
        bot.send_message(
            message.chat.id,
            "❗️ Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:",
            reply_markup=sub_markup(not_joined),
        )
        return
    bot.send_message(
        message.chat.id,
        f"👋 Assalomu alaykum, <b>{message.from_user.first_name}</b>!

"
        "🎬 Kino kodini yuboring — men sizga kinoni topib beraman.",
    )


@bot.callback_query_handler(func=lambda call: call.data == "check_sub")
def check_sub_cb(call):
    ok, not_joined = check_subscription(call.from_user.id)
    if ok:
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        bot.send_message(
            call.message.chat.id,
            "✅ Obuna tasdiqlandi! Endi kino kodini yuborishingiz mumkin.",
        )
    else:
        bot.answer_callback_query(call.id, "❗️ Hali barcha kanallarga obuna bo'lmadingiz!", show_alert=True)


# ==================== ADMIN PANEL ====================
@bot.message_handler(commands=["admin"])
def admin_cmd(message):
    if message.from_user.id != ADMIN_ID:
        return
    bot.send_message(message.chat.id, "🛠 <b>Admin panel</b>:", reply_markup=admin_markup())


@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text == "🔙 Chiqish")
def exit_admin(message):
    bot.send_message(message.chat.id, "Admin paneldan chiqdingiz.", reply_markup=types.ReplyKeyboardRemove())


@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text == "📊 Statistika")
def stats_cmd(message):
    with sqlite3.connect(DB_NAME) as conn:
        users_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        movies_count = conn.execute("SELECT COUNT(*) FROM movies").fetchone()[0]
        top = conn.execute(
            "SELECT code, title, views FROM movies ORDER BY views DESC LIMIT 5"
        ).fetchall()

    text = (
        "📊 <b>Statistika</b>

"
        f"👥 Foydalanuvchilar: <b>{users_count}</b>
"
        f"🎬 Kinolar: <b>{movies_count}</b>
"
    )
    if top:
        text += "
🔥 <b>Top 5 kinolar:</b>
"
        for code, title, views in top:
            text += f"• <code>{code}</code> — {title or 'Nomsiz'} ({views} ta)
"
    bot.send_message(message.chat.id, text)


# --- Kino qo'shish ---
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text == "🎬 Kino qo'shish")
def add_movie_1(message):
    msg = bot.send_message(message.chat.id, "📹 Kino videosini yuboring:")
    bot.register_next_step_handler(msg, add_movie_2)


def add_movie_2(message):
    if not message.video:
        bot.send_message(message.chat.id, "❌ Video yuboring. Qaytadan urinib ko'ring.")
        return
    file_id = message.video.file_id
    msg = bot.send_message(message.chat.id, "🔢 Kino kodini kiriting (masalan: <code>101</code>):")
    bot.register_next_step_handler(msg, add_movie_3, file_id)


def add_movie_3(message, file_id):
    code = (message.text or "").strip()
    if not code:
        bot.send_message(message.chat.id, "❌ Kod bo'sh bo'lmasin.")
        return
    msg = bot.send_message(message.chat.id, "📝 Kino nomi va tavsifini yuboring:")
    bot.register_next_step_handler(msg, add_movie_4, file_id, code)


def add_movie_4(message, file_id, code):
    caption = (message.text or "").strip()
    title = caption.splitlines()[0][:60] if caption else "Kino"
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO movies (code, file_id, title, caption, views) VALUES (?, ?, ?, ?, 0)",
            (code, file_id, title, caption),
        )
        conn.commit()
    bot.send_message(message.chat.id, f"✅ Kino saqlandi! Kod: <code>{code}</code>")


# --- Kino o'chirish ---
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text == "🗑 Kino o'chirish")
def del_movie_1(message):
    msg = bot.send_message(message.chat.id, "🗑 O'chirish uchun kino kodini yuboring:")
    bot.register_next_step_handler(msg, del_movie_2)


def del_movie_2(message):
    code = (message.text or "").strip()
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.execute("DELETE FROM movies WHERE code = ?", (code,))
        conn.commit()
    if cur.rowcount:
        bot.send_message(message.chat.id, f"✅ <code>{code}</code> kodi o'chirildi.")
    else:
        bot.send_message(message.chat.id, "❌ Bunday kod topilmadi.")


# --- Kanal qo'shish ---
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text == "📢 Kanal qo'shish")
def add_channel_1(message):
    msg = bot.send_message(
        message.chat.id,
        "Format:
<code>@username | https://t.me/username | Kanal nomi</code>

"
        "<i>Bot kanalda ADMIN bo'lishi shart.</i>",
    )
    bot.register_next_step_handler(msg, add_channel_2)


def add_channel_2(message):
    try:
        ch_id, link, name = [p.strip() for p in (message.text or "").split("|")]
        with sqlite3.connect(DB_NAME) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO channels (channel_id, invite_link, name) VALUES (?, ?, ?)",
                (ch_id, link, name),
            )
            conn.commit()
        bot.send_message(message.chat.id, f"✅ Kanal qo'shildi: <b>{name}</b>")
    except Exception:
        bot.send_message(message.chat.id, "❌ Format xato! <code>|</code> bilan ajrating.")


# --- Kanal o'chirish ---
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text == "❌ Kanal o'chirish")
def del_channel_1(message):
    channels = get_channels()
    if not channels:
        bot.send_message(message.chat.id, "Kanallar ro'yxati bo'sh.")
        return
    text = "O'chirish uchun kanal ID/username yuboring:

" + "
".join(
        f"• <code>{ch_id}</code> — {name}" for ch_id, _, name in channels
    )
    msg = bot.send_message(message.chat.id, text)
    bot.register_next_step_handler(msg, del_channel_2)


def del_channel_2(message):
    ch_id = (message.text or "").strip()
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("DELETE FROM channels WHERE channel_id = ?", (ch_id,))
        conn.commit()
    bot.send_message(message.chat.id, f"✅ <code>{ch_id}</code> o'chirildi.")


# --- Xabar tarqatish ---
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text == "✉️ Xabar tarqatish")
def broadcast_1(message):
    msg = bot.send_message(message.chat.id, "✉️ Barcha foydalanuvchilarga yuboriladigan xabarni yuboring:")
    bot.register_next_step_handler(msg, broadcast_2)


def broadcast_2(message):
    with sqlite3.connect(DB_NAME) as conn:
        users = [row[0] for row in conn.execute("SELECT user_id FROM users").fetchall()]

    sent = 0
    for uid in users:
        try:
            bot.copy_message(uid, message.chat.id, message.message_id)
            sent += 1
        except Exception:
            continue
    bot.send_message(message.chat.id, f"✅ Xabar <b>{sent}</b> ta foydalanuvchiga yuborildi.")


# ==================== KINO QIDIRISH ====================
@bot.message_handler(content_types=["text"])
def search_movie(message):
    user_id = message.from_user.id
    add_user(user_id)
    ok, not_joined = check_subscription(user_id)
    if not ok:
        bot.send_message(
            message.chat.id,
            "❗️ Kinoni ko'rish uchun kanallarga obuna bo'ling:",
            reply_markup=sub_markup(not_joined),
        )
        return

    code = (message.text or "").strip()
    with sqlite3.connect(DB_NAME) as conn:
        row = conn.execute(
            "SELECT file_id, caption, views FROM movies WHERE code = ?", (code,)
        ).fetchone()
        if not row:
            bot.send_message(message.chat.id, "❌ Bunday kodli kino topilmadi.")
            return
        file_id, caption, views = row
        new_views = views + 1
        conn.execute("UPDATE movies SET views = ? WHERE code = ?", (new_views, code))
        conn.commit()

    full_caption = f"{caption}

🔢 Kod: <code>{code}</code>
👁 Ko'rildi: {new_views}"
    bot.send_video(message.chat.id, file_id, caption=full_caption)


if __name__ == "__main__":
    init_db()
    print("Kino bot ishga tushdi...")
    bot.infinity_polling(skip_pending=True)
