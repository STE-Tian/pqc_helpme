#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test -f .env || cp .env.example .env
docker compose up -d --build
docker compose ps
echo 'http://127.0.0.1:8080 ; local initial password: docker compose exec api cat /data/dashboard.secret'
