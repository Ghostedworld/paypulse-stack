#!/bin/bash

set -euo pipefail

HEALTH_URL="${1:-http://localhost:8080/api/health}"
REQUIRED_SERVICES=("nginx" "api" "postgres" "redis")

echo "[INFO] Starting paypulse health check against ${HEALTH_URL}"
RUNNING_CONTAINERS=$(docker ps --format '{{.Names}}')

for service in "${REQUIRED_SERVICES[@]}"; do
	
	if ! echo "$RUNNING_CONTAINERS" | grep -Fxq "paypulse-stack-${service}-1" ; then
		echo "[ERROR] ${service} is not running"
		exit 1
	fi
done

if ! curl -fsS "$HEALTH_URL" --max-time 5 > /dev/null; then
	echo "Not Healthy"
	exit 1
else
	echo "Ok"
fi

echo "[OK] All PayPulse checks passed."
exit 0
