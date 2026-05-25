# -*- coding: utf-8 -*-
import telebot
from telebot import types
import requests
import sqlite3
import json
import time
import os
import re
from dotenv import load_dotenv

# Загрузка переменных окружения
load_dotenv()

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "8761362470:AAFSUn9EQgayQ1VX8YVYFSItI-oR6RXeDIY")

# Получение ID администратора
try:
    ADMIN_ID = int(os.getenv("ADMIN_ID", "123456789"))
except ValueError:
    ADMIN_ID = 123456789

MARZUBAN_HOST = os.getenv("MARZUBAN_HOST", "https://khorhe.duckdns.org:8000")
MARZUBAN_USER = os.getenv("MARZUBAN_USER", "Khorhe89")
MARZUBAN_PASSWORD = os.getenv("MARZUBAN_PASSWORD", "Gul16031989")


# Декодирование переносов строк (\n) из .env
WELCOME_TEXT = os.getenv(
    "WELCOME_TEXT", 
    "👋 Привет! Я бот для продажи TOJVPN \n\nИспользуй меню ниже для покупки и управления своей подпиской."
).replace("\\n", "\n")

PAYMENT_REQUISITES = os.getenv(
    "PAYMENT_REQUISITES", 
    "💳 Реквизиты для оплаты:\n• СБП / Карта: +79991112233 (Банк)\n• ЮMoney: 4100123456789\n\nПосле перевода отправьте чек."
).replace("\\n", "\n")

