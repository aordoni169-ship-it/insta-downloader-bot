import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import yt_dlp
import os, json, time, re
from datetime import datetime, date

# ================== تنظیمات ==================
import os
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = 6781919269
CONFIG_FILE = "config.json"
STATS_FILE = "stats.json"
USERS_FILE = "users.json"
# ================================================

bot = telebot.TeleBot(BOT_TOKEN, threaded=True)
user_states = {}

# ---------- بارگذاری/ذخیره ----------
def load_json(path, default):
    if not os.path.exists(path):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(default, f, ensure_ascii=False, indent=2)
        return default
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

config = load_json(CONFIG_FILE, {
    "required_channels": [],
    "vip_users": [],
    "banned_users": [],
    "daily_limit": 5,
    "ad_text": "🎯 تبلیغ شما اینجا!\n@YourAdChannel",
    "ad_enabled": True,
    "download_enabled": True,
    "welcome_text": """سلام رفیق خوش‌انرژی! 👋
به اینستادانلودر خوش اومدی؛ دنیایی برای دانلود بی‌دغدغه! 🚀

🔻 اینجا هرچی از اینستاگرام بخوای در دسترسه:  پست‌ها • استوری‌ها • هایلایت‌ها • پروفایل‌ها

🎶 حتی آهنگ‌ها و موزیک‌ ویدیوها هم برات می فرستیم!

💡 کمکی لازم داشتی؟ کافیه بزنی: /help

حالا وقتشه لینک رو بفرستی و بقیه کارا رو بسپری به من 😎🚀""",
    "help_text": """📖 راهنمای استفاده از ربات:
1️⃣ لینک پست، ریلز، استوری یا آهنگ اینستاگرام رو برام بفرست.
2️⃣ من فایل رو دانلود می‌کنم و به همراه کپشن/توضیحات برات می‌فرستم.
3️⃣ برای استفاده از ربات باید عضو کانال‌ها/گروه‌های ما بشی.
4️⃣ دستور /admin برای ورود به پنل مدیریت (فقط ادمین)."""
})

stats = load_json(STATS_FILE, {
    "total_users": 0,
    "total_downloads": 0,
    "today_users": [],
    "today_downloads": 0,
    "today_date": str(date.today()),
    "bandwidth_mb": 0,
    "user_downloads": {}  # {user_id: {"date": "...", "count": n}}
})

users = load_json(USERS_FILE, {})  # {user_id: {"first_name": ..., "username": ..., "joined": ...}}

# ریست آمار روزانه در صورت تغییر تاریخ
if stats.get("today_date") != str(date.today()):
    stats["today_date"] = str(date.today())
    stats["today_users"] = []
    stats["today_downloads"] = 0
    save_json(STATS_FILE, stats)

def save_all():
    save_json(CONFIG_FILE, config)
    save_json(STATS_FILE, stats)
    save_json(USERS_FILE, users)

# ---------- بررسی وضعیت کاربر ----------
def is_admin(uid): return uid == ADMIN_ID
def is_vip(uid): return str(uid) in [str(x) for x in config.get("vip_users", [])]
def is_banned(uid): return str(uid) in [str(x) for x in config.get("banned_users", [])]

def is_user_joined(uid):
    if is_admin(uid) or is_vip(uid):
        return True
    for ch in config["required_channels"]:
        try:
            member = bot.get_chat_member(f"@{ch}", uid)
            if member.status not in ['member', 'administrator', 'creator']:
                return False
        except Exception as e:
            print(f"Error checking {ch}: {e}")
            return False
    return True

def get_daily_count(uid):
    uid_s = str(uid)
    today = str(date.today())
    ud = stats["user_downloads"].get(uid_s, {"date": today, "count": 0})
    if ud.get("date") != today:
        ud = {"date": today, "count": 0}
    stats["user_downloads"][uid_s] = ud
    return ud["count"]

