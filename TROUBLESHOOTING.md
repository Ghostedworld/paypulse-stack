# Troubleshooting Log — PayPulse Stack

A record of real bugs, configuration traps, and runtime errors encountered while containerizing and automating `paypulse-stack`, along with root causes, fixes, and verification steps.

---

## 1. TLS Protocol Error on Health Endpoint (`curl: (35)`)

- **Symptom / Error:**
  Running `curl -fsS http://localhost:8080/api/health` inside `health_check.sh` failed with:
  ```text
  curl: (35) TLS connect error: error:0A00010B:SSL routines::wrong version number
  Not Healthy
  ```
- **Root Cause:**
  TLS/SSL negotiation was attempted against a plain HTTP listener (or misconfigured protocol/proxy routing on port `8080`), causing OpenSSL to reject the non-TLS handshake.
- **Fix:**
  Aligned the health check URL and Nginx reverse-proxy configuration to serve and query plain HTTP on `http://localhost:8080/api/health` for local stack testing.
- **Verification:**
  ```bash
  curl -fsS --max-time 5 http://localhost:8080/api/health
  ```
  Returned HTTP `200` and passed the `health_check.sh` endpoint check.

---

## 2. `health_check.sh` False Failures, Syntax Errors & Unchecked Services

- **Symptom / Error:**
  - Bash syntax error: `syntax error: unexpected end of file from 'if' command` during script development.
  - Script exited with status `1` (`Not Healthy` / early exit) even when `curl` succeeded.
  - `HEALTH_URL` parameter (`$1`) was ignored because `curl` used a hardcoded URL.
  - `REQUIRED_SERVICES` was defined as an array, but only the first element was expanded when iterating with `${REQUIRED_SERVICES}`, and stopped containers were not caught.
- **Root Cause:**
  - Missing `fi` closing tag on a conditional block.
  - `exit 1` left inside the `else` (success) branch of the `curl` check, making `exit 0` unreachable.
  - Missing `[@]` and quotes in the `for` loop (`"${REQUIRED_SERVICES[@]}"`).
  - No exact-line check verifying each expected container name appeared in `docker ps`.
- **Fix:**
  - Closed all `if` blocks properly and removed `exit 1` from the success branch.
  - Passed `"$HEALTH_URL"` with `--max-time 5` to `curl -fsS`.
  - Iterated over `"${REQUIRED_SERVICES[@]}"` and validated exact container names with:
    ```bash
    if ! echo "$RUNNING_CONTAINERS" | grep -Fxq "paypulse-stack-${service}-1"; then
        echo "[ERROR] ${service} is not running"
        exit 1
    fi
    ```
- **Verification:**
  - **Failure path:** Stopped Redis (`docker stop paypulse-stack-redis-1`) and ran `./health_check.sh` — script printed `[ERROR] redis is not running` and exited non-zero.
  - **Happy path:** Restarted Redis and re-ran `./health_check.sh` — script printed `[OK] All PayPulse checks passed.` and exited `0`.

---

## 3. Script Path Drift During Debugging

- **Symptom / Error:**
  Edits saved in Vim did not match the behavior seen when running `./../legacy-scripts/health_check.sh`.
- **Root Cause:**
  Editing one copy of `health_check.sh` while executing a different path (`~/paypulse-stack/api-service` vs `~/paypulse-stack/legacy-scripts`).
- **Fix:**
  Moved into `~/paypulse-stack/legacy-scripts/` before running `./health_check.sh` to ensure the executed file matched the edited file.
- **Verification:**
  ```bash
  cd ~/paypulse-stack/legacy-scripts && ./health_check.sh
  ```

---

## 4. Non-Root Container Volume Permissions (`EACCES`)

- **Symptom / Error:**
  Containers running as non-root users (`appuser` / `node`) failed to write to `/var/log/paypulse` (API) and `/data/receipts` (Worker) when mounted as volumes.
- **Root Cause:**
  Docker creates missing mount directories owned by `root`, which blocks write access for non-root runtime users.
- **Fix:**
  Pre-created target directories in the Dockerfiles and set explicit ownership (`chown` / `--chown`) to match the non-root runtime user before switching users.
- **Verification:**
  Confirmed `api` and `worker` boot cleanly without `EACCES: permission denied` and successfully write logs and receipt files.

---

## 5. Service Startup Race Conditions

- **Symptom / Error:**
  `api` and `worker` crashed on boot when started concurrently with PostgreSQL and Redis.
- **Root Cause:**
  Docker's default `depends_on` only waits for container start, not for PostgreSQL or Redis to accept TCP connections.
- **Fix:**
  Added Docker `healthcheck` definitions for PostgreSQL and Redis and updated `depends_on` to use `condition: service_healthy`.
- **Verification:**
  Ran `docker compose up -d` and confirmed `postgres` and `redis` reach `(healthy)` before `api` and `worker` start.
