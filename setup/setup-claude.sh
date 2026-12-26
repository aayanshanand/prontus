#!/bin/bash
# Set up Claude Code for every project on this Mac: four agents and three MCP servers.
# Safe to run again. It never overwrites a file or server you already have, and never loosens permissions.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

if ! command -v claude >/dev/null; then
  echo "Claude Code is not installed. Install it from https://code.claude.com/docs, sign in, then run this again."
  exit 1
fi

mkdir -p "$HOME/.claude/agents"
for file in "$here"/agents/*.md; do
  name="$(basename "$file")"
  if [ -e "$HOME/.claude/agents/$name" ]; then
    echo "kept    agent ${name%.md} (you already have one)"
  else
    cp "$file" "$HOME/.claude/agents/$name"
    echo "added   agent ${name%.md}"
  fi
done

cd "$HOME"  # so this project's own .mcp.json does not count as already set up for every project
add() {
  local name="$1"; shift
  if claude mcp get "$name" >/dev/null 2>&1; then
    echo "kept    MCP server $name"
  elif ! command -v "$1" >/dev/null; then
    echo "skipped MCP server $name ($1 is not installed)"
  else
    claude mcp add --scope user "$name" -- "$@" >/dev/null
    echo "added   MCP server $name"
  fi
}
add prontus prontus mcp                          # control this Mac
add context7 npx -y @upstash/context7-mcp     # current library docs
add playwright npx -y @playwright/mcp@latest  # test web apps in a browser

echo
echo "Done. In Claude Code, /agents and /mcp show them. More servers cost context in every chat, so add only what you use."
