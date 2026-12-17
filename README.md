Ticket #PP-402: Containerize & Automate the Ledger-Notify StackPriority: High | Environment: Linux / Docker / Compose / Bash1. The Architecture & CodebaseCreate a directory called paypulse-stack with the following structure. Notice the intentional developer "quirks"—do not rewrite the app logic unless necessary to make it container-safe; fix it through configuration, environment variables, and infrastructure.Plaintextpaypulse-stack/
├── api-service/          # Python Flask API (receives transactions)
│   ├── app.py
│   └── requirements.txt
├── worker-service/       # Node.js background processor (reads queue, writes reports)
│   ├── worker.js
│   └── package.json
├── legacy-scripts/       # Ops automation you must integrate
│   └── db_backup.sh
└── nginx/
    └── default.conf      # Reverse proxy config you need to write
api-service/requirements.txtPlaintextflask==3.0.3
psycopg2-binary==2.9.9
redis==5.0.8
gunicorn==22.0.0
api-service/app.py(Notice: The devs hardcoded localhost, assumed a local /var/log/paypulse folder exists, and didn't add a graceful DB retry loop if Postgres boots slowly).Pythonimport os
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
worker-service/package.jsonJSON{
  "name": "paypulse-worker",
  "version": "1.0.0",
  "main": "worker.js",
  "dependencies": {
    "redis": "^4.6.14"
  }
}
worker-service/worker.js(Notice: Writes receipts to a shared volume path /data/receipts and expects a WORKER_ID env var).JavaScriptconst fs = require('fs');
const path = require('path');
const { createClient } = require('redis');

const REDIS_URL = process.env.REDIS_URL || 'redis://localhost:6379';
const RECEIPT_DIR = process.env.RECEIPT_DIR || '/data/receipts';
const WORKER_ID = process.env.WORKER_ID || 'worker-default';

fs.mkdirSync(RECEIPT_DIR, { recursive: true });

async function start() {
  const client = createClient({ url: REDIS_URL });
  client.on('error', (err) => console.error(`[${WORKER_ID}] Redis Error:`, err));
  await client.connect();
  console.log(`[${WORKER_ID}] Connected to Redis. Waiting for transactions...`);

  while (true) {
    // Blocking pop from queue
    const item = await client.brPop('tx_queue', 0);
    const tx = JSON.parse(item.element);
    const receiptFile = path.join(RECEIPT_DIR, `receipt_${tx.tx_id}.txt`);
    const content = `PROCESSED BY: ${WORKER_ID}\nTX_ID: ${tx.tx_id}\nUSER: ${tx.user_id}\nAMOUNT: ${tx.amount}\nDATE: ${new Date().toISOString()}\n`;
    
    fs.writeFileSync(receiptFile, content);
    console.log(`[${WORKER_ID}] Generated ${receiptFile}`);
  }
}

start();
2. Your Deliverables (The Real-World DevOps Requirements)To close this ticket, you need to build the container infrastructure and automation around these apps so a single command brings everything up cleanly, securely, and resiliently:RequirementSpecific Engineering GoalReal-World "Struggle" to Solve1. Production DockerfilesWrite Dockerfiles for api-service (run via gunicorn, not python app.py) and worker-service.Run both containers as non-root users (appuser), and ensure /var/log/paypulse and /data/receipts don't throw EACCES: permission denied when mounted as volumes.2. Multi-Service ComposeWire together nginx, api, worker, postgres:16-alpine, and redis:7-alpine in docker-compose.yml.Boot race condition: If api or worker starts before Postgres/Redis are ready to accept TCP connections, they crash. Implement healthcheck directives and depends_on: condition: service_healthy.3. Network Isolation & ProxyPut nginx on port 8080 as the sole public entry point forwarding /api/ to the Flask container.postgres, redis, api, and worker must not expose ports to the host machine (ports: forbidden on backend services). Separate traffic using frontend and backend Docker networks.4. Ops Automation ScriptCreate a deploy.sh Bash script (and optional systemd unit) that automates deployment + DB backups.deploy.sh must: verify .env exists (fail if missing), build images without cache on --fresh, run docker compose up -d, wait until http://localhost:8080/api/health returns HTTP 200, and trigger a pg_dump backup inside the Postgres container saved to ./backups/ with retention (delete backups older than 7 days).
