# -*- coding: utf-8 -*-
"""
crosspost_media.py — заливка ОДНОГО фото сразу на все площадки одним скриптом.

Сделано в стиле suggestions_bot.py: настройки через переменные окружения (os.getenv),
модульные обработчики, в конце — отчёт (как админу в боте-предложке).

ЗАПУСК (CLI):
    python crosspost_media.py "C:\\путь\\photo.jpg" "Текст подписи"
    python crosspost_media.py "C:\\путь\\photo.jpg" "Подпись" --only tg,x,ig

Каждая площадка = одна функция post_<name>(image_path, caption, cfg) -> (ok, info).
Где есть официальный API — код рабочий. Где API нет — честная заглушка с пояснением.

Зависимости (ставить только под нужные площадки):
    pip install requests          # Telegram, Instagram, Boosty, Fansly
    pip install tweepy            # X / Twitter
"""

import os
import sys
import json
import uuid
from datetime import datetime, timezone

# requests нужен почти везде; если не стоит — площадки на нём просто отключатся.
try:
    import requests
except ImportError:
    requests = None


# ─────────────────────────────────────────────────────────────────────────────
# НАСТРОЙКИ (через переменные окружения, как BOT_TOKEN/ADMIN_CHAT_ID в боте)
# ─────────────────────────────────────────────────────────────────────────────
CONFIG = {
    # Telegram
    "TG_BOT_TOKEN": os.getenv("BOT_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN"),
    "TG_CHAT_ID":   os.getenv("ADMIN_CHAT_ID", "-1002842765228"),

    # X / Twitter (developer.x.com → ключи приложения)
    "X_API_KEY":        os.getenv("X_API_KEY", ""),
    "X_API_SECRET":     os.getenv("X_API_SECRET", ""),
    "X_ACCESS_TOKEN":   os.getenv("X_ACCESS_TOKEN", ""),
    "X_ACCESS_SECRET":  os.getenv("X_ACCESS_SECRET", ""),

    # Instagram (Graph API: Business/Creator аккаунт + Facebook-страница)
    "IG_USER_ID":      os.getenv("IG_USER_ID", ""),
    "IG_ACCESS_TOKEN": os.getenv("IG_ACCESS_TOKEN", ""),
    # Graph API НЕ принимает локальный файл — нужен публичный URL картинки:
    "IMAGE_PUBLIC_URL": os.getenv("IMAGE_PUBLIC_URL", ""),

    # Boosty (неофициально: токен из cookie/сессии браузера)
    "BOOSTY_TOKEN": os.getenv("BOOSTY_TOKEN", ""),
    "BOOSTY_BLOG":  os.getenv("BOOSTY_BLOG", ""),

    # Fansly (неофициально: authorization token из браузера)
    "FANSLY_TOKEN": os.getenv("FANSLY_TOKEN", ""),
    # Если медиа уже загружено в Fansly — можно сразу указать его id (рабочий путь):
    "FANSLY_MEDIA_ID": os.getenv("FANSLY_MEDIA_ID", ""),

    # TikTok (Content Posting API, нужен одобренный dev-аккаунт)
    "TIKTOK_ACCESS_TOKEN": os.getenv("TIKTOK_ACCESS_TOKEN", ""),
}


# ─────────────────────────────────────────────────────────────────────────────
# РАБОЧИЕ АДАПТЕРЫ (официальные API)
# ─────────────────────────────────────────────────────────────────────────────
def post_tg(image_path, caption, cfg):
    """Telegram — официальный Bot API sendPhoto. Полностью рабочий."""
    if requests is None:
        return False, "нет модуля requests (pip install requests)"
    token = cfg["TG_BOT_TOKEN"]
    if not token or token == "YOUR_TELEGRAM_BOT_TOKEN":
        return False, "не задан BOT_TOKEN"

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    with open(image_path, "rb") as f:
        r = requests.post(
            url,
            data={"chat_id": cfg["TG_CHAT_ID"], "caption": caption, "parse_mode": "HTML"},
            files={"photo": f},
            timeout=60,
        )
    if r.ok and r.json().get("ok"):
        return True, "опубликовано"
    return False, f"HTTP {r.status_code}: {r.text[:200]}"


