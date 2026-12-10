#!/usr/bin/env bash
# Sends a mix of requests so the dashboards, alerts and logs have data:
# successful shorten/redirect/stats calls, some 400 and 404 errors, slow requests and 500 errors.
#
# Usage: ./scripts/generate_traffic.sh [rounds]            normal mix (default: 20 rounds)
#        ./scripts/generate_traffic.sh --errors [seconds]  error burst to fire the HighErrorRate alert
#                                                          (default: 150 s; the alert needs >1 min)
#        BASE_URL=http://host:8000 ./scripts/generate_traffic.sh
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
declare -A counts=()

# Sends one request and counts its HTTP status code.
hit() {
  local status
  status=$(curl -s -o /dev/null -w "%{http_code}" "$@")
  counts[$status]=$(( ${counts[$status]:-0} + 1 ))
}

print_summary() {
  echo "Requests by status code:"
  for status in "${!counts[@]}"; do echo "  $status: ${counts[$status]}"; done | sort
}

if [[ "${1:-}" == "--errors" ]]; then
  duration="${2:-150}"
  echo "Sending failing requests for ${duration}s (about half of all requests return 500)..."
  end=$(( SECONDS + duration ))
  while (( SECONDS < end )); do
    hit "$BASE_URL/error"     # 500
    hit "$BASE_URL/health"    # 200
    sleep 0.5
  done
  print_summary
  exit 0
fi

ROUNDS="${1:-20}"
for i in $(seq 1 "$ROUNDS"); do
  # Create a link (201) and remember its code.
  code=$(curl -s -X POST "$BASE_URL/shorten" -H "Content-Type: application/json" \
    -d "{\"url\":\"https://example.com/page/$i\"}" | sed -E 's/.*"code":"([^"]+)".*/\1/')
  counts[201]=$(( ${counts[201]:-0} + 1 ))

  # Normal traffic: a few redirects (307) and a stats lookup (200).
  for _ in 1 2 3; do hit "$BASE_URL/$code"; done
  hit "$BASE_URL/stats/$code"

  # Errors and slow requests at fixed intervals.
  if (( i % 2 == 0 )); then hit "$BASE_URL/unknown$i"; fi                       # 404
  if (( i % 4 == 0 )); then
    hit -X POST "$BASE_URL/shorten" -H "Content-Type: application/json" -d '{"url":"not-a-url"}'  # 400
  fi
  if (( i % 5 == 0 )); then hit "$BASE_URL/slow?seconds=1.5"; fi                # slow 200
  if (( i % 10 == 0 )); then hit "$BASE_URL/error"; fi                          # 500

  echo "round $i/$ROUNDS done"
done

print_summary
