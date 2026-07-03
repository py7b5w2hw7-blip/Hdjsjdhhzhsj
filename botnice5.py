import asyncio
import sqlite3
import os
from datetime import datetime, date
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message, LabeledPrice, PreCheckoutQuery,
    InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
)

# ---------------- LOAD ENV ----------------
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ---------------- DB ----------------
db = sqlite3.connect("bot.db")
cur = db.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    banned INTEGER DEFAULT 0
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    time TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    time TEXT
)
""")

db.commit()


def add_user(uid):
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
    db.commit()


def is_banned(uid):
    cur.execute("SELECT banned FROM users WHERE user_id=?", (uid,))
    r = cur.fetchone()
    return r and r[0] == 1


def log_visit(uid):
    cur.execute("INSERT INTO visits (user_id, time) VALUES (?, ?)",
                (uid, datetime.now().isoformat()))
    db.commit()


def log_payment(uid, amount):
    cur.execute("INSERT INTO stats (user_id, amount, time) VALUES (?, ?, ?)",
                (uid, amount, datetime.now().isoformat()))
    db.commit()


def today():
    d = date.today().isoformat()

    cur.execute("SELECT COALESCE(SUM(amount),0) FROM stats WHERE date(time)=?", (d,))
    money = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM visits WHERE date(time)=?", (d,))
    visits = cur.fetchone()[0]

    return money, visits


# ---------------- START ----------------
@dp.message(F.text.startswith("/start"))
async def start(m: Message):
    uid = m.from_user.id
    add_user(uid)

    if is_banned(uid):
        return

    log_visit(uid)

    parts = m.text.split()
    if len(parts) > 1:
        amount = parts[1]

        if amount in ["950", "600", "450", "350"]:
            await bot.send_invoice(
                chat_id=uid,
                title="Пополнение",
                description=f"{amount} ⭐",
                payload=f"pay_{amount}",
                provider_token="",
                currency="XTR",
                prices=[LabeledPrice(label="Stars", amount=int(amount))]
            )
        return

    if uid == ADMIN_ID:
        await m.answer("👑 /admin")


# ---------------- PAYMENT ----------------
@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(q.id, ok=True)


@dp.message(F.successful_payment)
async def success(m: Message):
    uid = m.from_user.id
    amount = m.successful_payment.total_amount

    log_payment(uid, amount)

    await bot.send_message(
        ADMIN_ID,
        f"💰 ОПЛАТА\nID: {uid}\nСумма: {amount} ⭐"
    )


# ---------------- ADMIN ----------------
def menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="stats")],
        [InlineKeyboardButton(text="🚫 Бан", callback_data="ban")]
    ])


@dp.message(F.text == "/admin")
async def admin(m: Message):
    if m.from_user.id != ADMIN_ID:
        return

    await m.answer("Админ панель", reply_markup=menu())


@dp.callback_query(F.data == "stats")
async def stats(c: CallbackQuery):
    money, visits = today()
    await c.message.answer(f"📊 Сегодня\n💰 {money} ⭐\n👁 {visits}")


@dp.message(F.text.startswith("/ban"))
async def ban(m: Message):
    if m.from_user.id != ADMIN_ID:
        return

    uid = int(m.text.split()[1])

    cur.execute("UPDATE users SET banned=1 WHERE user_id=?", (uid,))
    db.commit()

    await m.answer("Забанен")


# ---------------- RUN ----------------
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())