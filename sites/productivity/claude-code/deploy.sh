#!/usr/bin/env bash
# Builds a standalone index.html from the page source and pushes it to the
# GitHub Pages repo. Usage: ./deploy.sh [owner/repo]
set -euo pipefail
REPO="${1:-ericspring08/duebook}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

ICON='data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 28 28%22%3E%3Crect x=%222%22 y=%223%22 width=%2224%22 height=%2223%22 rx=%225%22 fill=%22%232741c9%22/%3E%3Cpath d=%22M8.5 17.5l3.5 3.5 7.5-8%22 fill=%22none%22 stroke=%22white%22 stroke-width=%222.6%22 stroke-linecap=%22round%22 stroke-linejoin=%22round%22/%3E%3C/svg%3E'
{
  printf '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
  printf '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
  printf '<meta name="description" content="Duebook: a to-do planner for tasks, deadlines and assignments, with reminders.">\n'
  printf '<meta name="theme-color" content="#eef1f6" media="(prefers-color-scheme: light)">\n'
  printf '<meta name="theme-color" content="#0e121b" media="(prefers-color-scheme: dark)">\n'
  printf '<link rel="icon" href="%s">\n' "$ICON"
  printf '<style>:root{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}body{margin:0}img{max-width:100%%}[hidden]{display:none!important}</style>\n'
  printf '</head>\n<body>\n'
  cat "$HERE/index.html"
  printf '\n</body>\n</html>\n'
} > "$OUT/index.html"
touch "$OUT/.nojekyll"

cd "$OUT"
git init -q -b main
git add -A
git -c user.name="$(git -C "$HERE" config user.name)" -c user.email="$(git -C "$HERE" config user.email)" commit -qm "Deploy Duebook"
if ! gh repo view "$REPO" >/dev/null 2>&1; then
  gh repo create "$REPO" --public --description "Duebook: tasks, deadlines, assignments and reminders" >/dev/null
fi
git push -qf "https://github.com/$REPO.git" main
gh api "repos/$REPO/pages" >/dev/null 2>&1 || \
  gh api -X POST "repos/$REPO/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null
echo "https://${REPO%%/*}.github.io/${REPO#*/}/"
