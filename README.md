# 📦 Telegram File Bot

A simple yet powerful Telegram bot that allows users to upload files (photos, videos, audio, documents), stores them securely on your server, and generates direct download links.

This project turns Telegram into a file ingestion layer and your server into a lightweight file hosting system.

---

## 🚀 Features

- 📤 Upload files via Telegram (any type)
- 🔗 Instant direct download links
- 🗂 File storage with metadata tracking
- 👤 User-based file management
- 📊 Admin panel with analytics
- 🚫 Block / unblock users
- ⚡ Progress tracking during uploads/downloads
- 🧠 Supports very large files (GB scale with Local Bot API)
- 🌐 Ready for production (Nginx + systemd)

---

## ⚙️ Installation

```bash
git clone https://github.com/arvinlp/telegram-file-bot
cd telegram-file-bot

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
```

---

## 🔧 Environment Variables

```env
BOT_TOKEN=your_bot_token_from_botfather
PUBLIC_BASE_URL=https://domain.com
PORT=8080

MAX_FILE_MB=5120

ADMIN_USERNAME=admin
ADMIN_PASSWORD=strong_password
```

---

## ▶️ Run

```bash
python app.py
```

---

## 🧑‍💻 Admin Panel Features

- View all uploaded files
- Filter files by user
- Download or delete files
- View storage usage per user
- Manage user list
- Block/unblock users

---

## 📦 Large File Support

Use Local Bot API Server for multi-GB files.

---

## 🌐 Nginx Setup

```nginx
server {
    listen 80;
    server_name domain.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
    }
}
```

---

## 💡 Idea

Telegram becomes a file ingestion gateway, server becomes lightweight storage/CDN.
