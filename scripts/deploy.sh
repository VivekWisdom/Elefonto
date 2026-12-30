#!/bin/sh
# Puts the last commit online: the voice worker on LiveKit Cloud, the website and API on Vercel.
# Pushing to GitHub never deploys this. Only a push to `staging` goes online by itself, on the test
# site, and without the worker (vercel.json).
#
#   scripts/deploy.sh [worker|web]   the live site, both by default
#   scripts/deploy.sh test-worker    the worker of the test site, in a LiveKit project of its own
#
# The first time, `test-worker` needs that worker's ID: `lk agent list` in the test project shows it.
#   TEST_AGENT=CA_... scripts/deploy.sh test-worker
set -e
umask 022 # the worker runs as another user, who must be able to read its files
cd "$(dirname "$0")/.."
LIVE=$(sed -n 's/^ *subdomain = "\(.*\)"/\1/p' backend/livekit.toml)
TEST=elefonto-staging-9l1vno9q
case "$1" in "" | worker | web | test-worker) ;; *) echo "Say worker, web, test-worker or nothing."; exit 1 ;; esac
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first: only commits are deployed."; exit 1; }

if [ "$1" != "web" ]; then
  # Built from committed files only, so keys and recordings can't be sent.
  build=$(mktemp -d)
  trap 'rm -rf "$build"' EXIT
  git archive HEAD backend app.config.json | tar -x -C "$build"
  mv "$build/app.config.json" "$build/backend/"
  if [ "$1" = "test-worker" ]; then
    case "$TEST_AGENT" in
      CA_*) ;;
      *) echo "Say which worker: TEST_AGENT=CA_... scripts/deploy.sh test-worker"
         echo "Its ID is in \`lk agent list\`, in the project $TEST. Nothing was changed."; exit 1 ;;
    esac
    # So the live worker can't be meant by mistake.
    if grep -q "$TEST_AGENT" backend/livekit.toml; then
      echo "$TEST_AGENT is the live worker. Nothing was changed."; exit 1
    fi
    # The CLI takes the project and the worker from this file, here only in the copy.
    printf '[project]\n  subdomain = "%s"\n\n[agent]\n  id = "%s"\n' "$TEST" "$TEST_AGENT" > "$build/backend/livekit.toml"
    echo "The worker of the test site ($TEST), not the live one ($LIVE)."
  fi
  (cd "$build/backend" && lk agent deploy --yes --attribute "git_commit=$(git -C "$OLDPWD" rev-parse --short HEAD)" .)
fi
case "$1" in worker | test-worker) ;; *) vercel deploy --prod --yes ;; esac
