#!/usr/bin/env bash
# This job has no AWS credentials. Only the staging success artifact can reach production.
set -euo pipefail
case "$TARGET" in
  staging)
    [[ -z $STAGING_RUN && -z $APPROVED_COMMIT ]]
    echo "revision=$GITHUB_SHA" >> "$GITHUB_OUTPUT"
    echo "run=$GITHUB_RUN_ID" >> "$GITHUB_OUTPUT" ;;
  production)
    [[ $STAGING_RUN =~ ^[1-9][0-9]*$ && $APPROVED_COMMIT =~ ^[0-9a-f]{40}$ ]]
    gh api "repos/thsonvt/mara/actions/runs/$STAGING_RUN" |
      jq -e --arg revision "$APPROVED_COMMIT" --arg run "$STAGING_RUN" '
        (.id | tostring) == $run and .head_sha == $revision and
        .path == ".github/workflows/release.yml" and .event == "workflow_dispatch" and
        .head_branch == "main" and .head_repository.full_name == "thsonvt/mara" and
        .conclusion == "success"' >/dev/null
    gh api "repos/thsonvt/mara/actions/runs/$STAGING_RUN/artifacts" |
      jq -e '[.artifacts[] | select(.name == "staging-verified" and .expired == false)] | length == 1' >/dev/null
    echo "revision=$APPROVED_COMMIT" >> "$GITHUB_OUTPUT"
    echo "run=$STAGING_RUN" >> "$GITHUB_OUTPUT" ;;
  *) exit 1 ;;
esac
