#!/bin/bash
# Quick Start Script - self-hosted deployment helper (candidate, not production acceptance)
# Production acceptance remains HOLD; see docs/PROJECT_STATUS.md.
# Usage: ./quick-start.sh <domain> <email>

set -euo pipefail

DOMAIN="${1:-}"
EMAIL="${2:-}"

if [[ -z "$DOMAIN" || -z "$EMAIL" ]]; then
    echo "Usage: $0 <domain> <email>"
    echo "Example: $0 gaokao.example.com admin@example.com"
    exit 1
fi

echo "=========================================="
echo " Gaokao Advisor - Self-hosted Deployment Helper (candidate)"
echo "=========================================="
echo ""
echo "Domain: $DOMAIN"
echo "Email:  $EMAIL"
echo ""

# Check prerequisites
echo "[1/6] Checking prerequisites..."
if ! command -v docker &> /dev/null; then
    echo "ERROR: Docker is not installed"
    echo "Install Docker: curl -fsSL https://get.docker.com | sh"
    exit 1
fi

if ! command -v docker compose &> /dev/null; then
    echo "ERROR: Docker Compose plugin is not installed"
    exit 1
fi

echo "✓ Docker and Docker Compose are available"
echo ""

get_env_file_value() {
    local key="$1"
    local line value
    line="$(grep -E "^${key}=" .env.production | tail -n 1 || true)"
    value="${line#*=}"
    value="${value%$'\r'}"
    if [[ ${#value} -ge 2 ]]; then
        if [[ "${value:0:1}" == '"' && "${value: -1}" == '"' ]]; then
            value="${value:1:${#value}-2}"
        elif [[ "${value:0:1}" == "'" && "${value: -1}" == "'" ]]; then
            value="${value:1:${#value}-2}"
        fi
    fi
    printf '%s' "$value"
}

# Setup environment
echo "[2/6] Setting up environment..."
if [[ ! -f .env.production ]]; then
    cp .env.example .env.production
    chmod 600 .env.production
    echo "✓ Created .env.production from template"

    # Generate SESSION_SECRET
    SECRET=$(openssl rand -hex 32)
    sed -i "s/^SESSION_SECRET=.*/SESSION_SECRET=$SECRET/" .env.production
    echo "✓ Generated SESSION_SECRET"
else
    echo "✓ .env.production already exists"
fi

SESSION_SECRET_VALUE="$(get_env_file_value SESSION_SECRET)"
if [[ -z "$SESSION_SECRET_VALUE" ]]; then
    echo "ERROR: SESSION_SECRET must be set in .env.production" >&2
    exit 1
fi

ADMIN_TOKEN_SECRET_VALUE="$(get_env_file_value ADMIN_TOKEN_SECRET)"
if [[ ${#ADMIN_TOKEN_SECRET_VALUE} -lt 32 ]]; then
    echo "ERROR: ADMIN_TOKEN_SECRET must be set in .env.production (>=32 characters)" >&2
    exit 1
fi

ADMIN_USERS_JSON_VALUE="$(get_env_file_value ADMIN_USERS_JSON)"
if [[ -z "$ADMIN_USERS_JSON_VALUE" ]]; then
    echo "ERROR: ADMIN_USERS_JSON must be set in .env.production" >&2
    exit 1
fi

CORS_ORIGINS_VALUE="$(get_env_file_value CORS_ORIGINS)"
if [[ -z "$CORS_ORIGINS_VALUE" || "$CORS_ORIGINS_VALUE" == "*" ]]; then
    echo "ERROR: CORS_ORIGINS must list explicit frontend origins in .env.production" >&2
    exit 1
fi

GRAFANA_ADMIN_PASSWORD_VALUE="${GRAFANA_ADMIN_PASSWORD:-$(get_env_file_value GRAFANA_ADMIN_PASSWORD)}"
if [[ -z "$GRAFANA_ADMIN_PASSWORD_VALUE" || "$GRAFANA_ADMIN_PASSWORD_VALUE" == "admin" ]]; then
    echo "ERROR: GRAFANA_ADMIN_PASSWORD must be set to a non-default value in the environment or .env.production" >&2
    exit 1
fi
export GRAFANA_ADMIN_PASSWORD="$GRAFANA_ADMIN_PASSWORD_VALUE"
echo ""

# Setup SSL
echo "[3/6] Setting up SSL certificate..."
chmod +x scripts/setup_ssl.sh
./scripts/setup_ssl.sh "$DOMAIN" "$EMAIL"
echo ""

# Build and start services
echo "[4/6] Building and starting services..."
docker compose -f docker-compose.prod.yml --profile nginx up -d --build
echo "✓ API and Nginx started"
echo ""

# Deploy monitoring stack
echo "[5/6] Deploying monitoring stack..."
chmod +x scripts/deploy_monitoring.sh
./scripts/deploy_monitoring.sh
echo ""

# Run validation
echo "[6/6] Running validation..."
sleep 10

# Health check
echo "Checking health endpoint..."
if curl -f -k https://$DOMAIN/api/v1/health > /dev/null 2>&1; then
    echo "✓ Health check passed"
else
    echo "⚠ Health check failed (may need DNS propagation)"
    echo "  Try: curl -f http://localhost:8000/api/v1/health"
fi

# Data validation
echo "Validating data..."
docker exec gaokao-api-prod python scripts/validate_data.py | sed -n '1,20p'
echo ""

# Display summary
echo "=========================================="
echo " Deployment steps finished (candidate; production acceptance still HOLD)"
echo "=========================================="
echo ""
echo "Service URLs:"
echo "  API:          https://$DOMAIN/api/v1"
echo "  Grafana:      http://localhost:3000 (admin / see GRAFANA_ADMIN_PASSWORD)"
echo "  Prometheus:   http://localhost:9090"
echo "  Alertmanager: http://localhost:9093"
echo ""
echo "Next Steps:"
echo "  1. Update DNS A record for $DOMAIN"
echo "  2. Login to Grafana and verify dashboards"
echo "  3. Configure Slack webhook in .env.production"
echo "  4. Test chat: curl -X POST https://$DOMAIN/api/v1/chat ..."
echo ""
echo "Documentation:"
echo "  - Project status: docs/PROJECT_STATUS.md"
echo "  - Deploy Checklist: docs/deploy-checklist-updated.md"
echo "  - Industrial release contract: docs/architecture/industrial-release-contract.md"
echo ""
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Quick start completed!"
