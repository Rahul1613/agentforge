#!/usr/bin/env bash
set -euo pipefail

REPO="Rahul1613/agentforge"
DESCRIPTION="Minimal Python AI agent framework with direct HTTP providers, sandboxed tools, SQLite memory, DAG planning, and multi-agent handoffs."
HOMEPAGE="https://rahul1613.github.io/agentforge/"
TOPICS="python,ai-agents,llm,agent-framework,tool-calling,sqlite,fts5,httpx,pydantic,multi-agent,openai,anthropic,ollama"

cat <<EOF
This script will configure GitHub repository: $REPO

Actions:
  1. Set description and homepage URL ($HOMEPAGE)
  2. Set topics: $TOPICS
  3. Enable Issues and Discussions; disable Wiki and Projects
  4. Enable vulnerability alerts and secret scanning
  5. Protect default branch 'main' (require PR + passing CI check)
  6. Create/update labels: bug, enhancement, good first issue, help wanted, documentation, question, breaking-change

Prerequisites: gh CLI authenticated as a repo admin.
EOF

read -r -p "Proceed? [y/N] " reply
if [[ ! "$reply" =~ ^[Yy]$ ]]; then
  echo "Aborted."
  exit 0
fi

gh repo edit "$REPO" \
  --description "$DESCRIPTION" \
  --homepage "$HOMEPAGE" \
  --enable-issues \
  --enable-discussions \
  --enable-wiki=false \
  --enable-projects=false

gh api -X PUT "repos/$REPO/topics" \
  -H "Accept: application/vnd.github+json" \
  -f names="[$(echo "$TOPICS" | sed 's/[^,]*/"&"/g')]" || \
  gh repo edit "$REPO" --add-topic "$TOPICS"

gh api -X PUT "repos/$REPO/vulnerability-alerts" -H "Accept: application/vnd.github+json"
gh api -X PATCH "repos/$REPO" \
  -H "Accept: application/vnd.github+json" \
  -f "security_and_analysis[secret_scanning][status]=enabled" \
  -f "security_and_analysis[secret_scanning_push_protection][status]=enabled"

gh api -X PUT "repos/$REPO/branches/main/protection" \
  -H "Accept: application/vnd.github+json" \
  --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["check (3.11)", "check (3.12)", "build"]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1
  },
  "restrictions": null
}
JSON

create_label() {
  local name="$1" color="$2" desc="$3"
  gh label create "$name" --repo "$REPO" --color "$color" --description "$desc" --force
}

create_label "bug" "d73a4a" "Something is not working"
create_label "enhancement" "a2eeef" "New feature or request"
create_label "good first issue" "7057ff" "Small, self-contained task for new contributors"
create_label "help wanted" "008672" "Extra attention is needed"
create_label "documentation" "0075ca" "Improvements or additions to documentation"
create_label "question" "d876e3" "Further information is requested"
create_label "breaking-change" "b60205" "Incompatible API or config change"

echo "Done."
