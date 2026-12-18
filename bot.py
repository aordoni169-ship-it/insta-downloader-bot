import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import yt_dlp
import instaloader
import os, json, time, re, uuid, shutil
from datetime import datetime, date
from concurrent.futures import ThreadPoolExecutor

# ================== تنظیمات ==================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = 6781919269
IG_USERNAME = os.environ.get("IG_USERNAME", "")
IG_PASSWORD = os.environ.get("IG_PASSWORD", "")

CONFIG_FILE = "config.json"
STATS_FILE = "stats.json"
USERS_FILE = "users.json"
# ================================================

bot = telebot.TeleBot(BOT_TOKEN, threaded=True)
user_states = {}
audio_urls = {}
executor = ThreadPoolExecutor(max_workers=10)

# ---------- اینستالودر با لاگین ----------
L_context = None
def get_instaloader():
    global L_context
    if L_context is None:
        L = instaloader.Instaloader(
            download_pictures=True,
            download_videos=True,
            download_video_thumbnails=False,
            save_metadata=False,
            compress_json=False,
            post_metadata_txt_pattern=''
        )
        if IG_USERNAME and IG_PASSWORD:
            try:
                L.login(IG_USERNAME, IG_PASSWORD)
                print("✅ Instaloader logged in successfully", flush=True)
            except Exception as e:
                print(f"❌ Instaloader login error: {e}", flush=True)
        L_context = L
    return L_context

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
    "default_quality": "480",
    "welcome_text": """سلام رفیق خوش‌انرژی! 👋
به اینستادانلودر خوش اومدی؛ دنیایی برای دانلود بی‌دغدغه! 🚀

🔻 اینجا هرچی از اینستاگرام بخوای در دسترسه:  پست‌ها • استوری‌ها • هایلایت‌ها • پروفایل‌ها

🎶 حتی آهنگ‌ها و موزیک‌ ویدیوها هم برات می فرستیم!

💡 کمکی لازم داشتی؟ کافیه بزنی: /help

حالا وقتشه لینک رو بفرستی و بقیه کارا رو بسپری به من 😎🚀""",
    "help_text": """📖 راهنمای استفاده از ربات:
1️⃣ لینک پست، ریلز، استوری یا آهنگ اینستاگرام رو برام بفرست.
2️⃣ من فایل رو دانلود می‌کنم و به همراه کپشن/توضیحات برات می‌فرستم.
3️⃣ زیر هر ویدیو دکمه «🎵 دانلود فایل صوتی/آهنگ» هست که با زدنش MP3 برات می‌فرسته!
4️⃣ برای استفاده از ربات باید عضو کانال‌ها/گروه‌های ما بشی.
5️⃣ دستور /admin برای ورود به پنل مدیریت (فقط ادمین)."""
})

stats = load_json(STATS_FILE, {
    "total_users": 0,
    "total_downloads": 0,
    "today_users": [],
    "today_downloads": 0,
    "today_date": str(date.today()),
    "bandwidth_mb": 0,
    "user_downloads": {}
})
users = load_json(USERS_FILE, {})

if stats.get("today_date") != str(date.today()):
    stats["today_date"] = str(date.today())
    stats["today_users"] = []
    stats["today_downloads"] = 0
    save_json(STATS_FILE, stats)

def save_all():
    save_json(CONFIG_FILE, config)
    save_json(STATS_FILE, stats)
    save_json(USERS_FILE, users)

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
            print(f"Error checking {ch}: {e}", flush=True)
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
        markup.add(InlineKeyboardButton(f"🔵 عضویت در @{ch}", url=f"https://t.me/{ch}"))
    markup.add(InlineKeyboardButton("🟢 جوین شدم / بررسی عضویت", callback_data="check_join"))
    return markup

def get_audio_keyboard(url, shortcode):
    audio_urls[shortcode] = url
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(InlineKeyboardButton("🟣 🎵 دانلود فایل صوتی/آهنگ", callback_data=f"audio|{shortcode}"))
    return markup

