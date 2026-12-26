from http.server import BaseHTTPRequestHandler
import html
import json
import os
import re
import requests

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
FARMX_WEBHOOK_AUTH = os.environ.get("FARMX_WEBHOOK_AUTH", "").strip()
ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID", "8077349547").strip()
CHANNEL_CHAT_ID = os.environ.get("CHANNEL_CHAT_ID", "-1006058276183").strip()

UPSTASH_REDIS_REST_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
UPSTASH_REDIS_REST_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "").strip()
OTP_REWARD = float(os.environ.get("OTP_REWARD", "0.004"))


def normalize_phone(num: str) -> str:
    return re.sub(r"\s+", "", str(num or "")).strip()


def redis_cmd(cmd: list):
    if not UPSTASH_REDIS_REST_URL or not UPSTASH_REDIS_REST_TOKEN:
        return None
    try:
        r = requests.post(
            UPSTASH_REDIS_REST_URL,
            headers={"Authorization": f"Bearer {UPSTASH_REDIS_REST_TOKEN}"},
            json=cmd,
            timeout=2.5,
        )
        return r.json().get("result") if r.ok else None
    except Exception:
        return None


def send_tg(chat_id: str, text: str, code: str = ""):
    if not BOT_TOKEN or not chat_id:
        return
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if code:
        payload["reply_markup"] = {
            "inline_keyboard": [
                [{"text": f"🔑 {code}", "copy_text": {"text": code}}]
            ]
        }
    try:
        res = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json=payload,
            timeout=3,
        )
        if not res.ok and code:
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": f"🔑 {code}", "callback_data": f"otp:{code[:20]}"}]]
            }
            requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json=payload,
                timeout=3,
            )
    except Exception:
        pass


class handler(BaseHTTPRequestHandler):
    def _reply(self, status: int, body: dict):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        return self._reply(200, {"ok": True, "service": "farmx-webhook"})

    def do_POST(self):
        if FARMX_WEBHOOK_AUTH:
            auth = (self.headers.get("Authorization") or "").strip()
            if auth != FARMX_WEBHOOK_AUTH:
                return self._reply(401, {"ok": False, "error": "unauthorized"})

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self._reply(400, {"ok": False, "error": "invalid json"})

        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        number = normalize_phone(
            data.get("number") or data.get("destination_number") or data.get("phone") or ""
        )
        sender = str(data.get("sender") or data.get("service") or "Facebook").strip()
        text = str(data.get("text") or data.get("message") or "").strip()
        code = str(data.get("code") or data.get("verification_code") or "").strip()
        msg_id = str(data.get("message_id") or "").strip()

        if not code and text:
            m = re.search(r"\b(\d{4,8})\b", text)
            code = m.group(1) if m else ""

        if not number or not code:
            return self._reply(400, {"ok": False, "error": "missing number or code"})

        if msg_id and UPSTASH_REDIS_REST_URL:
            is_new = redis_cmd(["SET", f"fx:msg:{msg_id}", "1", "NX", "EX", 172800])
            if is_new is None:
                return self._reply(200, {"ok": True, "duplicate": True})

        owner_id = redis_cmd(["GET", f"fb02:assigned:{number}"]) if UPSTASH_REDIS_REST_URL else None
        card = (
            "✨ <b>OTP Received</b> ✨\n"
            f"📞 <b>Number:</b> <code>{html.escape(number)}</code>\n"
            f"⚙️ <b>Service:</b> <b>{html.escape(sender)}</b>\n"
            f"🔑 <b>OTP Code:</b> <code>{html.escape(code)}</code>\n"
            f"<blockquote>{html.escape(text[:180])}</blockquote>"
        )

        if owner_id:
            redis_cmd(["INCRBYFLOAT", f"bal:{owner_id}", OTP_REWARD])
            redis_cmd(["INCR", f"otp_cnt:{owner_id}"])
            send_tg(str(owner_id), card, code)
        elif ADMIN_CHAT_ID:
            send_tg(ADMIN_CHAT_ID, card, code)

        return self._reply(200, {"ok": True})
