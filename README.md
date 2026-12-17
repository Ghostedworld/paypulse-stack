# PayPulse Stack — Multi-Container Infrastructure & Ops Automation

A containerized, multi-service transaction processing stack built around a Python Flask API, Node.js background worker, PostgreSQL, Redis, and an Nginx reverse proxy—with non-root container hardening, isolated Docker networks, health-gated startup, and automated Bash operations.

## Architecture

- **Nginx (`nginx`)**: Sole public entry point on port `8080`, forwarding `/api/` traffic to the Flask API.
- **API Service (`api`)**: Python Flask API served via **Gunicorn**, handles `/health` and `POST /tx`, writes transactions to PostgreSQL, and pushes jobs to a Redis queue.
- **Worker Service (`worker`)**: Node.js background processor reading from the Redis `tx_queue` and writing transaction receipts to `/data/receipts`.
- **PostgreSQL (`postgres:16-alpine`)**: Primary relational store (internal network only, no host port exposed).
- **Redis (`redis:7-alpine`)**: Message broker / queue between API and worker (internal network only, no host port exposed).

```text
Client ──▶ :8080 [Nginx (frontend)] ──▶ [Flask/Gunicorn API (frontend + backend)]
                                               │
                                    ┌──────────┴──────────┐
                                    ▼                     ▼
                            [PostgreSQL]               [Redis]
                             (backend)                 (backend)
                                                          │
                                                          ▼
                                                 [Node.js Worker]
                                                 (writes /data/receipts)
```

## Project Structure

```text
paypulse-stack/
├── api-service/          # Flask API (Gunicorn, non-root Dockerfile)
│   ├── app.py
│   ├── requirements.txt
│   └── Dockerfile
├── worker-service/       # Node.js queue worker (non-root Dockerfile)
│   ├── worker.js
│   ├── package.json
│   └── Dockerfile
├── nginx/                # Reverse proxy configuration
│   └── default.conf
├── legacy-scripts/       # Ops automation (deploy, backup, health check)
│   └── db_backup.sh
├── docker-compose.yml
├── TROUBLESHOOTING.md    # Issues encountered, root causes, and fixes
└── README.md
```

## Key Engineering Highlights

- **Non-Root Container Security**: Both `api-service` and `worker-service` run as non-root users (`appuser` / `node`) with pre-created, properly owned directories (`/var/log/paypulse` and `/data/receipts`) to prevent `EACCES` permission errors on mounted volumes.
- **Network Isolation**: `postgres`, `redis`, `api`, and `worker` expose no ports to the host machine. Traffic is segmented across `frontend` and `backend` Docker networks.
- **Resilient Startup Ordering**: Docker `healthcheck` directives paired with `depends_on: condition: service_healthy` prevent boot race conditions while PostgreSQL and Redis initialize.
- **Automated Operations (`deploy.sh`)**: Verifies `.env` exists before running, supports `--fresh` (`--no-cache`) builds, brings up the stack, polls `http://localhost:8080/api/health` for HTTP `200`, and runs `pg_dump` backups into `./backups/` with 7-day retention.

## Quick Start

1. **Clone the repository**
   ```bash
   git clone https://github.com/Ghostedworld/paypulse-stack.git
   cd paypulse-stack
   ```
2. **Configure environment variables**
   Create a `.env` file in the project root with your database credentials and service settings.
3. **Deploy the stack**
   ```bash
   ./deploy.sh
   # or rebuild from scratch without cache:
   ./deploy.sh --fresh
   ```
4. **Verify health**
   ```bash
   curl -fsS http://localhost:8080/api/health
   ```

## Operations & Testing

- **Test a transaction**:
  ```bash
  curl -X POST http://localhost:8080/api/tx \
    -H "Content-Type: application/json" \
    -d '{"user_id": "u_101", "amount": 2500}'
  ```
- **Troubleshooting Log**: See [TROUBLESHOOTING.md](./TROUBLESHOOTING.md) for real errors encountered during containerization, networking, and permissions setup—along with root causes and verified fixes.

## Planned Additions
- `legacy-scripts/health_check.sh`: Automated container and HTTP endpoint health verification script (Bash, `set -euo pipefail`, `grep -Fxq`).
- Log analysis & alerting script (`log_summary.py`) — *in progress*.
