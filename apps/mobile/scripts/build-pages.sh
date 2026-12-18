#!/usr/bin/env bash
# Builds the web app for Cloudflare Pages (staging). In Pages, set:
#   Root directory: apps/mobile     Build command: bash scripts/build-pages.sh     Output: dist
#   Environment variables: EXPO_PUBLIC_API_URL=https://api.<your domain>, NODE_VERSION=22
# The web app cannot record speech (the microphone needs the phone app); it serves the desk roles
# and lets a doctor review notes on a larger screen.
set -euo pipefail
: "${EXPO_PUBLIC_API_URL:?set EXPO_PUBLIC_API_URL to the staging API, e.g. https://api.example.in}"
export EXPO_PUBLIC_TEST_SYSTEM="${EXPO_PUBLIC_TEST_SYSTEM:-1}" EXPO_WEB_OUTPUT=single
export CI=1 EXPO_NO_TELEMETRY=1
rm -rf dist
npx expo export --platform web --output-dir dist

# A single-page app: every address is answered by index.html and the router takes it from there.
printf '/* /index.html 200\n' > dist/_redirects
cat > dist/_headers <<'HEADERS'
/*
  X-Robots-Tag: noindex, nofollow, noarchive
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Strict-Transport-Security: max-age=31536000; includeSubDomains
HEADERS
echo "Built dist/ for Cloudflare Pages against $EXPO_PUBLIC_API_URL"
