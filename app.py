import json
import logging
import os
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote
from uuid import uuid4

import requests
from dotenv import load_dotenv
from flask import Flask, Response, abort, redirect, render_template_string, request, send_from_directory, url_for
import telebot
from telebot import apihelper
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup, Message


APP_DIR = Path(__file__).resolve().parent
load_dotenv(APP_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
BOT_API_BASE_URL = os.getenv("BOT_API_BASE_URL", "https://api.telegram.org").strip().rstrip("/")
BOT_API_FILE_BASE_URL = os.getenv("BOT_API_FILE_BASE_URL", BOT_API_BASE_URL).strip().rstrip("/")
BOT_API_CONNECT_TIMEOUT = int(os.getenv("BOT_API_CONNECT_TIMEOUT", "30"))
BOT_API_READ_TIMEOUT = int(os.getenv("BOT_API_READ_TIMEOUT", "600"))
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", "storage")).resolve()
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "5120"))
DOWNLOAD_CHUNK_SIZE = int(os.getenv("DOWNLOAD_CHUNK_SIZE", str(1024 * 1024)))
PROGRESS_UPDATE_SECONDS = int(os.getenv("PROGRESS_UPDATE_SECONDS", "3"))
PROGRESS_UPDATE_PERCENT = int(os.getenv("PROGRESS_UPDATE_PERCENT", "5"))
LOCAL_FILE_PATH_PREFIX = os.getenv("LOCAL_FILE_PATH_PREFIX", "/var/lib/telegram-bot-api").strip()
LOCAL_FILE_PATH_REPLACEMENT = os.getenv("LOCAL_FILE_PATH_REPLACEMENT", "").strip()
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()
ACCESS_TOKEN_HOURS = int(os.getenv("ACCESS_TOKEN_HOURS", "1"))
USERS_DB_PATH = STORAGE_DIR / "users.json"
ACCESS_TOKENS_DB_PATH = STORAGE_DIR / "access_tokens.json"

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required. Put it in .env or environment variables.")

if not PUBLIC_BASE_URL:
    raise RuntimeError("PUBLIC_BASE_URL is required, for example: https://files.example.com")

STORAGE_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("telegram-file-bot")

apihelper.API_URL = f"{BOT_API_BASE_URL}/bot{{0}}/{{1}}"
apihelper.FILE_URL = f"{BOT_API_FILE_BASE_URL}/file/bot{{0}}/{{1}}"
apihelper.CONNECT_TIMEOUT = BOT_API_CONNECT_TIMEOUT
apihelper.READ_TIMEOUT = BOT_API_READ_TIMEOUT

bot = telebot.TeleBot(BOT_TOKEN)
web = Flask(__name__)
USERS_DB_LOCK = threading.Lock()
ACCESS_TOKENS_DB_LOCK = threading.Lock()

