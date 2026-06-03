#!/bin/sh
set -e

# Substitute BACKEND_HOST / BACKEND_PORT into the nginx template at boot.
TEMPLATE=/etc/nginx/conf.d/default.conf
TMP=$(mktemp)
envsubst '${BACKEND_HOST} ${BACKEND_PORT}' < "$TEMPLATE" > "$TMP"
mv "$TMP" "$TEMPLATE"

exec "$@"
