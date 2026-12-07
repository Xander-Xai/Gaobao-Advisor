#!/bin/bash
# Monitoring Stack Deployment Script
# Deploys Prometheus, Grafana, Loki, Promtail, Alertmanager and the exporters.
#
# The monitoring stack is ADDITIVE: it is merged on top of docker-compose.prod.yml
# (or the industrial topology) and never redefines api/redis/frontend/nginx.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Deploying monitoring stack..."

# Check if docker is available
if ! command -v docker &> /dev/null; then
    echo "ERROR: Docker is not installed"
    exit 1
fi

if ! docker compose version &> /dev/null; then
    echo "ERROR: Docker Compose plugin is not installed"
    exit 1
fi

# Create necessary directories
mkdir -p monitoring/rules
mkdir -p monitoring/grafana/dashboards
mkdir -p monitoring/grafana/datasources
mkdir -p monitoring/runtime-secrets
mkdir -p logs

# ── Materialise Alertmanager delivery secrets ────────────────
# Alertmanager cannot expand ${VAR} in its config file; it reads them from
# files. Write the real values when provided, otherwise keep the empty
# placeholders so the container still starts.
export SLACK_WEBHOOK_URL="${SLACK_WEBHOOK_URL:-}"
export SMTP_PASSWORD="${SMTP_PASSWORD:-}"
export GRAFANA_ADMIN_PASSWORD="${GRAFANA_ADMIN_PASSWORD:-}"

# Credentials are written only to gitignored runtime files, never the tracked
# documentation or placeholders. Keep the files present even if delivery is
# not configured yet so Alertmanager can validate and start.
: > monitoring/runtime-secrets/slack_webhook_url
: > monitoring/runtime-secrets/smtp_password
chmod 600 monitoring/runtime-secrets/slack_webhook_url monitoring/runtime-secrets/smtp_password

if [[ -n "$SLACK_WEBHOOK_URL" ]]; then
    if [[ ! "$SLACK_WEBHOOK_URL" =~ ^https://hooks\.slack\.com/ ]]; then
        echo "ERROR: Invalid Slack webhook URL format"
        echo "Expected format: https://hooks.slack.com/services/T00000000/B00000000/XXXXXXXXXXXXXXXXXXXXXXXX"
        exit 1
    fi
    printf '%s' "$SLACK_WEBHOOK_URL" > monitoring/runtime-secrets/slack_webhook_url
    echo "OK: Slack webhook secret written"
else
    echo "WARN: SLACK_WEBHOOK_URL not set — Slack delivery stays disabled (empty secret placeholder)"
fi

if [[ -n "$SMTP_PASSWORD" ]]; then
    printf '%s' "$SMTP_PASSWORD" > monitoring/runtime-secrets/smtp_password
    echo "OK: SMTP password secret written"
else
    echo "WARN: SMTP_PASSWORD not set — email delivery stays disabled (empty secret placeholder)"
fi

if [[ -z "$GRAFANA_ADMIN_PASSWORD" || "$GRAFANA_ADMIN_PASSWORD" == "admin" ]]; then
    echo "ERROR: GRAFANA_ADMIN_PASSWORD must be set to a non-default value"
    exit 1
fi

# ── Verify that the alert rules are actually reachable ───────
# prometheus.yml points rule_files at /etc/prometheus/rules/*.yml; the compose
# file mounts monitoring/rules and deploy/prometheus/alert_rules.yml there.
if [[ ! -f monitoring/rules/alerts.yml ]]; then
    echo "ERROR: monitoring/rules/alerts.yml is missing — Prometheus would load zero rules"
    exit 1
fi
if [[ ! -f deploy/prometheus/alert_rules.yml ]]; then
    echo "ERROR: deploy/prometheus/alert_rules.yml is missing"
    exit 1
fi

# Start monitoring stack
echo "Starting monitoring services..."
docker compose -f docker-compose.prod.yml \
    -f docker-compose.monitoring.yml \
    --profile monitoring \
    --profile nginx \
    up -d

# Wait for services to be healthy
echo "Waiting for services to become healthy..."
sleep 10

# Check service status
echo ""
echo "Service Status:"
echo "==============="
docker compose -f docker-compose.prod.yml \
    -f docker-compose.monitoring.yml \
    --profile monitoring \
    --profile nginx \
    ps

# ── Verify the alerting path is live ─────────────────────────
# A stack that starts but loads no rules is worse than no stack at all:
# it looks healthy while never alerting anyone.
RULES_LOADED="$(docker compose -f docker-compose.prod.yml \
    -f docker-compose.monitoring.yml \
    --profile monitoring \
    --profile nginx \
    exec -T prometheus promtool check rules /etc/prometheus/rules/alerts.yml 2>&1 || true)"
if echo "$RULES_LOADED" | grep -q "SUCCESS"; then
    echo "OK: Prometheus alert rules are syntactically valid and mounted"
else
    echo "ERROR: Prometheus could not load the mounted alert rules:"
    echo "$RULES_LOADED"
    exit 1
fi

AM_CONFIG="$(docker compose -f docker-compose.prod.yml \
    -f docker-compose.monitoring.yml \
    --profile monitoring \
    --profile nginx \
    exec -T alertmanager amtool check-config /etc/alertmanager/alertmanager.yml 2>&1 || true)"
if echo "$AM_CONFIG" | grep -q "SUCCESS"; then
    echo "OK: Alertmanager configuration is valid"
else
    echo "ERROR: Alertmanager configuration is invalid:"
    echo "$AM_CONFIG"
    exit 1
fi

echo ""
echo "Monitoring Stack Access:"
echo "========================"
echo "Grafana:      http://localhost:3000 (admin / \$GRAFANA_ADMIN_PASSWORD)"
echo "Prometheus:   http://localhost:9090"
echo "Alertmanager: http://localhost:9093"
echo "Loki:         http://localhost:3100"
echo ""
echo "Next Steps:"
echo "1. Login to Grafana and verify dashboards"
echo "2. Configure Slack webhook and SMTP password via the deployment environment"
echo "3. Import additional dashboards from Grafana marketplace"
echo ""
echo "Documentation:"
echo "- Prometheus: https://prometheus.io/docs/"
echo "- Grafana:    https://grafana.com/docs/"
echo "- Loki:       https://grafana.com/docs/loki/"
echo ""
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Monitoring stack deployment completed!"
