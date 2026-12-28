#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test -f .env || { echo "Create .env from .env.example"; exit 1; }
mkdir -p .keys geo
chmod 700 .keys
docker compose config -q
docker compose up -d --build
docker compose ps
docker compose logs --tail=10 goaccess
