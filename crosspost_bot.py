# -*- coding: utf-8 -*-
"""
crosspost_bot.py — Telegram-бот-триггер для кросспостинга.

Кидаешь боту фото с подписью → бот скачивает его и раскидывает по площадкам
через адаптеры из crosspost_media.py, затем присылает отчёт по каждой площадке.
Сделано в стиле suggestions_bot.py (aiogram).

Два режима (выбираются автоматически):
  • polling — локально / на worker'е (когда нет публичного URL);
  • webhook — на Render free web-сервисе (URL берётся из RENDER_EXTERNAL_URL).

ENV:
  BOT_TOKEN  — токен бота от @BotFather (им же постится в Telegram-канал).
  OWNER_ID   — твой Telegram user id; только он может постить. Узнать: @userinfobot.
  PLATFORMS  — площадки через запятую (по умолчанию tg,x,ig,boosty,fansly).
  ADMIN_CHAT_ID + токены площадок (X_*, IG_*, BOOSTY_*, FANSLY_* …) — см. crosspost_media.py.
  WEBHOOK_BASE — необяз.; на Render подставляется автоматически (RENDER_EXTERNAL_URL).
"""

import os
import asyncio
import tempfile

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message

from crosspost_media import crosspost

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
PLATFORMS = os.getenv("PLATFORMS", "tg,x,ig,boosty,fansly")

# Есть публичный URL → webhook (web-сервис), иначе → polling.
# На Render web-сервисе RENDER_EXTERNAL_URL задаётся платформой автоматически.
WEBHOOK_BASE = os.getenv("WEBHOOK_BASE") or os.getenv("RENDER_EXTERNAL_URL", "")
WEBHOOK_PATH = f"/webhook/{BOT_TOKEN}"
PORT = int(os.getenv("PORT", "10000"))

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


def _is_owner(message: Message) -> bool:
    # OWNER_ID=0 → защита выключена (для локального теста). На проде задай OWNER_ID.
    return OWNER_ID == 0 or message.from_user.id == OWNER_ID


@dp.message(Command("start", "help"))
async def start(message: Message):
    await message.answer(
        "👋 Бот-кросспостер.\n\n"
        "📸 Пришли мне фото с подписью — раскидаю его по площадкам "
        "(Telegram, X, Instagram, Boosty, Fansly…).\n"
        "📥 Отчёт по каждой площадке пришлю сюда."
    )


@dp.message(F.photo)
async def handle_photo(message: Message):
    if not _is_owner(message):
        await message.answer("⛔ Постить может только владелец бота.")
        return

    caption = message.caption or ""
    await message.answer("⏳ Заливаю на площадки…")

    # Скачиваем самое крупное фото во временный файл.
    photo = message.photo[-1]
    tg_file = await bot.get_file(photo.file_id)
    tmp = os.path.join(tempfile.gettempdir(), f"{photo.file_unique_id}.jpg")
    await bot.download_file(tg_file.file_path, destination=tmp)

    # Адаптеры синхронные (requests/tweepy) — гоним в отдельном потоке.
    only = [p.strip() for p in PLATFORMS.split(",") if p.strip()]
    results = await asyncio.to_thread(crosspost, tmp, caption, only)

    try:
        os.remove(tmp)
    except OSError:
        pass

    done = sum(1 for _, ok, _ in results if ok)
    lines = [f"{'✅' if ok else '⛔'} {name} — {info}" for name, ok, info in results]
    await message.answer(f"📥 Итог: {done}/{len(results)}\n\n" + "\n".join(lines))


@dp.message()
async def fallback(message: Message):
    await message.answer("Пришли именно фото (как изображение) с подписью.")


async def _on_startup(bot: Bot):
    await bot.set_webhook(f"{WEBHOOK_BASE}{WEBHOOK_PATH}", drop_pending_updates=True)


def run_webhook():
    """Webhook-режим для Render free web-сервиса."""
    from aiohttp import web
    from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

    async def health(request):
        return web.Response(text="ok")

    dp.startup.register(_on_startup)
    app = web.Application()
    app.router.add_get("/", health)                       # health-check / пингер
    SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    web.run_app(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    if WEBHOOK_BASE:
        print(f"🌐 webhook: {WEBHOOK_BASE}{WEBHOOK_PATH} (порт {PORT})")
        run_webhook()
    else:
        print("🔁 polling (нет WEBHOOK_BASE / RENDER_EXTERNAL_URL)")
        asyncio.run(dp.start_polling(bot))