def post_x(image_path, caption, cfg):
    """X / Twitter — официальный API. Загрузка медиа (v1.1) + твит (v2)."""
    try:
        import tweepy
    except ImportError:
        return False, "нет модуля tweepy (pip install tweepy)"
    if not all([cfg["X_API_KEY"], cfg["X_API_SECRET"],
                cfg["X_ACCESS_TOKEN"], cfg["X_ACCESS_SECRET"]]):
        return False, "не заданы ключи X_*"

    auth = tweepy.OAuth1UserHandler(
        cfg["X_API_KEY"], cfg["X_API_SECRET"],
        cfg["X_ACCESS_TOKEN"], cfg["X_ACCESS_SECRET"],
    )
    api_v1 = tweepy.API(auth)                       # media_upload только в v1.1
    media = api_v1.media_upload(filename=image_path)

    client = tweepy.Client(
        consumer_key=cfg["X_API_KEY"], consumer_secret=cfg["X_API_SECRET"],
        access_token=cfg["X_ACCESS_TOKEN"], access_token_secret=cfg["X_ACCESS_SECRET"],
    )
    resp = client.create_tweet(text=caption, media_ids=[media.media_id])
    return True, f"твит id={resp.data.get('id')}"


def post_ig(image_path, caption, cfg):
    """Instagram — Graph API. ВАЖНО: картинка должна быть по публичному URL."""
    if requests is None:
        return False, "нет модуля requests"
    if not cfg["IG_USER_ID"] or not cfg["IG_ACCESS_TOKEN"]:
        return False, "не заданы IG_USER_ID / IG_ACCESS_TOKEN"
    image_url = cfg["IMAGE_PUBLIC_URL"]
    if not image_url:
        return False, "нужен IMAGE_PUBLIC_URL (Graph API не берёт локальный файл)"

    base = "https://graph.facebook.com/v19.0"
    # 1) контейнер
    c = requests.post(
        f"{base}/{cfg['IG_USER_ID']}/media",
        data={"image_url": image_url, "caption": caption,
              "access_token": cfg["IG_ACCESS_TOKEN"]},
        timeout=60,
    ).json()
    if "id" not in c:
        return False, f"контейнер не создан: {c}"
    # 2) публикация
    p = requests.post(
        f"{base}/{cfg['IG_USER_ID']}/media_publish",
        data={"creation_id": c["id"], "access_token": cfg["IG_ACCESS_TOKEN"]},
        timeout=60,
    ).json()
    if "id" in p:
        return True, f"пост id={p['id']}"
    return False, f"публикация не прошла: {p}"


# ─────────────────────────────────────────────────────────────────────────────
# НЕОФИЦИАЛЬНЫЕ АДАПТЕРЫ (по известной структуре API).
#   Боевые эндпоинты этих площадок недокументированы и меняются.
#   Места с пометкой [СВЕРИТЬ] подтверди своим запросом из браузера:
#   DevTools → Network → нужный запрос → правый клик → Copy as cURL.
# ─────────────────────────────────────────────────────────────────────────────
def _boosty_token(raw):
    """Достаёт accessToken: принимает и «сырой» токен, и JSON из cookie `auth`."""
    import urllib.parse
    raw = raw.strip()
    if "accessToken" in raw:
        try:
            return json.loads(urllib.parse.unquote(raw)).get("accessToken", raw)
        except Exception:
            pass
    return raw


