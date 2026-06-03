# ربات تلگرام ذخیره فایل و ساخت لینک دانلود

این پروژه یک ربات تلگرام ساده است که فایل، عکس، ویدئو و صدا را از کاربر می‌گیرد، روی سرور ذخیره می‌کند و لینک دانلود مستقیم می‌دهد.

## نصب روی سرور

```bash
cd telegram-file-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

فایل `.env` را ویرایش کنید:

```env
BOT_TOKEN=توکن_ربات_از_BotFather
PUBLIC_BASE_URL=https://domain.com
PORT=8080
MAX_FILE_MB=5120
ADMIN_USERNAME=admin
ADMIN_PASSWORD=یک_رمز_قوی
```

`MAX_FILE_MB=5120` یعنی حداکثر ۵ گیگابایت. اگر می‌خواهید از سمت کد محدودیتی نباشد، مقدار را `0` بگذارید.

## اجرا

```bash
python app.py
```

بعد از اجرا، سرور فایل روی پورت `8080` بالا می‌آید و ربات هم با polling پیام‌ها را دریافت می‌کند.

برای تست سلامت:

```bash
curl http://localhost:8080/health
```

## پنل مدیریت

پنل مدیریت از مسیر زیر در دسترس است:

```text
https://domain.com/admin
```

یا روی سرور:

```text
http://SERVER_IP:8080/admin
```

نام کاربری و رمز عبور از `.env` خوانده می‌شود:

```env
ADMIN_USERNAME=admin
ADMIN_PASSWORD=یک_رمز_قوی
```

در پنل مدیریت می‌توانید:

- لیست فایل‌های ذخیره‌شده را ببینید.
- حجم، زمان آپلود، شناسه فایل و کاربر ارسال‌کننده را ببینید.
- فایل‌ها را بر اساس کاربر فیلتر کنید.
- فایل را دانلود یا باز کنید.
- فایل را از سرور حذف کنید.
- لیست کاربران را از مسیر `/admin/users` ببینید.
- تعداد فایل‌ها و مجموع حجم مصرفی هر کاربر را ببینید.
- کاربران را مسدود یا آزاد کنید.

اگر `ADMIN_PASSWORD` خالی باشد، پنل مدیریت غیرفعال می‌شود.

اطلاعات کاربران در فایل زیر ذخیره می‌شود:

```text
storage/users.json
```

برای هر فایل هم یک `metadata.json` کنار همان فایل ذخیره می‌شود تا مشخص باشد چه کاربری آن را فرستاده است.

وقتی کاربری مسدود شود، ربات دیگر فایل‌های جدید او را ذخیره نمی‌کند.

## فایل‌های بزرگ‌تر از ۲۰ مگابایت

Bot API ابری تلگرام برای دانلود فایل محدودیت دارد و برای فایل‌های بزرگ مثل `500 MB` یا `5 GB` کافی نیست. طبق مستندات رسمی تلگرام، برای دانلود فایل بدون محدودیت باید `Local Bot API Server` را روی سرور خودتان اجرا کنید.

بعد از اجرای Local Bot API Server، این دو مقدار را در `.env` تغییر دهید:

```env
BOT_API_BASE_URL=http://127.0.0.1:8081
BOT_API_FILE_BASE_URL=http://127.0.0.1:8081
BOT_API_CONNECT_TIMEOUT=30
BOT_API_READ_TIMEOUT=600
MAX_FILE_MB=5120
```

در حالت local، `getFile` معمولا مسیر واقعی فایل را روی دیسک برمی‌گرداند و برنامه فایل را chunk به chunk داخل `storage` کپی می‌کند. اگر ربات و Local Bot API Server داخل دو کانتینر جدا هستند، باید مسیر فایل‌های Bot API Server بین هر دو کانتینر mount/shared باشد.

اگر خطایی شبیه این گرفتید:

```text
404 Client Error ... /file/botTOKEN//var/lib/telegram-bot-api/...
```

یعنی Local Bot API مسیر محلی فایل را داده، اما برنامه ربات به آن مسیر دسترسی ندارد. باید volume مربوط به Local Bot API را برای ربات هم با همان مسیر mount کنید. مثلا اگر Local Bot API فایل‌ها را داخل `/var/lib/telegram-bot-api` نگه می‌دارد، ربات هم باید همین مسیر را ببیند.

اگر مسیر داخل کانتینر با مسیر host فرق دارد، لازم نیست bind mount بسازید؛ می‌توانید مسیر را برای ربات ترجمه کنید. مثلا اگر Local Bot API داخل کانتینر مسیر زیر را برمی‌گرداند:

```text
/var/lib/telegram-bot-api/...
```

ولی فایل‌ها روی host اینجا هستند:

```text
/opt/telegram-bot-api-data/...
```

در `.env` ربات بگذارید:

```env
LOCAL_FILE_PATH_PREFIX=/var/lib/telegram-bot-api
LOCAL_FILE_PATH_REPLACEMENT=/opt/telegram-bot-api-data
```

بعد ربات را ری‌استارت کنید.

اگر برای فایل‌های بزرگ خطای timeout گرفتید، مقدار `BOT_API_READ_TIMEOUT` را بیشتر کنید. برای فایل‌های چند گیگابایتی می‌توانید مثلا `1800` بگذارید:

```env
BOT_API_READ_TIMEOUT=1800
```

ربات هنگام ذخیره فایل، درصد پیشرفت را داخل همان پیام تلگرام نشان می‌دهد. فاصله آپدیت‌ها با این دو مقدار قابل تنظیم است:

```env
PROGRESS_UPDATE_SECONDS=3
PROGRESS_UPDATE_PERCENT=5
```

یعنی هر ۳ ثانیه یا هر ۵ درصد، هرکدام زودتر برسد، پیام وضعیت آپدیت می‌شود.

نمونه اجرای Local Bot API Server با Docker:

```bash
docker run -d \
  --name telegram-bot-api \
  -p 127.0.0.1:8081:8081 \
  -v telegram-bot-api-data:/var/lib/telegram-bot-api \
  -e TELEGRAM_API_ID=YOUR_API_ID \
  -e TELEGRAM_API_HASH=YOUR_API_HASH \
  -e TELEGRAM_LOCAL=1 \
  aiogram/telegram-bot-api:latest
