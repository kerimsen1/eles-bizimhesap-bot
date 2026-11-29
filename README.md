# ELES Bizim Hesap Otomasyon

Telegram'dan gelen yazı/ses komutunu satış kaydına çevirip `bizimhesap.com` paneline otomatik işler.

## Lokal test (opsiyonel)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

## Hosting (önerilen: Docker)

Bu bot bir web uygulaması değil, **arka planda sürekli çalışan worker** olarak deploy edilir.

### 1) Sunucuya dosyaları koy

- VPS (Ubuntu) veya Docker destekli hosting (Render/Railway) kullan.
- Projeyi sunucuya gönder.

### 2) Ortam değişkenleri

`.env.example` içeriğini platformdaki Environment Variables alanına gir:

- `TELEGRAM_BOT_TOKEN`
- `OPENAI_API_KEY`
- `ALLOWED_CHAT_IDS` (opsiyonel)
- `BIZIMHESAP_URL`
- `BIZIMHESAP_EMAIL`
- `BIZIMHESAP_PASSWORD`
- `BIZIMHESAP_COMPANY_NAME`
- `HEADLESS=true`
- `CHROME_BINARY=/usr/bin/chromium`
- `CHROMEDRIVER_PATH=/usr/bin/chromedriver`

### 3) Docker ile çalıştır

```bash
docker build -t eles-bizimhesap-bot .
docker run -d --name eles-bot --restart unless-stopped --env-file .env eles-bizimhesap-bot
```

Log kontrol:

```bash
docker logs -f eles-bot
```

## Kullanım örneği

Telegram'a yaz veya sesli söyle:

- `2 adet toner, Ahmet Kaya'ya satış yapıldı, açıklama veresiye`

## Önemli not

`bizimhesap_client.py` içindeki satış form selector'ları örnek olabilir. Panelde input/button isimleri farklıysa güncellemek gerekir.
