#!/bin/sh
# Purpose: one-time setup of the stories Meilisearch. Turns on the MCP endpoint,
#   creates the "stories" index and its settings, and prints a read-only key
#   for Open WebUI. Safe to run again: it changes nothing that is already set,
#   and the key stays the same while the master key does.
# Usage (on r720-omv, from this folder):
#   docker exec -i stories-meilisearch sh -s < setup.sh
# Dependencies: curl and MEILI_MASTER_KEY, both present in the container.
# Author: AI (Claude)
set -euo pipefail

URL="${MEILI_URL:-http://127.0.0.1:7700}"
OLLAMA_URL="${OLLAMA_EMBED_URL:-http://ollama:11434/api/embed}"
# Fixed id, so the key can be looked up (and is never created twice).
KEY_UID="5b0c9a52-6f0e-4f1b-9a43-2d3c5e7f8a10"

# Sends one request. Arguments: method, path, JSON body (optional).
api() {
  curl -sS --fail-with-body -X "$1" "$URL$2" \
    -H "Authorization: Bearer $MEILI_MASTER_KEY" \
    -H "Content-Type: application/json" ${3:+--data "$3"}
}

# Waits until the queued task in the given response has finished.
wait_task() {
  id=$(printf '%s' "$1" | sed -n 's/.*"taskUid":\([0-9]*\).*/\1/p')
  while :; do
    task=$(api GET "/tasks/$id")
    case "$task" in
      *'"status":"succeeded"'*) return 0 ;;
      *'"status":"failed"'*|*'"status":"canceled"'*)
        echo "Task $id did not succeed: $task" >&2; return 1 ;;
    esac
    sleep 1
  done
}

echo "1/5 MCP endpoint"
api PATCH /experimental-features '{"mcpRoute":true}' >/dev/null

echo "2/5 index"
if ! api GET /indexes/stories >/dev/null 2>&1; then
  wait_task "$(api POST /indexes '{"uid":"stories","primaryKey":"id"}')"
fi

echo "3/5 settings"
# "text" (the full story) is searchable but never returned: a few full stories
# would overflow the chat model's context.
# searchCutoffMs: a search may take 1.5 s by default, the wait for Ollama
# included. Loading the embedding model takes longer, and giving up cancels the
# load, so every retry would fail too.
wait_task "$(api PATCH /indexes/stories/settings '{
  "searchableAttributes": ["title","summary","scenes","tags","main_character","setting","author","text"],
  "displayedAttributes": ["id","title","author","summary","scenes","tags","main_character","setting","language","source","url","bytes","words","published"],
  "filterableAttributes": ["bytes","words","tags","author","language","source","published"],
  "sortableAttributes": ["bytes","words","published","title"],
  "searchCutoffMs": 90000,
  "embedders": {"ollama": {
    "source": "ollama",
    "url": "'"$OLLAMA_URL"'",
    "model": "nomic-embed-text",
    "dimensions": 768,
    "documentTemplate": "{{doc.title}}. {{doc.summary}}",
    "documentTemplateMaxBytes": 4000
  }}
}')"

# No documents.get on purpose: the describeIndex tool would return five whole
# stories at once. The other three MCP tools work.
echo "4/5 read-only key for Open WebUI"
if ! key=$(api GET "/keys/$KEY_UID" 2>/dev/null); then
  key=$(api POST /keys '{
    "uid": "'"$KEY_UID"'",
    "name": "Open WebUI",
    "description": "Read-only, stories index only",
    "actions": ["search","indexes.get"],
    "indexes": ["stories"],
    "expiresAt": null
  }')
fi

echo "5/5 test search through Ollama"
echo "    (can take a minute if Ollama has to load the model first)"
if ! result=$(api POST /indexes/stories/search \
  '{"q":"test","limit":1,"hybrid":{"embedder":"ollama","semanticRatio":1}}'); then
  echo "Test search failed: $result" >&2
  exit 1
fi

printf 'Key: %s\n' "$(printf '%s' "$key" | sed -n 's/.*"key":"\([^"]*\)".*/\1/p')"