```

`api_id` و `api_hash` را باید از حساب تلگرام خودتان در `my.telegram.org` بگیرید.

نکته: امکان دریافت فایل ۵ گیگابایتی به محدودیت خود حساب/کلاینت تلگرام و نوع فایل ارسالی هم وابسته است. این کد از سمت سرور آماده فایل‌های بزرگ است، اما اگر تلگرام اجازه ارسال آن حجم را ندهد، ربات هم نمی‌تواند آن را دریافت کند.

## تنظیم دامنه

اگر دامنه دارید، بهتر است با Nginx درخواست‌ها را به پورت `8080` پاس بدهید:

```nginx
server {
    listen 80;
    server_name domain.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

بعد با Certbot برای دامنه SSL بگیرید و مقدار `PUBLIC_BASE_URL` را به شکل `https://domain.com` بگذارید.

## اجرای دائمی با systemd

مسیرها را مطابق سرور خودتان عوض کنید:

```ini
[Unit]
Description=Telegram File Bot
After=network.target

[Service]
WorkingDirectory=/opt/telegram-file-bot
ExecStart=/opt/telegram-file-bot/.venv/bin/python /opt/telegram-file-bot/app.py
Restart=always
User=www-data

[Install]
WantedBy=multi-user.target
```

سپس:

```bash
sudo systemctl daemon-reload
sudo systemctl enable telegram-file-bot
sudo systemctl start telegram-file-bot
```

## نکته‌های مهم

- فایل‌ها داخل پوشه `storage` ذخیره می‌شوند.
- لینک‌ها شامل یک شناسه تصادفی هستند، ولی هر کسی لینک را داشته باشد می‌تواند فایل را دانلود کند.
- اگر فایل‌های خصوصی یا حساس هستند، باید احراز هویت یا تاریخ انقضا به لینک‌ها اضافه شود.
- محدودیت پیش‌فرض حجم فایل `5120 MB` است و با `MAX_FILE_MB` تغییر می‌کند.
- برای فایل‌های بزرگ، فضای دیسک کافی و reverse proxy با timeout مناسب لازم است.
