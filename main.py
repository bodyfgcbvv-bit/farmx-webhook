from datetime import datetime, timezone, timedelta
import html
import os
import re
from fastapi import FastAPI, Request
import requests

app = FastAPI()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHANNEL_CHAT_ID = os.getenv("CHAT_ID", "@kayasnabdullah").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/kayasnabdullah").strip()
BOT_URL = os.getenv("BOT_URL", "https://t.me/kayanabdullah107i_k_8_bot").strip()
TIKTOK_URL = os.getenv("TIKTOK_URL", "https://www.tiktok.com/@7i_k_4").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()

API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


def now_cairo_str() -> str:
    cairo_tz = timezone(timedelta(hours=2))
    return datetime.now(cairo_tz).strftime("%Y-%m-%d %I:%M %p")


def mask_phone_first3_last1(num: str) -> str:
    clean = re.sub(r"\s+", "", str(num or "")).strip()
    if not clean:
        return "غير محدد"
    has_plus = clean.startswith("+")
    digits = re.sub(r"\D", "", clean)
    if len(digits) <= 4:
        return clean
    masked = f"{digits[:3]}...{digits[-1]}"
    return f"+{masked}" if has_plus else masked


def extract_code(raw_code: str, text: str) -> str:
    c = str(raw_code or "").strip()
    if c:
        return c
    m = re.search(r"\b\d{4,8}\b", str(text or ""))
    return m.group(0) if m else ""


def clean_preview(text: str) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return (t[:140].rstrip() + "...") if len(t) > 140 else t


def channel_otp_keyboard(code: str) -> dict:
    rows = []
    if code:
        rows.append([{"text": f"🔑 {code}", "copy_text": {"text": code}, "style": "primary"}])
    rows.append([
        {"text": "📣 Main Channel", "url": CHANNEL_URL, "style": "danger"},
        {"text": "🤖 Number Bot", "url": BOT_URL, "style": "success"},
    ])
    rows.append([{"text": "🎬 متابعة تيك توك", "url": TIKTOK_URL, "style": "success"}])
    return {"inline_keyboard": rows}


def send_telegram_message(chat_id: str, text: str, reply_markup: dict | None = None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    r = requests.post(f"{API_URL}/sendMessage", json=payload, timeout=10)
    if r.ok:
        return r.json()
    # Fallback without style/copy_text if older client rejects it
    if reply_markup:
        fallback_rows = []
        for row in reply_markup.get("inline_keyboard", []):
            new_row = []
            for btn in row:
                b = {"text": btn["text"]}
                if "url" in btn:
                    b["url"] = btn["url"]
                elif "copy_text" in btn:
                    b["callback_data"] = f"otp:{btn['copy_text']['text'][:32]}"
                new_row.append(b)
            fallback_rows.append(new_row)
        payload["reply_markup"] = {"inline_keyboard": fallback_rows}
        r = requests.post(f"{API_URL}/sendMessage", json=payload, timeout=10)
    return r.json() if r.content else {}


@app.get("/")
def health():
    return {"status": "ok"}


@app.post("/farmx-webhook")
async def farmx_webhook(request: Request):
    if WEBHOOK_SECRET:
        auth = request.headers.get("Authorization", "")
        if auth != f"Bearer {WEBHOOK_SECRET}":
            return {"ok": False, "error": "unauthorized"}

    data = await request.json()
    number = str(data.get("number") or "")
    sender = str(data.get("sender") or "FarmX")
    text = str(data.get("text") or data.get("message") or "")
    code = extract_code(data.get("code"), text)
    digits_len = len(re.sub(r"\D", "", code)) if code else 0

    masked_num = mask_phone_first3_last1(number)
    now_str = now_cairo_str()
    code_display = code if code else "-"
    code_type = f"{digits_len}-Digit" if digits_len else "SMS"

    card = (
        "✨ <b>OTP Received</b> ✨\n"
        f"⏰ <b>Time:</b> <code>{now_str}</code>\n"
        f"📞 <b>Number:</b> <code>{html.escape(masked_num)}</code>\n"
        f"⚙️ <b>Service:</b> <b>{html.escape(sender)}</b>\n"
        f"📌 <b>Code Type:</b> <b>{code_type}</b>\n"
        f"🗣️ <b>Language:</b> <b>English</b>\n"
        f"🔑 <b>OTP Code:</b> <code>{html.escape(code_display)}</code>\n"
        f"<blockquote>{html.escape(clean_preview(text))}</blockquote>"
    )

    if BOT_TOKEN and CHANNEL_CHAT_ID:
        send_telegram_message(CHANNEL_CHAT_ID, card, channel_otp_keyboard(code))

    return {"ok": True}
