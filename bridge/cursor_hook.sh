#!/bin/bash
# Cursor → AgentPet bridge forwarder.
# Cursor passes event name via AGENTPET_HOOK_EVENT env (set in hooks.json command)
# or argv $1; stdin is the hook JSON payload.

set -e
EVENT="${AGENTPET_HOOK_EVENT:-$1}"
BODY=$(cat)
if [ -z "$BODY" ]; then
  BODY='{}'
fi
if [ -z "$EVENT" ]; then
  EVENT="unknown"
fi
BRIDGE_URL="${AGENTPET_BRIDGE:-http://127.0.0.1:17384/api/hook}"

# Cursor hooks expect valid JSON on stdout for some events; always emit allow-ish noop.
curl -s -X POST "$BRIDGE_URL" \
  -H 'Content-Type: application/json' \
  -d "{\"agentId\":\"cursor\",\"agentName\":\"Cursor\",\"event\":\"$EVENT\",\"payload\":$BODY}" \
  --max-time 2 >/dev/null || true

echo '{}'