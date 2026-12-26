from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler
import html
import json
import os
import re
import urllib.request

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHANNEL_CHAT_ID = os.getenv("CHAT_ID", "@kayasnabdullah").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/kayasnabdullah").strip()
BOT_URL = os.getenv("BOT_URL", "https://t.me/kayanabdullah107i_k_8_bot").strip()
TIKTOK_URL = os.getenv("TIKTOK_URL", "https://www.tiktok.com/@7i_k_4").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()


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


def post_telegram(method: str, payload: dict) -> None:
    if not BOT_TOKEN:
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except Exception:
        if "reply_markup" in payload:
            fallback_rows = []
            for row in payload["reply_markup"].get("inline_keyboard", []):
                new_row = []
                for btn in row:
                    b = {"text": btn["text"]}
                    if "url" in btn:
                        b["url"] = btn["url"]
                    elif "copy_text" in btn:
                        b["callback_data"] = f"otp:{btn['copy_text']['text'][:32]}"
                    new_row.append(b)
                fallback_rows.append(new_row)
            fallback_payload = dict(payload)
            fallback_payload["reply_markup"] = {"inline_keyboard": fallback_rows}
            req2 = urllib.request.Request(
                url,
                data=json.dumps(fallback_payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req2, timeout=10) as resp2:
                    resp2.read()
            except Exception:
                pass


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, obj: dict) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send_json(200, {"status": "ok"})

    def do_POST(self):
        if self.path != "/farmx-webhook":
            self._send_json(404, {"ok": False, "error": "not_found"})
            return

        if WEBHOOK_SECRET:
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {WEBHOOK_SECRET}":
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return

        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = {}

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
            post_telegram(
                "sendMessage",
                {
                    "chat_id": CHANNEL_CHAT_ID,
                    "text": card,
                    "parse_mode": "HTML",
                    "reply_markup": channel_otp_keyboard(code),
                },
            )

        self._send_json(200, {"ok": True})
