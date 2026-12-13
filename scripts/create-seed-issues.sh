#!/usr/bin/env bash
set -euo pipefail

REPO="Rahul1613/agentforge"
DIR=".github/seed-issues"

echo "This script will create issues on $REPO from $DIR/*.md with label 'good first issue'."
ls -1 "$DIR"/*.md
read -r -p "Proceed? [y/N] " reply
if [[ ! "$reply" =~ ^[Yy]$ ]]; then
  echo "Aborted."
  exit 0
fi

for file in "$DIR"/*.md; do
  title="$(head -n 1 "$file" | sed 's/^# //')"
  body_file="$(mktemp)"
  tail -n +3 "$file" > "$body_file"
  gh issue create --repo "$REPO" --title "$title" --body-file "$body_file" --label "good first issue"
  rm -f "$body_file"
done

echo "Done."