def post_boosty(image_path, caption, cfg):
    """
    Boosty — официального API нет; реализация по неофициальному api.boosty.to.

    BOOSTY_TOKEN — accessToken. Где взять: DevTools → Application → Cookies →
      boosty.to → cookie `auth` (URL-кодированный JSON). Можно вставить как весь
      JSON из cookie, так и только accessToken — разберём оба варианта.
    BOOSTY_BLOG  — имя блога из адреса boosty.to/<имя>.
    """
    if requests is None:
        return False, "нет модуля requests"
    if not cfg["BOOSTY_TOKEN"] or not cfg["BOOSTY_BLOG"]:
        return False, "не заданы BOOSTY_TOKEN / BOOSTY_BLOG"

    token = _boosty_token(cfg["BOOSTY_TOKEN"])
    blog = cfg["BOOSTY_BLOG"].strip().lstrip("@")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 crosspost",
    }

    # 1) Проверка токена.
    who = requests.get("https://api.boosty.to/v1/user/current", headers=headers, timeout=30)
    if who.status_code in (401, 403):
        return False, "токен невалиден/просрочен — обнови BOOSTY_TOKEN"
    if not who.ok:
        return False, f"проверка токена: HTTP {who.status_code}"

    # 2) Создание поста с картинкой: multipart, файл прикреплён под uuid блока.
    media_id = str(uuid.uuid4())
    # [СВЕРИТЬ] Блочный формат Boosty (Draft.js-подобный): текст — JSON-строка
    # вида ["текст","unstyled",[]]. Картинка — блок image с id == имени файла-поля.
    data_blocks = [
        {"type": "image", "id": media_id, "rendition": "", "url": ""},
        {"type": "text", "modificator": "",
         "content": json.dumps([caption or "", "unstyled", []], ensure_ascii=False)},
    ]
    teaser = [{"type": "text", "modificator": "",
               "content": json.dumps([(caption or "")[:80], "unstyled", []], ensure_ascii=False)}]

    fields = {
        "title": (None, ""),
        "data": (None, json.dumps(data_blocks, ensure_ascii=False)),
        "teaserData": (None, json.dumps(teaser, ensure_ascii=False)),
        "price": (None, "0"),          # 0 = бесплатный пост
        "hasChat": (None, "false"),
        "tags": (None, ""),
    }
    with open(image_path, "rb") as f:
        fields[media_id] = (os.path.basename(image_path), f, "image/jpeg")
        r = requests.post(
            f"https://api.boosty.to/v1/blog/{blog}/post/",
            headers=headers, files=fields, timeout=120,
        )
    if r.ok:
        return True, "пост создан"
    # Чаще всего проблема тут — формат полей data / teaserData.
    return False, f"HTTP {r.status_code}: {r.text[:180]} [СВЕРИТЬ поля поста]"


def _fansly_headers(token):
    """Заголовки Fansly. [СВЕРИТЬ] для write-запросов может требоваться ещё
    набор fansly-* заголовков (client-id/check) из твоего захваченного запроса."""
    return {
        "Authorization": token,
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": "https://fansly.com",
        "Referer": "https://fansly.com/",
        "User-Agent": "Mozilla/5.0 crosspost",
    }


def _fansly_upload_media(image_path, token):
    """[СВЕРИТЬ] Загрузка медиа в Fansly — многошаговая и подписанная (CDN):
    init → signed PUT на CDN → finalize. Сними последовательность из DevTools
    и реализуй здесь; функция должна вернуть media_id."""
    raise NotImplementedError("media-upload требует захвата запроса из DevTools")


def post_fansly(image_path, caption, cfg):
    """
    Fansly — официального API нет; реализация по неофициальному apiv3.fansly.com.

    FANSLY_TOKEN — значение заголовка Authorization из браузера: DevTools →
      Network → любой запрос к apiv3.fansly.com → заголовок `authorization`
      (длинная строка). Слово Bearer добавлять НЕ нужно.

    Загрузка медиа на Fansly — подписанная и многошаговая, поэтому:
      • задан FANSLY_MEDIA_ID → постим с уже загруженным медиа (рабочий путь);
      • иначе пробуем загрузить сами [СВЕРИТЬ: нужен твой захваченный запрос].
    """
    if requests is None:
        return False, "нет модуля requests"
    token = cfg["FANSLY_TOKEN"]
    if not token:
        return False, "не задан FANSLY_TOKEN"

    headers = _fansly_headers(token)
    api = "https://apiv3.fansly.com/api/v1"

    # 1) Проверка токена.
    me = requests.get(f"{api}/account/me", headers=headers, timeout=30)
    if me.status_code in (401, 403):
        return False, "токен невалиден/просрочен — обнови FANSLY_TOKEN"
    if not me.ok:
        return False, f"проверка токена: HTTP {me.status_code}"

    # 2) Получаем media_id (готовый из env или грузим сами).
    media_id = cfg.get("FANSLY_MEDIA_ID", "")
    if not media_id:
        try:
            media_id = _fansly_upload_media(image_path, token)
        except NotImplementedError as e:
            return False, f"нет media-upload: {e}. Задай FANSLY_MEDIA_ID или сними cURL"
    if not media_id:
        return False, "не удалось получить media_id"

    # 3) Создаём пост на стене с вложением. [СВЕРИТЬ] тело /post.
    payload = {
        "content": caption or "",
        "attachments": [{"contentId": media_id, "contentType": 1, "pos": 0}],
    }
    r = requests.post(f"{api}/post", headers=headers, json=payload, timeout=60)
    if r.ok:
        return True, "пост создан"
    return False, f"HTTP {r.status_code}: {r.text[:180]} [СВЕРИТЬ тело /post]"