# --- Загрузка Тарифов из JSON ---
def load_plans():
    try:
        with open("plans.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print("Предупреждение: не удалось загрузить plans.json, используем тарифы по умолчанию. Ошибка:", e)
        return [
            {"id": 1, "title": "Тестовый тариф 1мес/50ГБ", "price": 150, "days": 30, "gb": 50, "desc": "Базовая подписка"},
            {"id": 2, "title": "Премиум тариф 3мес/150ГБ", "price": 400, "days": 90, "gb": 150, "desc": "Максимальная скорость"}
        ]

PLANS = load_plans()

bot = telebot.TeleBot(BOT_TOKEN)

# --- Инициализация локальной БД ---
def init_db():
    conn = sqlite3.connect('vpn_sales.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            active_sub TEXT,
            expire_time INTEGER
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            plan_id INTEGER,
            payment_ref TEXT,
            status TEXT
        )
    ''')
    conn.commit()
    conn.close()

# --- Авторизация в API Marzuban ---
# --- Авторизация в API Marzuban ---
def get_marzuban_token():
    # Если токен уже задан в .env – используем его напрямую
    cached_token = os.getenv("MARZUBAN_ACCESS_TOKEN")
    if cached_token:
        print("⚙️ Используется предзаполненный MARZUBAN_ACCESS_TOKEN из .env")
        return cached_token

    # Иначе получаем токен обычным способом (логин/пароль)
    try:
        url = f"{MARZUBAN_HOST.rstrip('/')}/api/admin/token"
        data = {'username': MARZUBAN_USER, 'password': MARZUBAN_PASSWORD}
        # Отключаем проверку сертификата, если он самоподписан
        r = requests.post(url, data=data, timeout=5, verify=False)
        print(">>> MARZUBAN token запрос:", r.status_code, r.text)
        if r.status_code == 200:
            return r.json().get('access_token')
        else:
            print(f"Ошибка авторизации Marzuban: Статус {r.status_code}, Ответ: {r.text}")
    except Exception as e:
        print("Ошибка авторизации Marzuban:", e)
    return None
    try:
        url = f"{MARZUBAN_HOST.rstrip('/')}/api/admin/token"
        data = {'username': MARZUBAN_USER, 'password': å}
        r = requests.post(url, data=data, timeout=5)
        if r.status_code == 200:
            return r.json().get('access_token')
        else:
            print(f"Ошибка авторизации Marzuban: Статус {r.status_code}, Ответ: {r.text}")
    except Exception as e:
        print("Ошибка авторизации Marzuban:", e)
    return None

# --- Создание пользователя Marzuban ---
def create_marzuban_user(username, limit_bytes, duration_days):
    token = get_marzuban_token()
    if not token:
        print("Ошибка: Токен Marzuban не получен.")
        return None
    
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    url = f"{MARZUBAN_HOST.rstrip('/')}/api/user"
    
    # Расчет лимита трафика и даты окончания
    # limit_bytes: GB * 1024 * 1024 * 1024
    bytes_val = limit_bytes * 1024 * 1024 * 1024
    expire_timestamp = int(time.time()) + (duration_days * 86400)
    
    # Очищаем username от недопустимых символов (Marzuban разрешает только a-z, A-Z, 0-9, _, -, .)
    clean_username = re.sub(r'[^a-zA-Z0-9_\-\.]', '', username)
    if not clean_username:
        clean_username = "user"
    
    payload = {
        "username": f"bot_{clean_username}_{int(time.time() % 10000)}",
        "proxies": {"vmess": {}, "vless": {}, "trojan": {}, "shadowsocks": {}},
        "data_limit": bytes_val,
        "expire": expire_timestamp
    }
    
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=8)
        if r.status_code in [200, 201]:
            user_data = r.json()
            return user_data.get('subscription_url')
        else:
            print(f"Ошибка создания пользователя в Marzuban API: Статус {r.status_code}, Ответ: {r.text}")
    except Exception as e:
        print("Ошибка создания юзера Marzuban:", e)
    return None

# --- Обработчик /start ---
@bot.message_handler(commands=['start'])
def send_welcome(message):
    uid = message.from_user.id
    uname = message.from_user.username or "Anonymous"
    
    # Сохраняем в бд
    conn = sqlite3.connect('vpn_sales.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?,?)", (uid, uname))
    conn.commit()
    conn.close()

    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    item_plans = types.KeyboardButton("🛍️ Купить VPN")
    item_profile = types.KeyboardButton("👤 Мой профиль")
    item_help = types.KeyboardButton("ℹ️ Помощь и Инструкция")
    markup.add(item_plans, item_profile, item_help)
    
    welcome_msg = WELCOME_TEXT
    if ADMIN_ID == 123456789 or str(ADMIN_ID) == "YOUR_TELEGRAM_ADMIN_ID":
        welcome_msg += f"\n\n🔑 *Ваш Telegram ID*: `{uid}`\n_(Скопируйте этот ID и укажите его в файле `.env` в качестве переменной `ADMIN_ID`, чтобы вы могли одобрять и отклонять заявки на покупку VPN!)_"
        
    bot.send_message(uid, welcome_msg, reply_markup=markup, parse_mode="Markdown")

# --- Обработчик Текста ---
@bot.message_handler(func=lambda message: True)
def handle_text(message):
    uid = message.from_user.id
    text = message.text
    
    if text == "🛍️ Купить VPN":
        # Список доступных тарифов в виде кнопок
        markup = types.InlineKeyboardMarkup(row_width=1)
        for plan in PLANS:
            btn = types.InlineKeyboardButton(
                text=f"{plan['title']} — {plan['price']} руб.",
                callback_data=f"buy_plan_{plan['id']}"
            )
            markup.add(btn)
        bot.send_message(uid, "Выберите интересующий вас тариф подписки:", reply_markup=markup)
        
    elif text == "👤 Мой профиль":
        conn = sqlite3.connect('vpn_sales.db')
        cursor = conn.cursor()
        cursor.execute("SELECT active_sub, expire_time FROM users WHERE user_id = ?", (uid,))
        res = cursor.fetchone()
        conn.close()
        
        if res and res[0]:
            sub_url = res[0]
            expire_date = time.strftime('%d.%m.%Y %H:%M', time.localtime(res[1]))
            prof_text = (
                f"🛡️ *Информация о вашей подписке:* \n\n"
                f"👤 Ваша ссылка на VPN:\n`{sub_url}`\n\n"
                f"📅 Активна до: *{expire_date}*\n\n"
                f"Скопируйте ссылку и добавьте ее в v2ray-клиент (v2rayNG / Streisand / Nekobox)."
            )
        else:
            prof_text = "❌ У вас сейчас *нет активных подписок*. Чтобы заказать VPN, используйте кнопку *🛍️ Купить VPN*."
            
        bot.send_message(uid, prof_text, parse_mode="Markdown")
        
    elif text == "ℹ️ Помощь и Инструкция":
        help_text = (
            "⚙️ *Инструкция по настройке VPN*:\n\n"
            "1. Купите подписку в меню '🛍️ Купить VPN'.\n2. Оплатите заказ и дождитесь одобрения администратором.\n"
            "3. Перейдите в '👤 Мой профиль' и скопируйте вашу персональную ссылку.\n"
            "4. Скачайте приложение для вашей ОС:\n"
            "   • *iOS*: Streisand / Shadowrocket \n"
            "   • *Android*: v2rayNG / Nekobox\n"
            "   • *Windows / Mac*: v2rayN / Nekobox\n"
            "5. Импортируйте ссылку в приложение и включите VPN."
        )
        bot.send_message(uid, help_text, parse_mode="Markdown")

# --- Выбор Тарифа callback ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('buy_plan_'))
def process_buy_callback(call):
    uid = call.message.chat.id
    plan_id = int(call.data.replace('buy_plan_', ''))
    
    # Находим тариф
    plan = next((p for p in PLANS if p['id'] == plan_id), None)
    if not plan:
        bot.send_message(uid, "Тариф не найден.")
        return
        
    info_text = (
        f"💳 *Оформление подписки:* {plan['title']}\n"
        f"💰 Стоимость: {plan['price']} руб.\n"
        f"📅 Период: {plan['days']} дней\n"
        f"📈 Лимит трафика: {plan['gb']} ГБ\n\n"
        f"📖 Описание: {plan['desc']}\n\n"
        f"⚠️ _Для оплаты переведите {plan['price']} руб. по реквизитам:_\n\n"
        f"{PAYMENT_REQUISITES}\n\n"
        f"После оплаты отправьте ваш никнейм Telegram и чек в ответном сообщении, нажав кнопку ниже."
    )
    
    markup = types.InlineKeyboardMarkup()
    btn_confirm = types.InlineKeyboardButton("✅ Я оплатил(а)", callback_data=f"confirm_pay_{plan['id']}")
    markup.add(btn_confirm)
    
    try:
        bot.edit_message_text(info_text, uid, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
    except Exception as e:
        # На случай если сообщение не изменилось или возникла другая ошибка
        bot.send_message(uid, info_text, reply_markup=markup, parse_mode="Markdown")

# --- Подтверждение оплаты callback ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('confirm_pay_'))
def process_confirm_pay(call):
    uid = call.message.chat.id
    plan_id = int(call.data.replace('confirm_pay_', ''))
    
    # Запрос чека у пользователя
    msg = bot.send_message(uid, "Пожалуйста, отправьте сообщение с вашим чеком оплаты (Текст, скриншот или ID транзакции):")
    bot.register_next_step_handler(msg, save_order_receipt, plan_id)

def save_order_receipt(message, plan_id):
    uid = message.from_user.id
    username = message.from_user.username or "UsernameEmpty"
    receipt_data = message.text or "[Изображение/Файл оплаты]"
    
    # Сохраняем заказ в БД
    conn = sqlite3.connect('vpn_sales.db')
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO orders (user_id, plan_id, payment_ref, status) VALUES (?,?,?,?)",
        (uid, plan_id, receipt_data, "PENDING")
    )
    order_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    plan = next((p for p in PLANS if p['id'] == plan_id), None)
    plan_title = plan['title'] if plan else "Тариф"
    
    # Оповещение пользователя
    bot.send_message(uid, "⏳ Ваша заявка отправлена на проверку. Администратор вышлет подписку в течение пары минут.")
    
    # Оповещение Администратора
    admin_markup = types.InlineKeyboardMarkup(row_width=2)
    btn_approve = types.InlineKeyboardButton("🟢 Одобрить", callback_data=f"adm_approve_{order_id}")
    btn_cancel = types.InlineKeyboardButton("🔴 Отклонить", callback_data=f"adm_reject_{order_id}")
    admin_markup.add(btn_approve, btn_cancel)
    
    admin_text = (
        f"🔔 *Новый заказ #{order_id}*\n\n"
        f"👤 Покупатель: @{username} (ID: {uid})\n"
        f"📦 Тариф: {plan_title}\n"
        f"📄 Чек/Описание: {receipt_data}\n"
    )
    
    # Отправляем админу уведомление
    try:
        bot.send_message(ADMIN_ID, admin_text, reply_markup=admin_markup, parse_mode="Markdown")
    except Exception as e:
        print(f"Не удалось отправить уведомление администратору (ID: {ADMIN_ID}). Возможно, он не запустил бота: {e}")

# --- Обработчик админских решений callback ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('adm_'))
def process_admin_decision(call):
    if call.message.chat.id != ADMIN_ID:
        return
        
    action_data = call.data.split('_')
    action = action_data[1] # "approve" или "reject"
    order_id = int(action_data[2])
    
    conn = sqlite3.connect('vpn_sales.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, plan_id, status FROM orders WHERE id = ?", (order_id,))
    order = cursor.fetchone()
    
    if not order or order[2] != "PENDING":
        bot.answer_callback_query(call.id, "Заказ уже обработан или не найден.")
        conn.close()
        return
        
    user_id = order[0]
    plan_id = order[1]
    
    plan = next((p for p in PLANS if p['id'] == plan_id), None)
    if not plan:
        bot.answer_callback_query(call.id, "Тариф не найден.")
        conn.close()
        return
        
    if action == "approve":
        # Обновляем статус заказа
        cursor.execute("UPDATE orders SET status = 'APPROVED' WHERE id = ?", (order_id,))
        
        # Получаем данные покупателя
        cursor.execute("SELECT username FROM users WHERE user_id = ?", (user_id,))
        user_row = cursor.fetchone()
        uname = user_row[0] if user_row else f"User_{user_id}"
        
        # ГЕНЕРИРУЕМ ПОДПИСКУ В MARZUBAN
        sub_link = create_marzuban_user(uname, plan['gb'], plan['days'])
        
        if sub_link:
            expire_timestamp = int(time.time()) + (plan['days'] * 86400)
            cursor.execute(
                "UPDATE users SET active_sub = ?, expire_time = ? WHERE user_id = ?",
                (sub_link, expire_timestamp, user_id)
            )
            conn.commit()
            
            # Уведомляем клиента
            user_msg = (
                f"🎉 *Ваша оплата успешно подтверждена!* \n\n"
                f"📦 Выбранный тариф: *{plan['title']}*\n"
                f"🛡️ Твоя VPN ссылка:\n`{sub_link}`\n\n"
                f"Импортируйте её в ваше приложение по инструкции в меню 'ℹ️ Помощь и Инструкция'."
            )
            try:
                bot.send_message(user_id, user_msg, parse_mode="Markdown")
            except Exception as e:
                print(f"Не удалось отправить сообщение пользователю {user_id}: {e}")
            
            # Ответ админу
            bot.edit_message_text(f"✅ Заказ #{order_id} успешно ОДОБРЕН. VPN ссылка создана и выслана пользователю.", ADMIN_ID, call.message.message_id)
        else:
            conn.rollback()
            bot.send_message(ADMIN_ID, "❌ Ошибка при генерации VPN ссылки на стороне Marzuban API. Проверьте хост/пароль!")
            bot.answer_callback_query(call.id, "Ошибка создания VPN в Marzuban")
            
    else: # Reject
        cursor.execute("UPDATE orders SET status = 'REJECTED' WHERE id = ?", (order_id,))
        conn.commit()
        
        try:
            bot.send_message(user_id, "❌ К сожалению, ваша оплата VPN не была подтверждена администратором. Напишите нам, если это ошибка.")
        except Exception as e:
            print(f"Не удалось отправить сообщение об отклонении пользователю {user_id}: {e}")
            
        bot.edit_message_text(f"❌ Заказ #{order_id} был ОТКЛОНЕН.", ADMIN_ID, call.message.message_id)
        
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Telegram VPN Бот запущен...")
    try:
        bot.infinity_polling(timeout=10, long_polling_timeout=5)
    except Exception as e:
        print("Ошибка запуска пуллинга:", e)