def admin_panel_keyboard():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🟡 📊 آمار لحظه‌ای", callback_data="admin_stats"),
        InlineKeyboardButton("🔵 👥 کاربران", callback_data="admin_users"),
        InlineKeyboardButton("🟠 ⭐️ مدیریت VIP", callback_data="admin_vip"),
        InlineKeyboardButton("🔴 🚫 مدیریت بن", callback_data="admin_ban"),
        InlineKeyboardButton("🟢 📢 پیام همگانی", callback_data="admin_broadcast"),
        InlineKeyboardButton("⚫️ 💬 تنظیم تبلیغ", callback_data="admin_ad"),
        InlineKeyboardButton("🔵 🎚 تنظیم کیفیت", callback_data="admin_quality"),
        InlineKeyboardButton("⚫️ ⚙️ تنظیمات پویا", callback_data="admin_settings"),
        InlineKeyboardButton("🟣 📢 کانال‌های اجباری", callback_data="manage_channels")
    )
    markup.add(InlineKeyboardButton("🔴 🔙 بستن پنل", callback_data="close_admin"))
    return markup

def settings_keyboard():
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(InlineKeyboardButton(f"🟡 🔢 محدودیت روزانه: {config['daily_limit']}", callback_data="set_limit"))
    markup.add(InlineKeyboardButton(f"🟢 📥 دانلود: {'✅ فعال' if config['download_enabled'] else '❌ غیرفعال'}", callback_data="toggle_download"))
    markup.add(InlineKeyboardButton(f"🟠 📢 تبلیغ: {'✅ فعال' if config['ad_enabled'] else '❌ غیرفعال'}", callback_data="toggle_ad"))
    markup.add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel"))
    return markup

