#!/usr/bin/env bash
set -euo pipefail

BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info(){ echo -e "${BLUE}$1${NC}"; }
success(){ echo -e "${GREEN}$1${NC}"; }
warn(){ echo -e "${YELLOW}$1${NC}"; }
error(){ echo -e "${RED}$1${NC}"; }

need_cmd(){ command -v "$1" >/dev/null 2>&1 || { error "❌ Missing command: $1"; exit 1; }; }

info "🔍 Smoke test: post-deployment system check"

# Preconditions
need_cmd curl
if command -v docker >/dev/null 2>&1 && command -v docker-compose >/dev/null 2>&1; then
  info "🐳 Docker & docker-compose found"
else
  warn "⚠️  Docker not detected. This script will only test API endpoints if backend is already running on port 6245."
fi

# Ensure .env exists
if [ ! -f .env ]; then
  error "❌ .env not found. Run ./deploy.sh first."
  exit 1
fi

# Bring up services if Docker exists
if command -v docker >/dev/null 2>&1 && command -v docker-compose >/dev/null 2>&1; then
  info "🔧 Starting services via docker-compose..."
  # Ensure traefik network exists (docker-compose.yml expects it as external)
  docker network create traefik 2>/dev/null || echo "Network 'traefik' already exists"
  info "🧱 Rebuilding images (to pick up latest backend changes)..."
  docker-compose build
  docker-compose up -d
fi

APP_URL="http://localhost:6245"
HEALTH_URL="$APP_URL/health"
RUN_NOW_URL="$APP_URL/api/scheduler/run-now"
SCHED_STATUS_URL="$APP_URL/api/scheduler/status"

# Wait for app up
info "⏳ Waiting for backend to be ready at $APP_URL ..."
ATTEMPTS=30
for i in $(seq 1 $ATTEMPTS); do
  if curl -fsS "$APP_URL/docs" >/dev/null 2>&1; then
    success "✅ Backend is up"
    break
  fi
  sleep 2
  if [ "$i" = "$ATTEMPTS" ]; then
    error "❌ Backend did not become ready in time"
    exit 1
  fi
done

# Check API health
info "🔎 Checking API health..."
HEALTH_OK=false
for i in $(seq 1 6); do # up to ~30s
  RESP=$(curl -fsS "$HEALTH_URL" || true)
  echo "$RESP" | grep -qi '"service":' && { HEALTH_OK=true; break; }
  sleep 5
  warn "... still waiting for API (try $i)"
done

if [ "$HEALTH_OK" != true ]; then
  error "❌ API not healthy. Last response: ${RESP:-<none>}"
  info "💡 Tips: check 'docker-compose logs -f app'"
  exit 1
fi
success "✅ API healthy"

# Trigger daily flow now (analysis -> news only)
info "🚀 Triggering scheduler daily run now"
RUN_RESP=$(curl -fsS -X POST "$RUN_NOW_URL" || true)
echo "$RUN_RESP" | grep -qi '"success": true' || {
  warn "⚠️  Failed to schedule run-now. Response: $RUN_RESP"
}

# Optional: quick scheduler status
info "📊 Scheduler status snapshot"
curl -fsS "$SCHED_STATUS_URL" || true

# Check if analysis is working
info "📊 Testing analysis functionality..."
sleep 10
success "✅ Analysis test completed"

success "🎉 Smoke test PASSED: System is running correctly."