def inc_daily_count(uid):
    uid_s = str(uid)
    ud = stats["user_downloads"].setdefault(uid_s, {"date": str(date.today()), "count": 0})
    if ud.get("date") != str(date.today()):
        ud["date"] = str(date.today())
        ud["count"] = 0
    ud["count"] += 1
    save_json(STATS_FILE, stats)

def register_user(user):
    uid = str(user.id)
    if uid not in users:
        users[uid] = {
            "first_name": user.first_name,
            "username": user.username or "",
            "joined": str(date.today())
        }
        stats["total_users"] = len(users)
        save_all()
    if user.id not in stats["today_users"]:
        stats["today_users"].append(user.id)

# ---------- کیبوردها ----------
def get_join_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    for ch in config["required_channels"]:
        markup.add(InlineKeyboardButton(f"📢 عضویت در @{ch}", url=f"https://t.me/{ch}"))
    markup.add(InlineKeyboardButton("✅ جوین شدم / بررسی عضویت", callback_data="check_join"))
    return markup

def admin_panel_keyboard():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📊 آمار لحظه‌ای", callback_data="admin_stats"),
        InlineKeyboardButton("👥 کاربران", callback_data="admin_users"),
        InlineKeyboardButton("⭐️ مدیریت VIP", callback_data="admin_vip"),
        InlineKeyboardButton("🚫 مدیریت بن", callback_data="admin_ban"),
        InlineKeyboardButton("📢 پیام همگانی", callback_data="admin_broadcast"),
        InlineKeyboardButton("💬 تنظیم تبلیغ", callback_data="admin_ad"),
        InlineKeyboardButton("⚙️ تنظیمات پویا", callback_data="admin_settings"),
        InlineKeyboardButton("📢 کانال‌های اجباری", callback_data="manage_channels")
    )
    markup.add(InlineKeyboardButton("🔙 بستن پنل", callback_data="close_admin"))
    return markup