def quality_keyboard():
    markup = InlineKeyboardMarkup(row_width=3)
    for q in ["360", "480", "720", "1080", "best"]:
        label = "بهترین" if q == "best" else f"{q}p"
        mark = "✅ " if config.get("default_quality") == q else ""
        color = "🟢" if config.get("default_quality") == q else "⚫️"
        markup.add(InlineKeyboardButton(f"{color} {mark}{label}", callback_data=f"set_quality_{q}"))
    markup.add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel"))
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
    if is_banned(uid): return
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

    if call.data == "check_join":
        if is_user_joined(uid):
            bot.answer_callback_query(call.id, "✅ عضویت تایید شد!")
            bot.edit_message_text("✅ عضویت شما تایید شد! می‌توانید از ربات استفاده کنید.\n\n" + config["welcome_text"], call.message.chat.id, call.message.message_id)
        else:
            bot.answer_callback_query(call.id, "❌ هنوز عضو نشدی!", show_alert=True)
        return

    if call.data.startswith("audio|"):
        if is_banned(uid):
            bot.answer_callback_query(call.id, "⛔️ مسدود هستید!", show_alert=True)
            return
        if not is_user_joined(uid):
            bot.answer_callback_query(call.id, "⚠️ اول عضو کانال‌ها شوید!", show_alert=True)
            return
        shortcode = call.data.split("|")[1]
        url = audio_urls.get(shortcode)
        if not url:
            bot.answer_callback_query(call.id, "❌ لینک پیدا نشد، دوباره تلاش کن.", show_alert=True)
            return
        bot.answer_callback_query(call.id, "🎵 در حال استخراج آهنگ...")
        bot.send_message(call.message.chat.id, "🎵 در حال دانلود فایل صوتی...")
        executor.submit(process_audio_download, call.message.chat.id, url, shortcode, uid)
        return

    if not is_admin(uid):
        bot.answer_callback_query(call.id, "⛔️ فقط ادمین!", show_alert=True)
        return

    if call.data == "close_admin":
        bot.delete_message(call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_panel":
        bot.edit_message_text("🛠 **پنل مدیریت ربات**\nیکی از گزینه‌ها رو انتخاب کن:", call.message.chat.id, call.message.message_id, reply_markup=admin_panel_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_stats":
        text = f"🟡 📊 **آمار لحظه‌ای ربات**\n\n👥 کل کاربران: {stats['total_users']}\n👤 کاربران امروز: {len(stats['today_users'])}\n📥 کل دانلودها: {stats['total_downloads']}\n📥 دانلود امروز: {stats['today_downloads']}\n📶 پهنای باند: {round(stats['bandwidth_mb'], 2)} MB\n⭐️ VIP: {len(config['vip_users'])}\n🚫 بن‌شده: {len(config['banned_users'])}\n🔢 محدودیت: {config['daily_limit']}\n🎚 کیفیت: {config['default_quality']}\n\n🕒 تاریخ: {stats['today_date']}"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_users":
        text = f"🔵 👥 **لیست کاربران ({len(users)})**\n\n"
        for i, (uid_s, info) in enumerate(list(users.items())[-15:], 1):
            name = info.get("first_name", "")
            uname = info.get("username", "")
            vip = "⭐️" if is_vip(uid_s) else ""
            ban = "🚫" if is_banned(uid_s) else ""
            text += f"{i}. {name} | @{uname if uname else 'بدون‌یوزر'} | `{uid_s}` {vip}{ban}\n"
        bot.edit_message_text(text[:4096], call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_vip":
        text = "🟠 ⭐️ **مدیریت VIP**\n\n"
        text += "VIPهای فعلی:\n" + "\n".join([f"• `{x}`" for x in config["vip_users"]]) if config["vip_users"] else "هیچ کاربر VIP ثبت نشده!"
        text += "\n\n➕ آیدی عددی رو بفرست."
        user_states[uid] = "ADD_VIP"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_ban":
        text = "🔴 🚫 **مدیریت بن**\n\n"
        text += "بن‌شده‌ها:\n" + "\n".join([f"• `{x}`" for x in config["banned_users"]]) if config["banned_users"] else "هیچ کاربری بن نشده!"
        text += "\n\n➕ آیدی عددی رو بفرست."
        user_states[uid] = "ADD_BAN"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel")), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_broadcast":
        user_states[uid] = "BROADCAST"
        bot.edit_message_text("🟢 📢 **پیام همگانی**\n\nمتن پیام رو بفرست:", call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_ad":
        text = f"⚫️ 💬 **تنظیم تبلیغ**\n\nمتن فعلی:\n`{config['ad_text']}`\n\n✏️ متن جدید رو بفرست:"
        user_states[uid] = "EDIT_AD"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup().add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel")))
        bot.answer_callback_query(call.id)
        return

    if call.data == "admin_quality":
        bot.edit_message_text("🔵 🎚 **انتخاب کیفیت پیش‌فرض**\n\nکیفیت فعلی: " + str(config.get("default_quality")), call.message.chat.id, call.message.message_id, reply_markup=quality_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data.startswith("set_quality_"):
        q = call.data.replace("set_quality_", "")
        config["default_quality"] = q
        save_all()
        bot.edit_message_text(f"🟢 🎚 **کیفیت پیش‌فرض**\n\n✅ روی **{q}** تنظیم شد.", call.message.chat.id, call.message.message_id, reply_markup=quality_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id, f"کیفیت: {q}")
        return

    if call.data == "admin_settings":
        bot.edit_message_text("⚫️ ⚙️ **تنظیمات پویا**", call.message.chat.id, call.message.message_id, reply_markup=settings_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id)
        return

    if call.data == "set_limit":
        user_states[uid] = "SET_LIMIT"
        bot.edit_message_text("🔢 عدد جدید محدودیت روزانه:", call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)
        return

    if call.data == "toggle_download":
        config["download_enabled"] = not config["download_enabled"]
        save_all()
        bot.edit_message_text("⚫️ ⚙️ **تنظیمات پویا**", call.message.chat.id, call.message.message_id, reply_markup=settings_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id, f"دانلود: {'فعال' if config['download_enabled'] else 'غیرفعال'}")
        return

    if call.data == "toggle_ad":
        config["ad_enabled"] = not config["ad_enabled"]
        save_all()
        bot.edit_message_text("⚫️ ⚙️ **تنظیمات پویا**", call.message.chat.id, call.message.message_id, reply_markup=settings_keyboard(), parse_mode="Markdown")
        bot.answer_callback_query(call.id, f"تبلیغ: {'فعال' if config['ad_enabled'] else 'غیرفعال'}")
        return

    if call.data == "manage_channels":
        show_manage_channels(call)
        return

    if call.data == "add_channel":
        bot.answer_callback_query(call.id)
        user_states[uid] = "ADD_CHANNEL"
        bot.send_message(call.message.chat.id, "🟣 📢 یوزرنیم کانال/گروه بدون @:")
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
        markup.add(InlineKeyboardButton(f"🔴 ❌ حذف @{ch}", callback_data=f"del_channel_{ch}"))
    markup.add(InlineKeyboardButton("🟢 ➕ افزودن کانال جدید", callback_data="add_channel"))
    markup.add(InlineKeyboardButton("🔴 🔙 بازگشت", callback_data="admin_panel"))
    text = "🟣 📢 کانال‌های عضویت اجباری:\n\n"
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
        if text.isdigit() and text not in [str(x) for x in config["vip_users"]]:
            config["vip_users"].append(text)
            save_all()
            bot.reply_to(message, f"⭐️ VIP اضافه شد.")
        else:
            bot.reply_to(message, "❌ نامعتبر یا تکراری.")
        user_states.pop(uid, None)

    elif state == "ADD_BAN":
        if text.isdigit() and text not in [str(x) for x in config["banned_users"]]:
            config["banned_users"].append(text)
            save_all()
            bot.reply_to(message, f"🚫 بن شد.")
        else:
            bot.reply_to(message, "❌ نامعتبر یا تکراری.")
        user_states.pop(uid, None)

    elif state == "BROADCAST":
        sent, failed = 0, 0
        for user_id in list(users.keys()):
            try:
                bot.send_message(int(user_id), f"📢 **پیام همگانی:**\n\n{text}", parse_mode="Markdown")
                sent += 1
            except:
                failed += 1
        bot.reply_to(message, f"✅ ارسال شد! موفق: {sent} | ناموفق: {failed}")
        user_states.pop(uid, None)

    elif state == "EDIT_AD":
        config["ad_text"] = text
        save_all()
        bot.reply_to(message, "✅ تبلیغ تغییر کرد.")
        user_states.pop(uid, None)

    elif state == "SET_LIMIT":
        if text.isdigit():
            config["daily_limit"] = int(text)
            save_all()
            bot.reply_to(message, f"✅ محدودیت: {text}")
        else:
            bot.reply_to(message, "❌ عدد معتبر بفرست.")
        user_states.pop(uid, None)

@bot.message_handler(commands=['removevip'])
def remove_vip(message):
    if not is_admin(message.from_user.id): return
    parts = message.text.split()
    if len(parts) > 1 and parts[1].isdigit() and parts[1] in [str(x) for x in config["vip_users"]]:
        config["vip_users"] = [x for x in config["vip_users"] if str(x) != parts[1]]
        save_all()
        bot.reply_to(message, f"❌ VIP حذف شد.")

@bot.message_handler(commands=['unban'])
def unban_user(message):
    if not is_admin(message.from_user.id): return
    parts = message.text.split()
    if len(parts) > 1 and parts[1].isdigit() and parts[1] in [str(x) for x in config["banned_users"]]:
        config["banned_users"] = [x for x in config["banned_users"] if str(x) != parts[1]]
        save_all()
        bot.reply_to(message, f"✅ کاربر آنبن شد.")

# ---------- دانلود موشکی (سرعت فوق‌العاده + عکس/آهنگ + دیباگ) ----------
def get_format_string():
    q = config.get("default_quality", "480")
    if q == "best":
        return "best[ext=mp4]/best"
    return f"best[ext=mp4][height<={q}]/worst[ext=mp4][height<={q}]/best[ext=mp4]"

def download_media_fast(url, audio_only=False):
    temp_dir = f"downloads/{uuid.uuid4().hex}"
    os.makedirs(temp_dir, exist_ok=True)
    print(f"🔍 temp_dir: {temp_dir}", flush=True)
    match = re.search(r'(?:p|reel|tv)/([A-Za-z0-9_-]+)', url)
    shortcode = match.group(1) if match else ""

    # ---------- آهنگ ----------
    if audio_only:
        ydl_opts = {
            'outtmpl': os.path.join(temp_dir, '%(id)s_audio.%(ext)s'),
            'quiet': True,
            'no_warnings': True,
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'socket_timeout': 15,
            'retries': 5,
            'concurrent_fragment_downloads': 32,
            'noplaylist': True,
            'nocheckcertificate': True,
            'geo_bypass': True,
            'http_headers': {'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1'}
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            caption = info.get('description', '') or info.get('title', '')
            filename = ydl.prepare_filename(info)
            base, _ = os.path.splitext(filename)
            mp3_file = base + '.mp3'
            if os.path.exists(mp3_file):
                return mp3_file, caption, shortcode, temp_dir
            files = os.listdir(temp_dir)
            print(f"🔍 files in temp_dir (audio): {files}", flush=True)
            if files:
                return os.path.join(temp_dir, files[-1]), caption, shortcode, temp_dir
            return None, caption, shortcode, temp_dir

    # ---------- اینستاگرام: اول yt-dlp ----------
    if ("instagram.com" in url or "instagr.am" in url) and not audio_only:
        ydl_opts = {
            'outtmpl': os.path.join(temp_dir, '%(id)s.%(ext)s'),
            'quiet': True,
            'no_warnings': True,
            'format': get_format_string(),
            'socket_timeout': 15,
            'retries': 3,
            'fragment_retries': 3,
            'concurrent_fragment_downloads': 32,
            'noplaylist': True,
            'nocheckcertificate': True,
            'geo_bypass': True,
            'http_headers': {'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1'}
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                caption = info.get('description', '') or info.get('title', '')
                filename = ydl.prepare_filename(info)
                print(f"🔍 yt-dlp filename: {filename}, exists: {os.path.exists(filename)}", flush=True)
                if not os.path.exists(filename):
                    files = os.listdir(temp_dir)
                    print(f"🔍 files in temp_dir (insta yt-dlp): {files}", flush=True)
                    if files:
                        filename = os.path.join(temp_dir, files[-1])
                if os.path.exists(filename):
                    return filename, caption, shortcode, temp_dir
        except Exception as e:
            print(f"yt-dlp insta error: {e}", flush=True)

        # اگه yt-dlp جواب نداد (عکس یا no video)
        for attempt in range(2):
            try:
                L = get_instaloader()
                if shortcode:
                    post = instaloader.Post.from_shortcode(L.context, shortcode)
                    L.download_post(post, target=temp_dir)
                    caption = post.caption or ""
                    files = [
                        os.path.join(temp_dir, f) for f in os.listdir(temp_dir)
                        if f.endswith(('.mp4', '.jpg', '.jpeg', '.webp'))
                    ]
                    print(f"🔍 files in temp_dir (instaloader): {files}", flush=True)
                    if files:
                        files.sort(key=os.path.getmtime, reverse=True)
                        return files[0], caption, shortcode, temp_dir
            except Exception as e:
                print(f"Instaloader attempt {attempt+1} error: {e}", flush=True)
                time.sleep(1)
        return None, "", shortcode, temp_dir

    # ---------- بقیه پلتفرم‌ها ----------
    ydl_opts = {
        'outtmpl': os.path.join(temp_dir, '%(id)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'format': get_format_string(),
        'socket_timeout': 15,
        'retries': 5,
        'fragment_retries': 5,
        'concurrent_fragment_downloads': 64,
        'noplaylist': True,
        'nocheckcertificate': True,
        'geo_bypass': True,
        'http_headers': {'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1'}
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            caption = info.get('description', '') or info.get('title', '')
            filename = ydl.prepare_filename(info)
            print(f"🔍 yt-dlp filename (other): {filename}, exists: {os.path.exists(filename)}", flush=True)
            if not os.path.exists(filename):
                files = os.listdir(temp_dir)
                print(f"🔍 files in temp_dir (other): {files}", flush=True)
                if files:
                    filename = os.path.join(temp_dir, files[-1])
                else:
                    return None, caption, shortcode, temp_dir
            return filename, caption, shortcode, temp_dir
    except Exception as e:
        print(f"yt-dlp error: {e}", flush=True)
        return None, "", shortcode, temp_dir

# ---------- پردازش صف ----------
def process_link_download(chat_id, url, uid, msg_id):
    temp_dir = None
    try:
        file_path, caption, shortcode, temp_dir = download_media_fast(url)
        if not file_path or not os.path.exists(file_path):
            print(f"❌ file_path={file_path}, exists={os.path.exists(file_path) if file_path else False}", flush=True)
            bot.edit_message_text("❌ فایل پیدا نشد یا لینک نامعتبره.", chat_id, msg_id)
            return
        ext = os.path.splitext(file_path)[1].lower()
        if not caption:
            caption = "📥 دانلود شده توسط ربات"
        size_mb = os.path.getsize(file_path) / (1024 * 1024)
        stats["bandwidth_mb"] = stats.get("bandwidth_mb", 0) + size_mb
        stats["total_downloads"] += 1
        stats["today_downloads"] += 1
        save_json(STATS_FILE, stats)

        markup = get_audio_keyboard(url, shortcode) if shortcode else None

        if ext in ['.mp4', '.mov', '.mkv', '.webm']:
            with open(file_path, 'rb') as v:
                bot.send_video(chat_id, v, caption=caption, supports_streaming=True, timeout=180, reply_markup=markup)
        elif ext in ['.jpg', '.jpeg', '.png', '.webp']:
            with open(file_path, 'rb') as p:
                bot.send_photo(chat_id, p, caption=caption, timeout=180, reply_markup=markup)
        elif ext in ['.mp3', '.m4a', '.wav', '.ogg']:
            with open(file_path, 'rb') as a:
                bot.send_audio(chat_id, a, caption=caption, timeout=180)
        else:
            with open(file_path, 'rb') as d:
                bot.send_document(chat_id, d, caption=caption, timeout=180)

        if config.get("ad_enabled") and not is_vip(uid) and not is_admin(uid):
            try:
                bot.send_message(chat_id, "📢 " + config["ad_text"])
            except: pass

        if not is_admin(uid) and not is_vip(uid):
            inc_daily_count(uid)

        bot.delete_message(chat_id, msg_id)
    except Exception as e:
        bot.edit_message_text(f"❌ خطا در دانلود!\n`{str(e)[:200]}`", chat_id, msg_id, parse_mode="Markdown")
    finally:
        if temp_dir and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)

def process_audio_download(chat_id, url, shortcode, uid):
    temp_dir = None
    try:
        file_path, caption, _, temp_dir = download_media_fast(url, audio_only=True)
        if not file_path or not os.path.exists(file_path):
            print(f"❌ audio file_path={file_path}, exists={os.path.exists(file_path) if file_path else False}", flush=True)
            bot.send_message(chat_id, "❌ نتونستم آهنگ رو استخراج کنم.")
            return
        with open(file_path, 'rb') as a:
            bot.send_audio(chat_id, a, caption=caption or "🎵 فایل صوتی", timeout=180)
    except Exception as e:
        print(f"Audio error: {e}", flush=True)
        bot.send_message(chat_id, "❌ خطا در استخراج آهنگ.")
    finally:
        if temp_dir and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)

# ---------- هندل لینک ----------
URL_PATTERN = re.compile(r'(https?://)?(www\.)?(instagram\.com|instagr\.am|tiktok\.com|youtube\.com|youtu\.be|facebook\.com|fb\.watch|snapchat\.com|pinterest\.com|x\.com|twitter\.com|threads\.net)/\S+', re.IGNORECASE)

@bot.message_handler(func=lambda m: m.text and URL_PATTERN.search(m.text))
def handle_link(message):
    uid = message.from_user.id
    if uid in user_states: return
    if is_banned(uid): return
    if not is_user_joined(uid):
        bot.reply_to(message, "⚠️ برای دانلود ابتدا باید عضو کانال‌ها بشی!", reply_markup=get_join_keyboard())
        return
    if not config.get("download_enabled", True):
        bot.reply_to(message, "⛔️ دانلود موقتاً غیرفعال شده!")
        return
    if not is_admin(uid) and not is_vip(uid):
        if get_daily_count(uid) >= config["daily_limit"]:
            bot.reply_to(message, f"⛔️ محدودیت روزانه ({config['daily_limit']}) تموم شد!\n⭐️ برای نامحدود، VIP بگیرید.")
            return
    url = URL_PATTERN.search(message.text).group(0)
    msg = bot.reply_to(message, "⏳ در حال پردازش...")
    executor.submit(process_link_download, message.chat.id, url, uid, msg.message_id)

# ---------- اجرا ----------
if __name__ == "__main__":
    print("🚀 ربات با موفقیت روشن شد...", flush=True)
    while True:
        try:
            bot.polling(none_stop=True, timeout=60, long_polling_timeout=60)
        except Exception as e:
            print(f"⚠️ قطع شد، راه‌اندازی مجدد... خطا: {e}", flush=True)
            time.sleep(5)