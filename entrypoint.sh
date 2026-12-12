#!/bin/bash
set -euo pipefail

APP_DIR=/laravel/app

if [ ! -d "$APP_DIR" ]; then
    echo "Initializing Laravel Go application..."
    cd /laravel
    STAGING_DIR="$(mktemp -d /laravel/.app-XXXXXX)"
    trap 'rm -rf -- "$STAGING_DIR"' EXIT
    if [ -f /opt/laravel-template/go.mod ]; then
        cp -a /opt/laravel-template/. "$STAGING_DIR/app"
        (
            cd "$STAGING_DIR/app"
            umask 077
            cp .env.example .env
            KEY="${APP_KEY:-base64:$(openssl rand -base64 32)}"
            sed -i '/^APP_KEY=/d' .env
            printf '\nAPP_KEY=%s\n' "$KEY" >> .env
            if [ -f package-lock.json ]; then npm ci; else npm install; fi
        )
    else
        (cd "$STAGING_DIR"; laravel new app --go)
    fi
    mv "$STAGING_DIR/app" "$APP_DIR"
    rmdir "$STAGING_DIR"
    trap - EXIT
else
    echo "Existing Laravel application detected."
fi

cd "$APP_DIR"
test -f go.mod || { echo "Missing go.mod in $APP_DIR" >&2; exit 1; }

# Adjust the starter's localhost Vite server configuration only when present.
for VITE_CONFIG in vite.config.ts vite.config.js; do
    if [ -f "$VITE_CONFIG" ]; then
        sed -i -E "/^[[:space:]]*server:[[:space:]]*\\{/ {
            n
            s/^([[:space:]]*)host: ['\"]localhost['\"],?[[:space:]]*$/\\1host: '0.0.0.0',\\n\\1hmr: { host: 'localhost', clientPort: 5173 },/
        }" "$VITE_CONFIG"
    fi
done

if [ "$#" -eq 0 ] || { [ "$#" -eq 1 ] && [ "$1" = laravel ]; }; then
    export SERVER_HOST="${SERVER_HOST:-0.0.0.0}"
    echo "Checking database migrations..."
    laravel migrate --force
    echo "Starting Laravel development server..."
    exec laravel dev
fi
exec "$@"