ADMIN_TEMPLATE = """
<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>پنل مدیریت فایل‌ها</title>
  <style>
    :root {
      color-scheme: light;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --bg: #f6f7f9;
      --surface: #ffffff;
      --text: #1f2937;
      --muted: #6b7280;
      --line: #e5e7eb;
      --primary: #0f766e;
      --danger: #b91c1c;
      --warning: #92400e;
    }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
    }
    .wrap {
      width: min(1180px, calc(100% - 32px));
      margin: 32px auto;
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 18px;
    }
    h1 {
      font-size: 24px;
      margin: 0;
    }
    nav {
      display: flex;
      gap: 8px;
      margin-bottom: 18px;
      flex-wrap: wrap;
    }
    .stats {
      color: var(--muted);
      font-size: 14px;
    }
    .panel {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      overflow: hidden;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05);
    }
    table {
      width: 100%;
      border-collapse: collapse;
    }
    th, td {
      padding: 14px 16px;
      border-bottom: 1px solid var(--line);
      text-align: right;
      vertical-align: middle;
      font-size: 14px;
    }
    th {
      color: var(--muted);
      font-weight: 600;
      background: #fafafa;
    }
    tr:last-child td {
      border-bottom: 0;
    }
    .filename {
      direction: ltr;
      unicode-bidi: plaintext;
      max-width: 360px;
      overflow-wrap: anywhere;
      font-weight: 600;
    }
    .muted {
      color: var(--muted);
      font-size: 13px;
    }
    .actions {
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
    }
    .badge {
      border-radius: 999px;
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 0 9px;
      font-size: 12px;
      background: #ecfdf5;
      color: #047857;
      white-space: nowrap;
    }
    .badge.blocked {
      background: #fef2f2;
      color: var(--danger);
    }
    a.button, button {
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #fff;
      color: var(--text);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 34px;
      padding: 0 12px;
      text-decoration: none;
      font: inherit;
      font-size: 13px;
      white-space: nowrap;
    }
    a.primary {
      border-color: var(--primary);
      color: var(--primary);
    }
    a.active {
      background: var(--primary);
      border-color: var(--primary);
      color: #fff;
    }
    button.danger {
      border-color: #fecaca;
      color: var(--danger);
    }
    button.warning {
      border-color: #fed7aa;
      color: var(--warning);
    }
    .empty {
      padding: 40px 16px;
      text-align: center;
      color: var(--muted);
    }
    @media (max-width: 760px) {
      header {
        align-items: flex-start;
        flex-direction: column;
      }
      table, thead, tbody, th, td, tr {
        display: block;
      }
      thead {
        display: none;
      }
      tr {
        border-bottom: 1px solid var(--line);
        padding: 12px 0;
      }
      td {
        border: 0;
        padding: 7px 14px;
      }
      td::before {
        content: attr(data-label);
        display: block;
        color: var(--muted);
        font-size: 12px;
        margin-bottom: 4px;
      }
    }
  </style>
</head>
<body>
  <main class="wrap">
    <header>
      <div>
        <h1>پنل مدیریت فایل‌ها</h1>
        <div class="stats">{{ files|length }} فایل - مجموع حجم: {{ total_size_label }}{% if active_user %} - کاربر: {{ active_user.display_name }}{% endif %}</div>
      </div>
      <a class="button primary" href="{{ url_for('admin_index') }}">تازه‌سازی</a>
    </header>

    <nav>
      <a class="button active" href="{{ url_for('admin_index') }}">فایل‌ها</a>
      <a class="button" href="{{ url_for('admin_users') }}">کاربران</a>
      {% if active_user %}<a class="button" href="{{ url_for('admin_index') }}">حذف فیلتر کاربر</a>{% endif %}
    </nav>

    <section class="panel">
      {% if files %}
      <table>
        <thead>
          <tr>
            <th>فایل</th>
            <th>حجم</th>
            <th>زمان</th>
            <th>کاربر</th>
            <th>عملیات</th>
          </tr>
        </thead>
        <tbody>
          {% for file in files %}
          <tr>
            <td data-label="فایل">
              <div class="filename">{{ file.filename }}</div>
              <div class="muted">{{ file.item_id }}</div>
            </td>
            <td data-label="حجم">{{ file.size_label }}</td>
            <td data-label="زمان">{{ file.created_at }}</td>
            <td data-label="کاربر">
              {{ file.uploader }}
              {% if file.telegram_user_id %}
              <div class="muted">
                id: {{ file.telegram_user_id }}
                {% if file.telegram_username %}- @{{ file.telegram_username }}{% endif %}
              </div>
              {% endif %}
              {% if file.chat_id %}<div class="muted">chat: {{ file.chat_id }}</div>{% endif %}
            </td>
            <td data-label="عملیات">
              <div class="actions">
                <a class="button primary" href="{{ file.public_url }}">دانلود</a>
                <a class="button" href="{{ file.public_url }}" target="_blank" rel="noreferrer">باز کردن</a>
                {% if file.telegram_user_id %}<a class="button" href="{{ url_for('admin_index', user_id=file.telegram_user_id) }}">فایل‌های کاربر</a>{% endif %}
                <form method="post" action="{{ url_for('admin_delete_file', item_id=file.item_id) }}" onsubmit="return confirm('این فایل حذف شود؟');">
                  <button class="danger" type="submit">حذف</button>
                </form>
              </div>
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
      {% else %}
      <div class="empty">هنوز فایلی روی سرور ذخیره نشده است.</div>
      {% endif %}
    </section>
  </main>
</body>
</html>
"""

