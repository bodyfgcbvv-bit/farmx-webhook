import json
import os
from pathlib import Path
import requests
from flask import Flask, jsonify, request

app = Flask(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "-1006058276183")

DATA_DIR = Path("/tmp/farmx_state")
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = DATA_DIR / "state.json"
NUMBERS_FILE = Path(__file__).with_name("numbers_germany_fb02.json")


def _normalize_number(num):
    return str(num or "").replace(" ", "").strip()


def _load_pool():
    if not NUMBERS_FILE.exists():
        return []
    data = json.loads(NUMBERS_FILE.read_text(encoding="utf-8"))
    nums = data.get("numbers", []) if isinstance(data, dict) else []
    out = []
    seen = set()
    for n in nums:
        clean = _normalize_number(n)
        if clean and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def _load_state():
    pool = _load_pool()
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    else:
        state = {}

    state.setdefault("available", pool.copy())
    state.setdefault("assigned", {})       # number -> user_id
    state.setdefault("user_numbers", {})   # str(user_id) -> [numbers]
    state.setdefault("seen_messages", [])  # list of message_id
    state.setdefault("otps_by_num", {})    # number -> [last otps]

    known = set(_normalize_number(n) for n in state["available"]) | set(
        _normalize_number(n) for n in state["assigned"].keys()
    )
    for num in pool:
        if num not in known:
            state["available"].append(num)
    return state


def _save_state(state):
    state["seen_messages"] = state["seen_messages"][-2000:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _send_telegram(chat_id, text):
    if not BOT_TOKEN or not chat_id:
        return None
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    return requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=10)


@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/farmx-webhook", methods=["POST"])
def farmx_webhook():
    data = request.get_json(silent=True) or request.form.to_dict() or {"raw": request.get_data(as_text=True)}
    if not BOT_TOKEN:
        return jsonify({"error": "BOT_TOKEN is missing"}), 500

    state = _load_state()
    msg_id = str(data.get("message_id") or "") if isinstance(data, dict) else ""
    if msg_id and msg_id in state["seen_messages"]:
        return jsonify({"status": "duplicate_ignored"}), 200
    if msg_id:
        state["seen_messages"].append(msg_id)

    number = _normalize_number(data.get("number")) if isinstance(data, dict) else ""
    sender = str(data.get("sender") or "FarmX") if isinstance(data, dict) else "FarmX"
    code = str(data.get("code") or "") if isinstance(data, dict) else ""
    body_text = str(data.get("text") or "") if isinstance(data, dict) else ""

    # الحفاظ على إرسال البيانات للقناة القديمة + تنسيق أوضح عند وجود OTP
    if isinstance(data, dict) and (number or code or body_text):
        text = (
            f"FarmX Webhook\n"
            f"الرقم: {number or 'غير محدد'}\n"
            f"المرسل: {sender}\n"
            f"الكود: {code or '-'}\n"
            f"النص: {body_text}\n"
            f"Data: {data}"
        )
    else:
        text = f"FarmX Webhook\n{data}"

    resp = _send_telegram(CHAT_ID, text)
    telegram_status = resp.status_code if resp is not None else 500

    # إرسال الكود للمستخدم المخصص له الرقم إن وُجد
    owner_id = state["assigned"].get(number)
    if owner_id:
        _send_telegram(owner_id, text)

    if number:
        state["otps_by_num"].setdefault(number, []).append(
            {"code": code, "sender": sender, "text": body_text, "message_id": msg_id}
        )
        state["otps_by_num"][number] = state["otps_by_num"][number][-20:]

    _save_state(state)
    return jsonify({"telegram_status": telegram_status}), 200


@app.route("/telegram-bot", methods=["POST"])
def telegram_bot():
    update = request.get_json(silent=True) or {}
    msg = update.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    user_id = (msg.get("from") or {}).get("id")
    raw_text = (msg.get("text") or "").strip()
    cmd = raw_text.split()[0] if raw_text else ""

    if not chat_id or not user_id or not BOT_TOKEN:
        return jsonify({"ok": True}), 200

    state = _load_state()
    uid_str = str(user_id)

    if cmd == "/start":
        _send_telegram(
            chat_id,
            "أهلاً بك 👋\n"
            "/get_number — سحب رقم Germany FB 02\n"
            "/my_numbers — عرض أرقامك النشطة\n"
            "/release — تحرير أرقامك الحالية",
        )
    elif cmd == "/get_number":
        user_nums = state["user_numbers"].get(uid_str, [])
        if len(user_nums) >= 3:
            _send_telegram(chat_id, "لديك بالفعل 3 أرقام نشطة. استخدم /release لتحريرها أولاً.")
        elif not state["available"]:
            _send_telegram(chat_id, "لا توجد أرقام متاحة حالياً في المخزون.")
        else:
            num = state["available"].pop(0)
            state["assigned"][num] = user_id
            state["user_numbers"].setdefault(uid_str, []).append(num)
            _save_state(state)
            _send_telegram(chat_id, f"✅ تم إسناد الرقم لك:\n{num} (Germany FB 02)")
    elif cmd == "/my_numbers":
        nums = state["user_numbers"].get(uid_str, [])
        if not nums:
            _send_telegram(chat_id, "لا تملك أرقاماً نشطة حالياً.")
        else:
            _send_telegram(chat_id, "📱 أرقامك:\n" + "\n".join(f"• {n}" for n in nums))
    elif cmd == "/release":
        nums = state["user_numbers"].pop(uid_str, [])
        for n in nums:
            state["assigned"].pop(n, None)
            if n not in state["available"]:
                state["available"].append(n)
        _save_state(state)
        _send_telegram(chat_id, f"♻️ تم تحرير {len(nums)} رقم.")

    return jsonify({"ok": True}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
