import json
import os
from datetime import datetime
from aiogram import Bot, Dispatcher, types

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "-1002842765228"))

bot = Bot(token=BOT_TOKEN, parse_mode="HTML")
dp = Dispatcher()

SUGGESTIONS_FILE = "suggestions.json"


def load_suggestions():
    try:
        with open(SUGGESTIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def save_suggestions(data):
    with open(SUGGESTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@dp.message.register(commands=["start", "help"])
async def send_welcome(message: types.Message):
    text = (
        "👋 Привет! Это бот-предложка.\n\n"
        "📌 Отправь своё предложение прямо в чат.\n"
        "📌 Я сохраню его и пришлю администратору.\n\n"
        "Команды:\n"
        "/my_suggestions — посмотреть свои предложения\n"
        "/help — помощь"
    )
    await message.answer(text)


@dp.message.register(commands=["my_suggestions"])
async def my_suggestions(message: types.Message):
    user_id = message.from_user.id
    all_suggestions = load_suggestions()
    user_suggestions = [
        s for s in all_suggestions if s["user_id"] == user_id
    ]

    if not user_suggestions:
        await message.answer("У тебя пока нет сохранённых предложений.")
        return

    response = "📝 Твои предложения:\n\n"
    for idx, s in enumerate(user_suggestions, start=1):
        response += (
            f"{idx}. {s['text']}\n"
            f"   Дата: {s['created_at']}\n\n"
        )

    await message.answer(response)


@dp.message.register(lambda message: message.text and not message.text.startswith("/"))
async def handle_suggestion(message: types.Message):
    suggestion_text = message.text.strip()
    if len(suggestion_text) < 5:
        await message.answer("Слишком короткое предложение. Опиши подробнее.")
        return

    suggestion = {
        "user_id": message.from_user.id,
        "username": message.from_user.username or "",
        "first_name": message.from_user.first_name or "",
        "text": suggestion_text,
        "created_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
    }

    data = load_suggestions()
    data.append(suggestion)
    save_suggestions(data)

    await message.answer("Спасибо! Предложение отправлено администратору.")

    admin_text = (
        "📥 Новое предложение:\n\n"
        f"Пользователь: @{suggestion['username'] or 'без ника'}\n"
        f"Имя: {suggestion['first_name']}\n"
        f"ID: {suggestion['user_id']}\n\n"
        f"Текст:\n{suggestion['text']}\n\n"
        f"Время (UTC): {suggestion['created_at']}"
    )
    await bot.send_message(ADMIN_CHAT_ID, admin_text)


if __name__ == "__main__":
    dp.run_polling(bot, skip_updates=True)