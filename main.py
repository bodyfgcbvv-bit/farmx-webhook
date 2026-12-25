import os
from flask import Flask, request, jsonify
import requests

app = Flask(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "-1006058276183")


@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/farmx-webhook", methods=["POST"])
def farmx_webhook():
    data = request.get_json(silent=True) or request.form.to_dict() or {"raw": request.get_data(as_text=True)}
    if not BOT_TOKEN:
        return jsonify({"error": "BOT_TOKEN is missing"}), 500

    text = f"FarmX Webhook:\n{data}"
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    resp = requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=10)
    return jsonify({"telegram_status": resp.status_code}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
