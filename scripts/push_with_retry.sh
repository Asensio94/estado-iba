#!/usr/bin/env bash
# Push the current branch, retrying when GitHub rejects it (it once answered a push with
# "Internal Server Error" and nothing was published). Before each retry it rebases on the remote,
# in case another run pushed meanwhile. If every attempt fails it exits with the last error: the
# run must end red, never on a wait that looks like success.
#
#   PUSH_ATTEMPTS  attempts in all (default 3)
#   PUSH_DELAY     seconds before the second attempt, doubled before each later one (default 15)
set -uo pipefail

attempts="${PUSH_ATTEMPTS:-3}"
delay="${PUSH_DELAY:-15}"
status=1

for ((i = 1; i <= attempts; i++)); do
  if ((i > 1)); then
    echo "push: attempt $((i - 1)) of $attempts failed (exit $status); retrying in ${delay}s" >&2
    sleep "$delay"
    delay=$((delay * 2))
    git pull --rebase || {
      status=$?
      git rebase --abort 2>/dev/null || true
      continue
    }
  fi
  if git push "$@"; then
    ((i > 1)) && echo "push: published on attempt $i of $attempts" >&2
    exit 0
  else
    status=$?
  fi
done

echo "push: all $attempts attempts failed; nothing was published (last exit $status)" >&2
exit "$status"
