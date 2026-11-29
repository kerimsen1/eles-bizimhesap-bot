from __future__ import annotations

import asyncio
import logging
import os
from tempfile import NamedTemporaryFile

from dotenv import load_dotenv
from openai import OpenAI
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from bizimhesap_api_client import (
    ApiSalePayload,
    BizimHesapApiClient,
    BizimHesapApiConfig,
)
from bizimhesap_client import BizimHesapClient, BizimHesapConfig, SalePayload
from command_parser import SaleCommandParser


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ALLOWED_CHAT_IDS = {
    int(x.strip()) for x in os.getenv("ALLOWED_CHAT_IDS", "").split(",") if x.strip()
}

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_TRANSCRIBE_MODEL = os.getenv("OPENAI_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe")

BIZIMHESAP_URL = os.getenv("BIZIMHESAP_URL", "https://uygulama.bizimhesap.com/bhlogin")
BIZIMHESAP_EMAIL = os.getenv("BIZIMHESAP_EMAIL", "")
BIZIMHESAP_PASSWORD = os.getenv("BIZIMHESAP_PASSWORD", "")
BIZIMHESAP_COMPANY_NAME = os.getenv("BIZIMHESAP_COMPANY_NAME", "for elektrik")
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"

BIZIMHESAP_API_BASE_URL = os.getenv("BIZIMHESAP_API_BASE_URL", "https://bizimhesap.com")
BIZIMHESAP_API_KEY = os.getenv("BIZIMHESAP_API_KEY", "BZMHB2B724018943908D0B82491F203F")
BIZIMHESAP_API_TOKEN = os.getenv("BIZIMHESAP_API_TOKEN", "")
BIZIMHESAP_FIRM_ID = os.getenv("BIZIMHESAP_FIRM_ID", "")

if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN gerekli.")

openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
parser = SaleCommandParser(client=openai_client, model=OPENAI_MODEL)
bizimhesap = BizimHesapClient(
    BizimHesapConfig(
        url=BIZIMHESAP_URL,
        email=BIZIMHESAP_EMAIL,
        password=BIZIMHESAP_PASSWORD,
        company_name=BIZIMHESAP_COMPANY_NAME,
        headless=HEADLESS,
    )
)
bizimhesap_api = (
    BizimHesapApiClient(
        BizimHesapApiConfig(
            base_url=BIZIMHESAP_API_BASE_URL,
            key=BIZIMHESAP_API_KEY,
            token=BIZIMHESAP_API_TOKEN,
            firm_id=BIZIMHESAP_FIRM_ID,
        )
    )
    if BIZIMHESAP_API_TOKEN and BIZIMHESAP_FIRM_ID
    else None
)
sale_lock = asyncio.Lock()


def is_allowed(chat_id: int) -> bool:
    if not ALLOWED_CHAT_IDS:
        return True
    return chat_id in ALLOWED_CHAT_IDS


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat:
        return
    if not is_allowed(update.effective_chat.id):
        return
    await update.message.reply_text(
        "Hazırım. Yazı veya sesle satış komutu ver.\n"
        "Örnek: '2 adet A4 Kağıt, Ali Yılmaz'a satış yap, açıklama peşin ödeme.'"
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message or not update.message.text:
        return
    if not is_allowed(update.effective_chat.id):
        return
    await _process_command_text(update, update.message.text)


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message or not update.message.voice:
        return
    if not is_allowed(update.effective_chat.id):
        return

    if not openai_client:
        await update.message.reply_text(
            "Sesli komut için OpenAI API anahtarı gerekli. "
            "Şimdilik yazılı komutla devam edebilirsin."
        )
        return

    await update.message.reply_text("Ses alındı, yazıya çeviriyorum...")
    voice = await update.message.voice.get_file()

    with NamedTemporaryFile(suffix=".ogg", delete=True) as tmp:
        await voice.download_to_drive(tmp.name)
        with open(tmp.name, "rb") as f:
            transcript = openai_client.audio.transcriptions.create(
                model=OPENAI_TRANSCRIBE_MODEL,
                file=f,
            )

    text = transcript.text.strip()
    await update.message.reply_text(f"Çözülen metin: {text}")
    await _process_command_text(update, text)


async def _process_command_text(update: Update, text: str) -> None:
    message = update.message
    if not message:
        return
    if sale_lock.locked():
        await message.reply_text("Önceki satış işlemi devam ediyor, lütfen birkaç saniye bekle.")
        return

    async with sale_lock:
        try:
            parsed = parser.parse(text)
            if not parsed:
                await message.reply_text("Satış komutu net anlaşılmadı. Lütfen tekrar dene.")
                return

            payload = SalePayload(
                customer_name=parsed.customer_name,
                product_name=parsed.product_name,
                quantity=parsed.quantity,
                note=parsed.note,
            )

            if bizimhesap_api:
                try:
                    await asyncio.to_thread(
                        bizimhesap_api.create_sale,
                        ApiSalePayload(
                            customer_name=parsed.customer_name,
                            product_query=parsed.product_name,
                            quantity=parsed.quantity,
                            note=parsed.note,
                        ),
                    )
                except Exception as api_exc:
                    # API Key/Token yetkisizse panel otomasyonuna geri düş.
                    msg = str(api_exc).lower()
                    if "kimlik doğrulama hatası (401)" in msg or "api hata 401" in msg:
                        await message.reply_text(
                            "API yetkisi reddedildi (401), panel moduyla satış deneniyor..."
                        )
                        await asyncio.wait_for(
                            asyncio.to_thread(bizimhesap.create_sale, payload), timeout=120
                        )
                    else:
                        raise
            else:
                await asyncio.wait_for(
                    asyncio.to_thread(bizimhesap.create_sale, payload), timeout=120
                )

            await message.reply_text(
                f"Satış işlendi:\n"
                f"- Müşteri: {parsed.customer_name}\n"
                f"- Ürün: {parsed.product_name}\n"
                f"- Adet: {parsed.quantity}\n"
                f"- Açıklama: {parsed.note}"
            )
        except asyncio.TimeoutError:
            await message.reply_text(
                "Panel otomasyonu zaman aşımına uğradı (120sn). "
                "Panelde oturum/firma seçimi veya ekran yapısı kontrol edilmeli."
            )
        except Exception as exc:
            logger.exception("Komut işleme hatası")
            txt = str(exc)
            if "insufficient_quota" in txt or "credit_balance_exhausted" in txt:
                await message.reply_text(
                    "OpenAI kredisi bitti, bu yüzden AI çözümleme yapılamadı. "
                    "Yazılı komutları basit formatta dene: "
                    "'2 adet URUN KODU MUSTERIYE çıkış yap'."
                )
                return
            await message.reply_text(f"Hata oluştu: {exc}")


def main() -> None:
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.run_polling()


if __name__ == "__main__":
    main()
