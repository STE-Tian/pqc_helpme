#!/bin/sh
set -eu
docker compose exec worker alphapulse doctor
