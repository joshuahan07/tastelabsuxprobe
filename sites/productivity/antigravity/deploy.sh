#!/usr/bin/env bash
# Deploy Zenith Flow To-Do Web App to GitHub Pages
set -euo pipefail

REPO="${1:-ericspring08/zenith-tasks}"
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cp "$HERE/index.html" "$TMP/index.html"
touch "$TMP/.nojekyll"

cd "$TMP"
git init -q -b main
git config user.name "$(git -C "$HERE" config user.name || echo 'Eric Zhang')"
git config user.email "$(git -C "$HERE" config user.email || echo 'ericspring08@gmail.com')"
git add -A
git commit -qm "Deploy Zenith Flow Web App"

if ! gh repo view "$REPO" >/dev/null 2>&1; then
  gh repo create "$REPO" --public --description "Zenith Flow: Modern To-Do & Assignment Planner with Reminders" >/dev/null
fi

git push -qf "https://github.com/$REPO.git" main

# Configure Pages if not already enabled
gh api "repos/$REPO/pages" >/dev/null 2>&1 || \
  gh api -X POST "repos/$REPO/pages" --input - <<EOF >/dev/null 2>&1 || true
{
  "source": {
    "branch": "main",
    "path": "/"
  }
}
EOF

echo "https://${REPO%%/*}.github.io/${REPO#*/}/"