def settings_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(InlineKeyboardButton(f"🔢 محدودیت روزانه: {config['daily_limit']}", callback_data="set_limit"))
    markup.add(InlineKeyboardButton(f"📥 دانلود: {'✅ فعال' if config['download_enabled'] else '❌ غیرفعال'}", callback_data="toggle_download"))
    markup.add(InlineKeyboardButton(f"📢 تبلیغ: {'✅ فعال' if config['ad_enabled'] else '❌ غیرفعال'}", callback_data="toggle_ad"))
    markup.add(InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel"))
    return markup

# ---------- دستورات ----------
@bot.message_handler(commands=['start'])
def send_welcome(message):
    user_id = message.from_user.id
    user_states.pop(user_id, None)
    register_user(message.from_user)

    if is_banned(user_id):
        bot.reply_to(message, "⛔️ شما از ربات مسدود شده‌اید.")
        return

    if is_admin(user_id):
        bot.reply_to(message, "👑 خوش آمدی ادمین عزیز!\n\n" + config["welcome_text"] + "\n\n🛠 برای ورود به پنل مدیریت: /admin")
        return

    if not is_user_joined(user_id):
        bot.reply_to(message, "⚠️ برای استفاده از ربات ابتدا باید در کانال/گروه‌های ما عضو شوی!\n\n✨ روی دکمه‌های زیر بزن، عضو شو و سپس تایید کن:", reply_markup=get_join_keyboard())
    else:
        bot.reply_to(message, config["welcome_text"])

@bot.message_handler(commands=['help'])
def send_help(message):
    uid = message.from_user.id
    if is_banned(uid):
        return
    if not is_user_joined(uid):
        bot.reply_to(message, "⚠️ برای استفاده از ربات ابتدا باید عضو کانال‌های ما بشی!", reply_markup=get_join_keyboard())
        return
    bot.reply_to(message, config["help_text"])

@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔️ این بخش فقط برای ادمین است.")
        return
    bot.reply_to(message, "🛠 **پنل مدیریت ربات**\nیکی از گزینه‌ها رو انتخاب کن:", reply_markup=admin_panel_keyboard(), parse_mode="Markdown")

# ---------- Callback ----------
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    uid = call.from_user.id

    # --- کاربر عادی ---
    if call.data == "check_join":
        if is_user_joined(uid):
            bot.answer_callback_query(call.id, "✅ عضویت تایید شد!")
            bot.edit_message_text("✅ عضویت شما تایید شد! می‌توانید از ربات استفاده کنید.\n\n" + config["welcome_text"], call.message.chat.id, call.message.message_id)
        else:
            bot.answer_callback_query(call.id, "❌ هنوز عضو نشدی!", show_alert=True)
        return

    if not is_admin(uid):
        bot.answer_callback_query(call.id, "⛔️ فقط ادمین!", show_alert=True)
        return

    # --- ادمین ---
    if call.data == "close_admin":
        bot.delete_message(call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_panel":
        bot.edit_message_text("🛠 **پنل مدیریت ربات**\nیکی از گزینه‌ها رو انتخاب کن:", call.message.chat.id, call.message.message_id, reply_markup=admin_panel_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_stats":
        ud = stats.get("user_downloads", {})
        text = f"📊 **آمار لحظه‌ای ربات**\n\n👥 کل کاربران: {stats['total_users']}\n👤 کاربران امروز: {len(stats['today_users'])}\n📥 کل دانلودها: {stats['total_downloads']}\n📥 دانلود امروز: {stats['today_downloads']}\n📶 پهنای باند مصرفی: {round(stats['bandwidth_mb'], 2)} MB\n⭐️ کاربران VIP: {len(config['vip_users'])}\n🚫 کاربران بن‌شده: {len(config['banned_users'])}\n🔢 محدودیت روزانه: {config['daily_limit']}\n\n🕒 تاریخ: {stats['today_date']}"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_users":
        text = f"👥 **لیست کاربران ({len(users)})**\n\n"
        for i, (uid_s, info) in enumerate(list(users.items())[-15:], 1):
            name = info.get("first_name", "")
            uname = info.get("username", "")
            vip = "⭐️" if is_vip(uid_s) else ""
            ban = "🚫" if is_banned(uid_s) else ""
            text += f"{i}. {name} | @{uname if uname else 'بدون‌یوزر'} | `{uid_s}` {vip}{ban}\n"
        text += "\n💡 برای VIP/بن کردن، آیدی عددی رو تو بخش مربوطه بفرست."
        bot.edit_message_text(text[:4096], call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_vip":
        text = "⭐️ **مدیریت کاربران VIP**\n\n"
        if config["vip_users"]:
            text += "VIPهای فعلی:\n" + "\n".join([f"• `{x}`" for x in config["vip_users"]])
        else:
            text += "هیچ کاربر VIP ثبت نشده!"
        text += "\n\n➕ برای افزودن VIP، آیدی عددی رو بفرست.\n➖ برای حذف، با کامند `/removevip آیدی` استفاده کن."
        user_states[uid] = "ADD_VIP"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_ban":
        text = "🚫 **مدیریت کاربران بن‌شده**\n\n"
        if config["banned_users"]:
            text += "بن‌شده‌های فعلی:\n" + "\n".join([f"• `{x}`" for x in config["banned_users"]])
        else:
            text += "هیچ کاربری بن نشده!"
        text += "\n\n➕ برای بن کردن، آیدی عددی رو بفرست.\n➖ برای آنبن، با کامند `/unban آیدی` استفاده کن."
        user_states[uid] = "ADD_BAN"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_broadcast":
        user_states[uid] = "BROADCAST"
        bot.edit_message_text("📢 **پیام همگانی**\n\nلطفاً متن پیام خود را بفرست تا برای همه کاربران ارسال شود:", call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_ad":
        text = f"💬 **تنظیم تبلیغ**\n\nمتن فعلی تبلیغ:\n`{config['ad_text']}`\n\nوضعیت: {'✅ فعال' if config['ad_enabled'] else '❌ غیرفعال'}\n\n✏️ برای تغییر متن تبلیغ، متن جدید رو بفرست:"
        user_states[uid] = "EDIT_AD"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")))
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_settings":
        bot.edit_message_text("⚙️ **تنظیمات پویا**\n\n", call.message.chat.id, call.message.message_id, reply_markup=settings_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "set_limit":
        user_states[uid] = "SET_LIMIT"
        bot.edit_message_text("🔢 لطفاً عدد جدید محدودیت روزانه دانلود برای کاربران رایگان رو بفرست (مثلاً 5):", call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)
        return

    if call.data == "toggle_download":
        config["download_enabled"] = not config["download_enabled"]
        save_all()
        bot.edit_message_text("⚙️ **تنظیمات پویا**\n\n", call.message.chat.id, call.message.message_id, reply_markup=settings_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id, f"وضعیت دانلود: {'فعال' if config['download_enabled'] else 'غیرفعال'}")
        return

    if call.data == "toggle_ad":
        config["ad_enabled"] = not config["ad_enabled"]
        save_all()
        bot.edit_message_text("⚙️ **تنظیمات پویا**\n\n", call.message.chat.id, call.message.message_id, reply_markup=settings_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id, f"وضعیت تبلیغ: {'فعال' if config['ad_enabled'] else 'غیرفعال'}")
        return

    if call.data == "manage_channels":
        show_manage_channels(call)
        return

    if call.data == "add_channel":
        bot.answer_callback_query(call.id)
        user_states[uid] = "ADD_CHANNEL"
        bot.send_message(call.message.chat.id, "📢 لطفاً یوزرنیم کانال/گروه رو بدون @ بفرست (مثلاً: mychannel):")
        return

    if call.data.startswith("del_channel_"):
        ch = call.data.replace("del_channel_", "")
        if ch in config["required_channels"]:
            config["required_channels"].remove(ch)
            save_all()
            bot.answer_callback_query(call.id, f"❌ @{ch} حذف شد.")
        show_manage_channels(call)
        return

def show_manage_channels(call):
    markup = InlineKeyboardMarkup(row_width=1)
    for ch in config["required_channels"]:
        markup.add(InlineKeyboardButton(f"❌ حذف @{ch}", callback_data=f"del_channel_{ch}"))
    markup.add(InlineKeyboardButton("➕ افزودن کانال جدید", callback_data="add_channel"))
    markup.add(InlineKeyboardButton("🔙 بازگشت به پنل", callback_data="admin_panel"))
    text = "📢 کانال‌های عضویت اجباری:\n\n"
    text += "هیچ کانالی ثبت نشده!" if not config["required_channels"] else "\n".join([f"• @{ch}" for ch in config["required_channels"]])
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
    bot.answer_callback_query(call.id)

# ---------- استیت‌ها ----------
@bot.message_handler(func=lambda m: m.from_user.id in user_states, content_types=['text'])
def handle_states(message):
    uid = message.from_user.id
    state = user_states.get(uid)
    text = message.text.strip()

    if state == "ADD_CHANNEL":
        ch = text.replace("@", "").replace("https://t.me/", "").split("/")[0]
        if ch and ch not in config["required_channels"]:
            config["required_channels"].append(ch)
            save_all()
            bot.reply_to(message, f"✅ کانال @{ch} اضافه شد.")
        else:
            bot.reply_to(message, "❌ نامعتبر یا تکراری.")
        user_states.pop(uid, None)

    elif state == "ADD_VIP":
        if text.isdigit():
            if text not in [str(x) for x in config["vip_users"]]:
                config["vip_users"].append(text)
                save_all()
                bot.reply_to(message, f"⭐️ کاربر `{text}` به VIP اضافه شد. (بدون محدودیت و تبلیغ)")
            else:
                bot.reply_to(message, "قبلاً VIP بوده.")
        else:
            bot.reply_to(message, "❌ آیدی عددی معتبر بفرست.")
        user_states.pop(uid, None)

    elif state == "ADD_BAN":
        if text.isdigit():
            if text not in [str(x) for x in config["banned_users"]]:
                config["banned_users"].append(text)
                save_all()
                bot.reply_to(message, f"🚫 کاربر `{text}` بن شد.")
            else:
                bot.reply_to(message, "قبلاً بن شده.")
        else:
            bot.reply_to(message, "❌ آیدی عددی معتبر بفرست.")
        user_states.pop(uid, None)

    elif state == "BROADCAST":
        sent = 0
        failed = 0
        for user_id in list(users.keys()):
            try:
                bot.send_message(int(user_id), f"📢 **پیام همگانی:**\n\n{text}", parse_mode="Markdown")
                sent += 1
                time.sleep(0.05)
            except:
                failed += 1
        bot.reply_to(message, f"✅ پیام همگانی ارسال شد!\n📤 موفق: {sent}\n❌ ناموفق: {failed}")
        user_states.pop(uid, None)

    elif state == "EDIT_AD":
        config["ad_text"] = text
        save_all()
        bot.reply_to(message, "✅ متن تبلیغ تغییر کرد.")
        user_states.pop(uid, None)

    elif state == "SET_LIMIT":
        if text.isdigit():
            config["daily_limit"] = int(text)
            save_all()
            bot.reply_to(message, f"✅ محدودیت روزانه روی {text} تنظیم شد.")
        else:
            bot.reply_to(message, "❌ عدد معتبر بفرست.")
        user_states.pop(uid, None)

# ---------- کامندهای VIP/UNBAN ----------
@bot.message_handler(commands=['removevip'])
def remove_vip(message):
    if not is_admin(message.from_user.id): return
    parts = message.text.split()
    if len(parts) > 1 and parts[1].isdigit():
        if parts[1] in [str(x) for x in config["vip_users"]]:
            config["vip_users"] = [x for x in config["vip_users"] if str(x) != parts[1]]
            save_all()
            bot.reply_to(message, f"❌ VIP کاربر `{parts[1]}` حذف شد.")
        else:
            bot.reply_to(message, "این کاربر VIP نبود.")
    else:
        bot.reply_to(message, "استفاده: /removevip آیدی_عددی")

@bot.message_handler(commands=['unban'])
def unban_user(message):
    if not is_admin(message.from_user.id): return
    parts = message.text.split()
    if len(parts) > 1 and parts[1].isdigit():
        if parts[1] in [str(x) for x in config["banned_users"]]:
            config["banned_users"] = [x for x in config["banned_users"] if str(x) != parts[1]]
            save_all()
            bot.reply_to(message, f"✅ کاربر `{parts[1]}` آنبن شد.")
        else:
            bot.reply_to(message, "این کاربر بن نبود.")
    else:
        bot.reply_to(message, "استفاده: /unban آیدی_عددی")

# ---------- دانلود موشکی ----------
def download_media_fast(url):
    ydl_opts = {
        'outtmpl': 'downloads/%(id)s.%(ext)s',
        'quiet': True,
        'no_warnings': True,
        'format': 'worst[ext=mp4]/worst[ext=mp4][height<=360]/best[ext=mp4][height<=480]',
        'socket_timeout': 8,
        'retries': 1,
        'fragment_retries': 1,
        'concurrent_fragment_downloads': 16,
        'noplaylist': True,
        'nocheckcertificate': True,
        'geo_bypass': True,
        'http_headers': {'User-Agent': 'Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'}
    }
    os.makedirs('downloads', exist_ok=True)
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        caption = info.get('description', '') or info.get('title', '')
        filename = ydl.prepare_filename(info)
        if not os.path.exists(filename):
            files = os.listdir('downloads')
            if files:
                filename = os.path.join('downloads', files[-1])
            else:
                return None, caption
        return filename, caption

URL_PATTERN = re.compile(r'(https?://)?(www\.)?(instagram\.com|instagr\.am|tiktok\.com|youtube\.com|youtu\.be|facebook\.com|fb\.watch|snapchat\.com|pinterest\.com|x\.com|twitter\.com|threads\.net)/\S+', re.IGNORECASE)

@bot.message_handler(func=lambda m: m.text and URL_PATTERN.search(m.text))
def handle_link(message):
    uid = message.from_user.id
    if uid in user_states: return

    if is_banned(uid):
        return

    if not is_user_joined(uid):
        bot.reply_to(message, "⚠️ برای دانلود ابتدا باید عضو کانال‌ها بشی!", reply_markup=get_join_keyboard())
        return

    if not config.get("download_enabled", True):
        bot.reply_to(message, "⛔️ قابلیت دانلود موقتاً غیرفعال شده!")
        return

    # محدودیت روزانه برای غیر VIP/ادمین
    if not is_admin(uid) and not is_vip(uid):
        c = get_daily_count(uid)
        if c >= config["daily_limit"]:
            bot.reply_to(message, f"⛔️ محدودیت روزانه شما ({config['daily_limit']}) تموم شده!\n⭐️ برای دانلود نامحدود، از ادمین اشتراک VIP بگیرید.")
            return

    url = URL_PATTERN.search(message.text).group(0)
    msg = bot.reply_to(message, "⏳ در حال پردازش لینک... لطفاً صبر کن.")

    try:
        file_path, caption = download_media_fast(url)
        if not file_path or not os.path.exists(file_path):
            bot.edit_message_text("❌ فایل پیدا نشد یا لینک نامعتبره.", message.chat.id, msg.message_id)
            return

        ext = os.path.splitext(file_path)[1].lower()
        if not caption:
            caption = "📥 دانلود شده توسط ربات"

        size_mb = os.path.getsize(file_path) / (1024 * 1024)
        stats["bandwidth_mb"] = stats.get("bandwidth_mb", 0) + size_mb
        stats["total_downloads"] += 1
        stats["today_downloads"] += 1
        save_json(STATS_FILE, stats)

        # ارسال فایل
        if ext in ['.mp4', '.mov', '.mkv', '.webm']:
            with open(file_path, 'rb') as v:
                bot.send_video(message.chat.id, v, caption=caption, supports_streaming=True, timeout=180)
        elif ext in ['.jpg', '.jpeg', '.png', '.webp']:
            with open(file_path, 'rb') as p:
                bot.send_photo(message.chat.id, p, caption=caption, timeout=180)
        elif ext in ['.mp3', '.m4a', '.wav', '.ogg']:
            with open(file_path, 'rb') as a:
                bot.send_audio(message.chat.id, a, caption=caption, timeout=180)
        else:
            with open(file_path, 'rb') as d:
                bot.send_document(message.chat.id, d, caption=caption, timeout=180)

        # تبلیغ برای غیر VIP
        if config.get("ad_enabled") and not is_vip(uid) and not is_admin(uid):
            try:
                bot.send_message(message.chat.id, "📢 " + config["ad_text"])
            except: pass

        if not is_admin(uid) and not is_vip(uid):
            inc_daily_count(uid)

        bot.delete_message(message.chat.id, msg.message_id)

    except Exception as e:
        print(f"Download error: {e}")
        bot.edit_message_text("❌ خطا در دانلود! لطفاً دوباره تلاش کن.", message.chat.id, msg.message_id)

# ---------- اجرا ----------
if __name__ == "__main__":
    print("🚀 ربات با موفقیت روشن شد...")
    while True:
        try:
            bot.polling(none_stop=True, timeout=60, long_polling_timeout=60)
        except Exception as e:
            print(f"⚠️ قطع شد، در حال راه‌اندازی مجدد... خطا: {e}")
            time.sleep(5)
