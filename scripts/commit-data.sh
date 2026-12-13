#!/usr/bin/env bash
# Commit everything under out/ (a worktree of the `data` branch) and push, only if it changed.
#   scripts/commit-data.sh "state: 2026-09-28"
set -euo pipefail
cd "${DATA_DIR:-out}"
git add -A
if git diff --cached --quiet; then
  echo "data: nothing to commit"
  exit 0
fi
git -c user.name="github-actions[bot]" \
    -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit -q -m "$1"
# Supply credentials to this command only. Local runs use their normal Git authentication.
if [ -n "${GH_TOKEN:-}" ]; then
  auth=$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 | tr -d '\n')
  GIT_AUTH_HEADER="AUTHORIZATION: basic $auth" \
    git --config-env=http.https://github.com/.extraheader=GIT_AUTH_HEADER push -q origin HEAD:data
else
  git push -q origin HEAD:data
fi
echo "data: pushed '$1'"