def post_tiktok(image_path, caption, cfg):
    """TikTok — Content Posting API есть, но нужен ОДОБРЕННЫЙ dev-аккаунт + OAuth."""
    if not cfg["TIKTOK_ACCESS_TOKEN"]:
        return False, "не задан TIKTOK_ACCESS_TOKEN (нужен одобренный app)"
    # Photo Mode: POST /v2/post/publish/content/init/ → upload → publish.
    return False, "скелет: подключить TikTok Content Posting API"


# ─────────────────────────────────────────────────────────────────────────────
# ПЛОЩАДКИ БЕЗ ПОСТИНГА ФОТО (честные заглушки)
# ─────────────────────────────────────────────────────────────────────────────
def not_supported(reason):
    def _stub(image_path, caption, cfg):
        return False, reason
    return _stub


# ─────────────────────────────────────────────────────────────────────────────
# РЕЕСТР ПЛОЩАДОК: ключ для --only → (человекочитаемое имя, функция)
# ─────────────────────────────────────────────────────────────────────────────
PLATFORMS = {
    "tg":         ("Telegram",   post_tg),
    "x":          ("X/Twitter",  post_x),
    "ig":         ("Instagram",  post_ig),
    "boosty":     ("Boosty",     post_boosty),
    "fansly":     ("Fansly",     post_fansly),
    "tiktok":     ("TikTok",     post_tiktok),
    "onlyfans":   ("OnlyFans",   not_supported("нет API, автоматизация против ToS")),
    "chaturbate": ("Chaturbate", not_supported("стрим-сайт, постинга фото нет")),
    "bongacams":  ("BongaCams",  not_supported("стрим-сайт, постинга фото нет")),
    "youtube":    ("YouTube",    not_supported("постинга фото нет (только видео)")),
    "twitch":     ("Twitch",     not_supported("стрим-платформа, постинга фото нет")),
}


# ─────────────────────────────────────────────────────────────────────────────
# ДИСПЕТЧЕР + ОТЧЁТ (как админ-сообщение в боте-предложке)
# ─────────────────────────────────────────────────────────────────────────────
def crosspost(image_path, caption, only=None):
    keys = only if only else list(PLATFORMS.keys())
    print(f"\n📤 Заливаю фото: {image_path}")
    print(f"📝 Подпись: {caption or '(без подписи)'}")
    print(f"🕒 {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC\n")

    results = []
    for key in keys:
        if key not in PLATFORMS:
            results.append((key, False, "неизвестная площадка"))
            continue
        name, func = PLATFORMS[key]
        try:
            ok, info = func(image_path, caption, CONFIG)
        except Exception as e:
            ok, info = False, f"ошибка: {e}"
        mark = "✅" if ok else "⛔"
        print(f"{mark} {name:12} — {info}")
        results.append((name, ok, info))

    done = sum(1 for _, ok, _ in results if ok)
    print(f"\n📥 Итог: успешно {done} из {len(results)}")
    return results


def main():
    args = [a for a in sys.argv[1:]]
    only = None
    if "--only" in args:
        i = args.index("--only")
        only = [k.strip() for k in args[i + 1].split(",")]
        del args[i:i + 2]

    if not args:
        print('Использование: python crosspost_media.py "C:\\path\\photo.jpg" "подпись" [--only tg,x,ig]')
        print("Площадки:", ", ".join(PLATFORMS.keys()))
        sys.exit(1)

    image_path = args[0]
    caption = args[1] if len(args) > 1 else ""

    if not os.path.isfile(image_path):
        print(f"⛔ Файл не найден: {image_path}")
        sys.exit(1)

    crosspost(image_path, caption, only)


if __name__ == "__main__":
    main()
