#!/bin/sh
# Puts the last commit online: the voice worker on LiveKit Cloud, the website and API on Vercel.
# Pushing to GitHub never deploys this. Only a push to `staging` goes online by itself, on the test
# site, and without the worker (vercel.json). Usage: scripts/deploy.sh [worker|web]   (both by default)
set -e
umask 022 # the worker runs as another user, who must be able to read its files
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first: only commits are deployed."; exit 1; }

if [ "$1" != "web" ]; then
  # Built from committed files only, so keys and recordings can't be sent.
  build=$(mktemp -d)
  trap 'rm -rf "$build"' EXIT
  git archive HEAD backend app.config.json | tar -x -C "$build"
  mv "$build/app.config.json" "$build/backend/"
  (cd "$build/backend" && lk agent deploy --yes --attribute "git_commit=$(git -C "$OLDPWD" rev-parse --short HEAD)" .)
fi
[ "$1" = "worker" ] || vercel deploy --prod --yes
