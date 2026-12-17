import os
import json
import logging
from datetime import datetime
from flask import Flask, request, jsonify
import psycopg2
import redis

app = Flask(__name__)

# Trap 1: App crashes immediately if this directory isn't writable by the container user
os.makedirs("/var/log/paypulse", exist_ok=True)
logging.basicConfig(filename="/var/log/paypulse/api.log", level=logging.INFO)

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "paypulse")
DB_USER = os.getenv("DB_USER", "pp_admin")
DB_PASS = os.getenv("DB_PASS", "supersecret123")
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")

def get_db():
    return psycopg2.connect(host=DB_HOST, database=DB_NAME, user=DB_USER, password=DB_PASS)

r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)

@app.route("/health")
def health():
    try:
        conn = get_db()
        conn.close()
        r.ping()
        return jsonify({"status": "healthy", "timestamp": datetime.utcnow().isoformat()}), 200
    except Exception as e:
        return jsonify({"status": "degraded", "error": str(e)}), 500

@app.route("/tx", methods=["POST"])
def create_tx():
    data = request.get_json() or {}
    amount = data.get("amount")
    user_id = data.get("user_id")
    if not amount or not user_id:
        return jsonify({"error": "amount and user_id required"}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS transactions (id SERIAL PRIMARY KEY, user_id VARCHAR(50), amount NUMERIC, created_at TIMESTAMP DEFAULT NOW());")
    cur.execute("INSERT INTO transactions (user_id, amount) VALUES (%s, %s) RETURNING id;", (user_id, amount))
    tx_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()

    # Push job to Redis queue for the Node worker
    r.lpush("tx_queue", json.dumps({"tx_id": tx_id, "user_id": user_id, "amount": amount}))
    logging.info(f"Processed TX {tx_id} for {user_id}")
    return jsonify({"tx_id": tx_id, "status": "queued"}), 201

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
