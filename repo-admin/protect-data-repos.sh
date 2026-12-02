#!/usr/bin/env bash
# Apply the "protect-main" ruleset (repo-admin/protect-main.json) to the
# HiDefTextiles dataset repos. Changes reach main only through a pull request;
# no direct pushes, force-pushes or deleting main. Repo admins (Helga) can bypass.
#
# Usage: repo-admin/protect-data-repos.sh [-n] [repo ...]
#   no repos   -> every HiDefTextiles/sjonabok-data-* repo (found with gh repo list)
#   -n         -> dry run: show what would change, change nothing
# Needs only bash and gh, signed in as an org/repo admin. Safe to re-run: an existing
# ruleset with the same name is updated, not duplicated.
set -euo pipefail

ORG=HiDefTextiles
PREFIX=sjonabok-data-
RULESET="$(dirname "$0")/protect-main.json"
NAME=$(sed -n 's/^  "name": *"\([^"]*\)".*/\1/p' "$RULESET")  # no jq needed
DRY=0
[[ ${1:-} == -n ]] && { DRY=1; shift; }

if (($#)); then repos=("$@")
else mapfile -t repos < <(gh repo list "$ORG" --limit 500 --json name -q '.[].name' | grep "^$PREFIX" | sort)
fi

fail=0
for r in "${repos[@]}"; do
  r=${r#"$ORG/"}
  id=$(gh api "repos/$ORG/$r/rulesets" -q ".[] | select(.name==\"$NAME\") | .id" 2>/dev/null) || { echo "FAIL  $r (cannot read rulesets)"; fail=1; continue; }
  if ((DRY)); then echo "would ${id:+update}${id:-create}  $r"; continue; fi
  if [[ -n $id ]]; then
    gh api -X PUT "repos/$ORG/$r/rulesets/$id" --input "$RULESET" >/dev/null && echo "updated  $r" || { echo "FAIL  $r"; fail=1; }
  else
    gh api -X POST "repos/$ORG/$r/rulesets" --input "$RULESET" >/dev/null && echo "created  $r" || { echo "FAIL  $r"; fail=1; }
  fi
done
echo "${#repos[@]} repos"
exit $fail