USERS_TEMPLATE = """
<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>مدیریت کاربران</title>
  <style>
    :root {
      color-scheme: light;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --bg: #f6f7f9;
      --surface: #ffffff;
      --text: #1f2937;
      --muted: #6b7280;
      --line: #e5e7eb;
      --primary: #0f766e;
      --danger: #b91c1c;
      --warning: #92400e;
    }
    body { margin: 0; background: var(--bg); color: var(--text); }
    .wrap { width: min(1180px, calc(100% - 32px)); margin: 32px auto; }
    header { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 18px; }
    h1 { font-size: 24px; margin: 0; }
    nav { display: flex; gap: 8px; margin-bottom: 18px; flex-wrap: wrap; }
    .stats, .muted { color: var(--muted); font-size: 13px; }
    .panel { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; overflow: hidden; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05); }
    table { width: 100%; border-collapse: collapse; }
    th, td { padding: 14px 16px; border-bottom: 1px solid var(--line); text-align: right; vertical-align: middle; font-size: 14px; }
    th { color: var(--muted); font-weight: 600; background: #fafafa; }
    tr:last-child td { border-bottom: 0; }
    .actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    a.button, button { border: 1px solid var(--line); border-radius: 6px; background: #fff; color: var(--text); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; min-height: 34px; padding: 0 12px; text-decoration: none; font: inherit; font-size: 13px; white-space: nowrap; }
    a.primary, a.active { border-color: var(--primary); color: var(--primary); }
    a.active { background: var(--primary); color: #fff; }
    button.danger { border-color: #fecaca; color: var(--danger); }
    button.warning { border-color: #fed7aa; color: var(--warning); }
    .badge { border-radius: 999px; display: inline-flex; align-items: center; min-height: 24px; padding: 0 9px; font-size: 12px; background: #ecfdf5; color: #047857; white-space: nowrap; }
    .badge.blocked { background: #fef2f2; color: var(--danger); }
    .empty { padding: 40px 16px; text-align: center; color: var(--muted); }
    @media (max-width: 760px) {
      header { align-items: flex-start; flex-direction: column; }
      table, thead, tbody, th, td, tr { display: block; }
      thead { display: none; }
      tr { border-bottom: 1px solid var(--line); padding: 12px 0; }
      td { border: 0; padding: 7px 14px; }
      td::before { content: attr(data-label); display: block; color: var(--muted); font-size: 12px; margin-bottom: 4px; }
    }
  </style>
</head>
<body>
  <main class="wrap">
    <header>
      <div>
        <h1>مدیریت کاربران</h1>
        <div class="stats">{{ users|length }} کاربر - {{ blocked_count }} مسدود</div>
      </div>
      <a class="button primary" href="{{ url_for('admin_users') }}">تازه‌سازی</a>
    </header>

    <nav>
      <a class="button" href="{{ url_for('admin_index') }}">فایل‌ها</a>
      <a class="button active" href="{{ url_for('admin_users') }}">کاربران</a>
    </nav>

    <section class="panel">
      {% if users %}
      <table>
        <thead>
          <tr>
            <th>کاربر</th>
            <th>آمار فایل</th>
            <th>آخرین فعالیت</th>
            <th>وضعیت</th>
            <th>عملیات</th>
          </tr>
        </thead>
        <tbody>
          {% for user in users %}
          <tr>
            <td data-label="کاربر">
              <strong>{{ user.display_name }}</strong>
              <div class="muted">id: {{ user.id }}{% if user.username %} - @{{ user.username }}{% endif %}</div>
              {% if user.chat_id %}<div class="muted">chat: {{ user.chat_id }}</div>{% endif %}
            </td>
            <td data-label="آمار فایل">
              {{ user.file_count }} فایل
              <div class="muted">{{ user.total_size_label }}</div>
            </td>
            <td data-label="آخرین فعالیت">{{ user.last_seen_at }}</td>
            <td data-label="وضعیت">
              {% if user.blocked %}<span class="badge blocked">مسدود</span>{% else %}<span class="badge">فعال</span>{% endif %}
            </td>
            <td data-label="عملیات">
              <div class="actions">
                <a class="button primary" href="{{ url_for('admin_index', user_id=user.id) }}">فایل‌ها</a>
                {% if user.blocked %}
                <form method="post" action="{{ url_for('admin_unblock_user', user_id=user.id) }}">
                  <button type="submit">آزاد کردن</button>
                </form>
                {% else %}
                <form method="post" action="{{ url_for('admin_block_user', user_id=user.id) }}" onsubmit="return confirm('این کاربر مسدود شود؟');">
                  <button class="warning" type="submit">مسدود کردن</button>
                </form>
                {% endif %}
              </div>
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
      {% else %}
      <div class="empty">هنوز کاربری ثبت نشده است.</div>
      {% endif %}
    </section>
  </main>
</body>
</html>
"""

USER_FILES_TEMPLATE = """
<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>فایل‌های من</title>
  <style>
    :root {
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --bg: #f6f7f9;
      --surface: #ffffff;
      --text: #1f2937;
      --muted: #6b7280;
      --line: #e5e7eb;
      --primary: #0f766e;
    }
    body { margin: 0; background: var(--bg); color: var(--text); }
    .wrap { width: min(900px, calc(100% - 32px)); margin: 32px auto; }
    header { margin-bottom: 18px; }
    h1 { font-size: 24px; margin: 0 0 6px; }
    .muted { color: var(--muted); font-size: 14px; }
    .panel { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
    .item { display: grid; grid-template-columns: 1fr auto; gap: 12px; align-items: center; padding: 14px 16px; border-bottom: 1px solid var(--line); }
    .item:last-child { border-bottom: 0; }
    .name { direction: ltr; unicode-bidi: plaintext; overflow-wrap: anywhere; font-weight: 600; }
    a.button { border: 1px solid var(--primary); border-radius: 6px; color: var(--primary); min-height: 34px; padding: 0 12px; text-decoration: none; display: inline-flex; align-items: center; justify-content: center; white-space: nowrap; }
    .empty { padding: 40px 16px; text-align: center; color: var(--muted); }
    @media (max-width: 640px) {
      .item { grid-template-columns: 1fr; }
      a.button { width: fit-content; }
    }
  </style>
</head>
<body>
  <main class="wrap">
    <header>
      <h1>فایل‌های من</h1>
      <div class="muted">{{ files|length }} فایل - اعتبار لینک تا {{ expires_at }}</div>
    </header>
    <section class="panel">
      {% if files %}
        {% for file in files %}
        <div class="item">
          <div>
            <div class="name">{{ file.filename }}</div>
            <div class="muted">{{ file.size_label }} - {{ file.created_at }}</div>
          </div>
          <a class="button" href="{{ file.public_url }}">دانلود</a>
        </div>
        {% endfor %}
      {% else %}
        <div class="empty">هنوز فایلی برای شما ذخیره نشده است.</div>
      {% endif %}
    </section>
  </main>
</body>
</html>
"""


