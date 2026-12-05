#!/bin/sh
set -eu
umask 077
mkdir -p backups
docker compose exec -T db pg_dump -U alphapulse -d alphapulse > "backups/db-$(date -u +%Y%m%dT%H%M%S).sql"