def safe_name(name: Optional[str], fallback: str) -> str:
    cleaned = "".join(ch for ch in (name or "") if ch.isalnum() or ch in " ._-()[]").strip()
    return cleaned or fallback


def format_bytes(size: int) -> str:
    value = float(size)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def progress_bar(percent: int) -> str:
    filled = max(0, min(10, percent // 10))
    return "[" + "#" * filled + "-" * (10 - filled) + "]"


def make_progress_text(done: int, total: Optional[int]) -> str:
    if total:
        percent = min(100, int(done * 100 / total))
        return (
            f"در حال ذخیره روی سرور...\n"
            f"{progress_bar(percent)} {percent}%\n"
            f"{format_bytes(done)} از {format_bytes(total)}"
        )
    return f"در حال ذخیره روی سرور...\n{format_bytes(done)} منتقل شد"


def make_telegram_progress_updater(status_message: Message) -> Callable[[int, Optional[int], bool], None]:
    last_update_at = 0.0
    last_percent = -1

    def update(done: int, total: Optional[int], force: bool = False) -> None:
        nonlocal last_update_at, last_percent
        now = time.monotonic()
        percent = int(done * 100 / total) if total else -1
        should_update = force or (now - last_update_at >= PROGRESS_UPDATE_SECONDS)
        if total and percent >= 0:
            should_update = should_update or percent >= last_percent + PROGRESS_UPDATE_PERCENT

        if not should_update:
            return

        try:
            bot.edit_message_text(
                make_progress_text(done, total),
                chat_id=status_message.chat.id,
                message_id=status_message.message_id,
            )
            last_update_at = now
            last_percent = percent
        except apihelper.ApiTelegramException as exc:
            if "message is not modified" not in str(exc).lower():
                logger.warning("Could not update progress message: %s", exc)

    return update


def resolve_local_bot_api_path(file_path: str) -> Path:
    path = Path(file_path)
    if not path.is_absolute():
        return path

    if LOCAL_FILE_PATH_REPLACEMENT and LOCAL_FILE_PATH_PREFIX:
        prefix = Path(LOCAL_FILE_PATH_PREFIX)
        try:
            relative_path = path.relative_to(prefix)
        except ValueError:
            return path
        return Path(LOCAL_FILE_PATH_REPLACEMENT) / relative_path

    return path


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_iso_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def wants_admin() -> bool:
    auth = request.authorization
    return bool(auth and auth.username == ADMIN_USERNAME and auth.password == ADMIN_PASSWORD)


def require_admin():
    if not ADMIN_PASSWORD:
        return Response("ADMIN_PASSWORD is not configured.", 503)
    if wants_admin():
        return None
    return Response(
        "Authentication required.",
        401,
        headers={"WWW-Authenticate": 'Basic realm="Telegram File Bot Admin"'},
    )


def read_metadata(item_dir: Path) -> dict:
    metadata_file = item_dir / "metadata.json"
    if not metadata_file.exists():
        return {}
    try:
        return json.loads(metadata_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Could not read metadata from %s", metadata_file)
        return {}


def write_metadata(item_dir: Path, metadata: dict) -> None:
    (item_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_users() -> dict:
    if not USERS_DB_PATH.exists():
        return {}
    try:
        return json.loads(USERS_DB_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Could not read users database from %s", USERS_DB_PATH)
        return {}


def save_users(users: dict) -> None:
    USERS_DB_PATH.write_text(
        json.dumps(users, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_access_tokens() -> dict:
    if not ACCESS_TOKENS_DB_PATH.exists():
        return {}
    try:
        return json.loads(ACCESS_TOKENS_DB_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Could not read access tokens database from %s", ACCESS_TOKENS_DB_PATH)
        return {}


def save_access_tokens(tokens: dict) -> None:
    ACCESS_TOKENS_DB_PATH.write_text(
        json.dumps(tokens, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def cleanup_expired_access_tokens(tokens: dict) -> dict:
    now = datetime.now(timezone.utc)
    return {
        token: data
        for token, data in tokens.items()
        if parse_iso_datetime(data.get("expires_at", "1970-01-01T00:00:00+00:00")) > now
    }


def create_user_access_token(user_id: str) -> dict:
    token = uuid4().hex + uuid4().hex
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_HOURS)
    with ACCESS_TOKENS_DB_LOCK:
        tokens = cleanup_expired_access_tokens(load_access_tokens())
        tokens[token] = {
            "token": token,
            "user_id": str(user_id),
            "created_at": iso_now(),
            "expires_at": expires_at.isoformat(timespec="seconds"),
        }
        save_access_tokens(tokens)
    return tokens[token]


def get_valid_access_token(token: str) -> Optional[dict]:
    with ACCESS_TOKENS_DB_LOCK:
        tokens = cleanup_expired_access_tokens(load_access_tokens())
        save_access_tokens(tokens)
        data = tokens.get(token)
    if not data:
        return None
    if parse_iso_datetime(data["expires_at"]) <= datetime.now(timezone.utc):
        return None
    return data


def build_user_display_name_from_parts(first_name, last_name, username, user_id) -> str:
    parts = [part for part in [first_name, last_name] if part]
    if username:
        parts.append(f"@{username}")
    return " ".join(parts) if parts else str(user_id)


def build_user_display_name(user) -> str:
    if not user:
        return "نامشخص"
    return build_user_display_name_from_parts(user.first_name, user.last_name, user.username, user.id)


def upsert_user(telegram_user, chat_id: Optional[int]) -> Optional[dict]:
    if not telegram_user:
        return None

    user_id = str(telegram_user.id)
    with USERS_DB_LOCK:
        users = load_users()
        existing = users.get(user_id, {})
        now = iso_now()
        users[user_id] = {
            "id": user_id,
            "first_name": telegram_user.first_name,
            "last_name": telegram_user.last_name,
            "username": telegram_user.username,
            "display_name": build_user_display_name(telegram_user),
            "chat_id": chat_id or existing.get("chat_id"),
            "first_seen_at": existing.get("first_seen_at") or now,
            "last_seen_at": now,
            "blocked": bool(existing.get("blocked", False)),
        }
        save_users(users)
        return users[user_id]


def upsert_user_from_message(message: Message) -> Optional[dict]:
    return upsert_user(message.from_user, message.chat.id if message.chat else None)


def get_user(user_id: str) -> Optional[dict]:
    with USERS_DB_LOCK:
        return load_users().get(str(user_id))


def is_user_blocked(user_id: Optional[str]) -> bool:
    if not user_id:
        return False
    user = get_user(str(user_id))
    return bool(user and user.get("blocked"))


def set_user_blocked(user_id: str, blocked: bool) -> None:
    with USERS_DB_LOCK:
        users = load_users()
        user = users.get(str(user_id))
        if not user:
            user = {
                "id": str(user_id),
                "display_name": str(user_id),
                "first_seen_at": iso_now(),
            }
        user["blocked"] = blocked
        user["updated_at"] = iso_now()
        users[str(user_id)] = user
        save_users(users)


def list_saved_files(user_id: Optional[str] = None) -> list[dict]:
    files = []
    for item_dir in STORAGE_DIR.iterdir():
        if not item_dir.is_dir():
            continue

        stored_files = [path for path in item_dir.iterdir() if path.is_file() and path.name != "metadata.json"]
        if not stored_files:
            continue

        path = stored_files[0]
        stat = path.stat()
        metadata = read_metadata(item_dir)
        item_id = item_dir.name
        filename = path.name
        created_at = metadata.get("created_at") or datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")
        uploader = metadata.get("uploader") or "نامشخص"
        telegram_user_id = metadata.get("telegram_user_id")

        if user_id and str(telegram_user_id) != str(user_id):
            continue

        files.append(
            {
                "item_id": item_id,
                "filename": filename,
                "size": stat.st_size,
                "size_label": format_bytes(stat.st_size),
                "created_at": created_at,
                "uploader": uploader,
                "chat_id": metadata.get("chat_id"),
                "telegram_user_id": telegram_user_id,
                "telegram_username": metadata.get("telegram_username"),
                "public_url": f"{PUBLIC_BASE_URL}/files/{item_id}/{quote(filename)}",
            }
        )

    return sorted(files, key=lambda file: file["created_at"], reverse=True)


def list_users_with_stats(files: list[dict]) -> list[dict]:
    with USERS_DB_LOCK:
        users = load_users()

    stats = {}
    for file in files:
        user_id = file.get("telegram_user_id")
        if not user_id:
            continue
        user_id = str(user_id)
        if user_id not in stats:
            stats[user_id] = {"file_count": 0, "total_size": 0}
        stats[user_id]["file_count"] += 1
        stats[user_id]["total_size"] += file["size"]

    for user_id, user_stats in stats.items():
        users.setdefault(
            user_id,
            {
                "id": user_id,
                "display_name": user_id,
                "first_seen_at": "",
                "last_seen_at": "",
                "blocked": False,
            },
        )
        users[user_id]["file_count"] = user_stats["file_count"]
        users[user_id]["total_size"] = user_stats["total_size"]

    for user_id, user in users.items():
        user["id"] = str(user.get("id") or user_id)
        user["display_name"] = user.get("display_name") or user.get("username") or user["id"]
        user["file_count"] = int(user.get("file_count", 0))
        user["total_size"] = int(user.get("total_size", 0))
        user["total_size_label"] = format_bytes(user["total_size"])
        user["blocked"] = bool(user.get("blocked", False))
        user["last_seen_at"] = user.get("last_seen_at") or "-"

    return sorted(users.values(), key=lambda user: (user["last_seen_at"], user["file_count"]), reverse=True)


def make_user_panel_keyboard() -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardMarkup(row_width=1)
    keyboard.add(
        InlineKeyboardButton("لیست فایل‌های من", callback_data="my_files"),
        InlineKeyboardButton("لینک موقت یک‌ساعته", callback_data="my_temp_link"),
    )
    return keyboard


def make_my_files_text(user_id: str, limit: int = 10) -> str:
    files = list_saved_files(user_id=user_id)
    if not files:
        return "هنوز فایلی برای شما ذخیره نشده است."

    lines = [f"فایل‌های شما: {len(files)} مورد"]
    for index, file in enumerate(files[:limit], start=1):
        lines.append(
            f"{index}. {file['filename']}\n"
            f"حجم: {file['size_label']}\n"
            f"لینک: {file['public_url']}"
        )

    if len(files) > limit:
        lines.append("برای دیدن همه فایل‌ها، لینک موقت یک‌ساعته بگیرید.")

    return "\n\n".join(lines)


def create_temp_link_text(user_id: str) -> str:
    data = create_user_access_token(user_id)
    link = f"{PUBLIC_BASE_URL}/my/{data['token']}"
    return f"لینک موقت فایل‌های شما تا {data['expires_at']} معتبر است:\n{link}"


def get_message_file_size(message: Message) -> Optional[int]:
    if message.document:
        return message.document.file_size
    if message.video:
        return message.video.file_size
    if message.audio:
        return message.audio.file_size
    if message.voice:
        return message.voice.file_size
    if message.photo:
        return message.photo[-1].file_size
    return None


ProgressCallback = Callable[[int, Optional[int], bool], None]


def copy_local_file(source: Path, target: Path, progress: Optional[ProgressCallback] = None) -> None:
    total = source.stat().st_size
    done = 0
    if progress:
        progress(done, total, True)
    with source.open("rb") as src, target.open("wb") as dst:
        while True:
            chunk = src.read(DOWNLOAD_CHUNK_SIZE)
            if not chunk:
                break
            dst.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total, False)
    if progress:
        progress(done, total, True)


def download_remote_file(
    file_path: str,
    target: Path,
    expected_size: Optional[int] = None,
    progress: Optional[ProgressCallback] = None,
) -> None:
    url = f"{BOT_API_FILE_BASE_URL}/file/bot{BOT_TOKEN}/{quote(file_path, safe='/')}"
    with requests.get(url, stream=True, timeout=(BOT_API_CONNECT_TIMEOUT, BOT_API_READ_TIMEOUT)) as response:
        response.raise_for_status()
        total = expected_size
        if not total and response.headers.get("content-length"):
            total = int(response.headers["content-length"])
        done = 0
        if progress:
            progress(done, total, True)
        with target.open("wb") as file:
            for chunk in response.iter_content(chunk_size=DOWNLOAD_CHUNK_SIZE):
                if chunk:
                    file.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total, False)
        if progress:
            progress(done, total, True)


def save_telegram_file(
    message: Message,
    file_id: str,
    original_name: Optional[str],
    progress: Optional[ProgressCallback] = None,
) -> str:
    file_size = get_message_file_size(message)
    if MAX_FILE_MB > 0 and file_size and file_size > MAX_FILE_MB * 1024 * 1024:
        raise ValueError(f"File is larger than {MAX_FILE_MB} MB.")

    telegram_file = bot.get_file(file_id)
    file_path = telegram_file.file_path
    if not file_path:
        raise RuntimeError("Telegram did not return a file path.")

    item_id = uuid4().hex
    item_dir = STORAGE_DIR / item_id
    item_dir.mkdir(parents=True, exist_ok=False)

    fallback_name = Path(file_path).name or f"{message.content_type or 'file'}.bin"
    filename = safe_name(original_name, fallback_name)
    target = item_dir / filename

    original_local_source = Path(file_path)
    local_source = resolve_local_bot_api_path(file_path)
    if original_local_source.is_absolute():
        if not local_source.exists():
            raise RuntimeError(
                "Local Bot API returned a local file path, but the bot cannot read it. "
                f"Original path: {original_local_source}; resolved path: {local_source}"
            )
        copy_local_file(local_source, target, progress=progress)
    else:
        download_remote_file(file_path, target, expected_size=file_size, progress=progress)

    user = message.from_user
    uploader_parts = []
    if user:
        uploader_parts = [part for part in [user.first_name, user.last_name] if part]
        if user.username:
            uploader_parts.append(f"@{user.username}")

    write_metadata(
        item_dir,
        {
            "item_id": item_id,
            "filename": filename,
            "created_at": iso_now(),
            "size": target.stat().st_size,
            "content_type": message.content_type,
            "chat_id": message.chat.id if message.chat else None,
            "telegram_user_id": user.id if user else None,
            "telegram_username": user.username if user else None,
            "telegram_first_name": user.first_name if user else None,
            "telegram_last_name": user.last_name if user else None,
            "uploader": " ".join(uploader_parts) if uploader_parts else "نامشخص",
        },
    )

    return f"{PUBLIC_BASE_URL}/files/{item_id}/{quote(filename)}"


def handle_file(message: Message, file_id: str, original_name: Optional[str]) -> None:
    user_record = upsert_user_from_message(message)
    if user_record and user_record.get("blocked"):
        bot.reply_to(message, "حساب شما توسط مدیر مسدود شده است.")
        return

    status_message = bot.reply_to(
        message,
        "در حال آماده‌سازی فایل...\nاگر فایل بزرگ باشد، گرفتن اطلاعات اولیه ممکن است کمی طول بکشد.",
    )
    progress = make_telegram_progress_updater(status_message)
    try:
        download_url = save_telegram_file(message, file_id, original_name, progress=progress)
    except ValueError as exc:
        bot.reply_to(message, str(exc))
        return
    except apihelper.ApiTelegramException as exc:
        if "file is too big" in str(exc).lower():
            bot.reply_to(
                message,
                "این فایل برای Bot API ابری تلگرام بزرگ است. برای فایل‌های بزرگ باید Local Bot API Server فعال باشد.",
            )
            return
        logger.exception("Telegram API error")
        bot.reply_to(message, "خطا از سمت Telegram API. لاگ سرور را بررسی کنید.")
        return
    except RuntimeError as exc:
        if "local file path" in str(exc).lower():
            logger.exception("Local Bot API file path is not readable")
            bot.reply_to(
                message,
                "Local Bot API مسیر فایل را داده، اما ربات به آن مسیر دسترسی ندارد. "
                "volume/path فایل‌های telegram-bot-api باید برای ربات هم mount شود.",
            )
            return
        logger.exception("Runtime error")
        bot.reply_to(message, "خطا در ذخیره فایل. لاگ سرور را بررسی کنید.")
        return
    except Exception:
        logger.exception("Failed to save Telegram file")
        bot.reply_to(message, "خطا در ذخیره فایل. لاگ سرور را بررسی کنید.")
        return

    try:
        bot.edit_message_text(
            f"فایل ذخیره شد.\n{download_url}",
            chat_id=status_message.chat.id,
            message_id=status_message.message_id,
        )
    except apihelper.ApiTelegramException:
        bot.reply_to(message, f"فایل ذخیره شد:\n{download_url}")


@bot.message_handler(commands=["start", "help"])
def start(message: Message) -> None:
    upsert_user_from_message(message)
    bot.reply_to(
        message,
        "سلام. یک فایل، عکس، ویدئو یا صدا بفرست تا روی سرور ذخیره کنم و لینک دانلود بدهم.\n"
        "برای دیدن فایل‌های خودت از /panel استفاده کن.",
    )


@bot.message_handler(commands=["panel"])
def user_panel(message: Message) -> None:
    user_record = upsert_user_from_message(message)
    if user_record and user_record.get("blocked"):
        bot.reply_to(message, "حساب شما توسط مدیر مسدود شده است.")
        return
    bot.reply_to(message, "پنل فایل‌های شما:", reply_markup=make_user_panel_keyboard())


@bot.message_handler(commands=["myfiles"])
def my_files(message: Message) -> None:
    user_record = upsert_user_from_message(message)
    if user_record and user_record.get("blocked"):
        bot.reply_to(message, "حساب شما توسط مدیر مسدود شده است.")
        return
    bot.reply_to(message, make_my_files_text(str(message.from_user.id)))


@bot.message_handler(commands=["myfiles_link"])
def my_files_link(message: Message) -> None:
    user_record = upsert_user_from_message(message)
    if user_record and user_record.get("blocked"):
        bot.reply_to(message, "حساب شما توسط مدیر مسدود شده است.")
        return
    bot.reply_to(message, create_temp_link_text(str(message.from_user.id)))


@bot.callback_query_handler(func=lambda call: call.data in {"my_files", "my_temp_link"})
def user_panel_callback(call) -> None:
    chat_id = call.message.chat.id if call.message else None
    user_record = upsert_user(call.from_user, chat_id)
    if user_record and user_record.get("blocked"):
        bot.answer_callback_query(call.id, "حساب شما توسط مدیر مسدود شده است.", show_alert=True)
        return

    if call.data == "my_files":
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, make_my_files_text(str(call.from_user.id)))
        return

    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, create_temp_link_text(str(call.from_user.id)))


@bot.message_handler(content_types=["document"])
def document(message: Message) -> None:
    handle_file(message, message.document.file_id, message.document.file_name)


@bot.message_handler(content_types=["photo"])
def photo(message: Message) -> None:
    largest = message.photo[-1]
    handle_file(message, largest.file_id, f"photo-{largest.file_unique_id}.jpg")


@bot.message_handler(content_types=["video"])
def video(message: Message) -> None:
    name = message.video.file_name or f"video-{message.video.file_unique_id}.mp4"
    handle_file(message, message.video.file_id, name)


@bot.message_handler(content_types=["audio"])
def audio(message: Message) -> None:
    name = message.audio.file_name or f"audio-{message.audio.file_unique_id}.mp3"
    handle_file(message, message.audio.file_id, name)


@bot.message_handler(content_types=["voice"])
def voice(message: Message) -> None:
    handle_file(message, message.voice.file_id, f"voice-{message.voice.file_unique_id}.ogg")


@web.get("/health")
def health():
    return {"ok": True}


@web.get("/files/<item_id>/<path:filename>")
def serve_file(item_id: str, filename: str):
    item_dir = STORAGE_DIR / item_id
    if not item_dir.is_dir():
        abort(404)
    return send_from_directory(item_dir, filename, as_attachment=True)


@web.get("/my/<token>")
def user_temp_files(token: str):
    data = get_valid_access_token(token)
    if not data:
        return Response("This link is expired or invalid.", 404)

    files = list_saved_files(user_id=data["user_id"])
    return render_template_string(
        USER_FILES_TEMPLATE,
        files=files,
        expires_at=data["expires_at"],
    )


@web.get("/admin")
def admin_index():
    auth_response = require_admin()
    if auth_response is not None:
        return auth_response

    user_id = request.args.get("user_id")
    files = list_saved_files(user_id=user_id)
    total_size = sum(file["size"] for file in files)
    active_user = get_user(user_id) if user_id else None
    return render_template_string(
        ADMIN_TEMPLATE,
        files=files,
        total_size_label=format_bytes(total_size),
        active_user=active_user,
    )


@web.get("/admin/users")
def admin_users():
    auth_response = require_admin()
    if auth_response is not None:
        return auth_response

    files = list_saved_files()
    users = list_users_with_stats(files)
    blocked_count = sum(1 for user in users if user.get("blocked"))
    return render_template_string(
        USERS_TEMPLATE,
        users=users,
        blocked_count=blocked_count,
    )


@web.post("/admin/users/<user_id>/block")
def admin_block_user(user_id: str):
    auth_response = require_admin()
    if auth_response is not None:
        return auth_response

    set_user_blocked(user_id, True)
    return redirect(url_for("admin_users"))


@web.post("/admin/users/<user_id>/unblock")
def admin_unblock_user(user_id: str):
    auth_response = require_admin()
    if auth_response is not None:
        return auth_response

    set_user_blocked(user_id, False)
    return redirect(url_for("admin_users"))


@web.post("/admin/files/<item_id>/delete")
def admin_delete_file(item_id: str):
    auth_response = require_admin()
    if auth_response is not None:
        return auth_response

    if not item_id or any(ch not in "0123456789abcdef" for ch in item_id.lower()):
        abort(404)

    item_dir = STORAGE_DIR / item_id
    if not item_dir.is_dir() or item_dir.parent != STORAGE_DIR:
        abort(404)

    shutil.rmtree(item_dir)
    return redirect(url_for("admin_index"))


def run_bot() -> None:
    logger.info("Starting Telegram polling")
    bot.infinity_polling(skip_pending=True, allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    logger.info("Loaded env file: %s", APP_DIR / ".env")
    logger.info("Bot API base URL: %s", BOT_API_BASE_URL)
    logger.info("Bot API file base URL: %s", BOT_API_FILE_BASE_URL)
    logger.info("Bot API timeout: connect=%ss read=%ss", BOT_API_CONNECT_TIMEOUT, BOT_API_READ_TIMEOUT)
    logger.info("Progress updates: every %ss or %s%%", PROGRESS_UPDATE_SECONDS, PROGRESS_UPDATE_PERCENT)
    if LOCAL_FILE_PATH_REPLACEMENT:
        logger.info(
            "Local file path mapping: %s -> %s",
            LOCAL_FILE_PATH_PREFIX,
            LOCAL_FILE_PATH_REPLACEMENT,
        )
    logger.info("Telebot API URL template: %s", apihelper.API_URL)
    threading.Thread(target=run_bot, daemon=True).start()
    logger.info("Starting file server on %s:%s", HOST, PORT)
    web.run(host=HOST, port=PORT)
