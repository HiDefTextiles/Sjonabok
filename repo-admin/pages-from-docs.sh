#!/usr/bin/env bash
# Serve each sjonabok dataset repo's GitHub Pages site straight from its `docs` branch
# and drop the "Deploy motif gallery" workflow (.github/workflows/pages.yml) from main.
#
# Why: that workflow ran on every push to main (licence, README and re-read merges) but
# always deployed the docs branch, so main merges redeployed an unchanged site and, when
# many repos were merged at once, deploy-pages raced its own upload ("No artifacts named
# github-pages were found") and sent failure mails. Pushes to docs never ran it, because
# docs has no workflow file. With Pages set to "Deploy from a branch: docs /", GitHub
# rebuilds the site on each docs push and main merges trigger nothing.
#
# Usage: repo-admin/pages-from-docs.sh [-n] [repo ...]
#   no repos -> every sjonabok/data-* repo (found with gh repo list)
#   -n       -> dry run: show what would change, change nothing
# Needs bash and gh signed in as an admin with the `workflow` scope
# (gh auth refresh -s workflow). Safe to re-run: done steps are skipped.
# The workflow is removed through a pull request that is merged at once, so
# protect-main stays satisfied.
set -euo pipefail

ORG=sjonabok
PREFIX=data-
WF=.github/workflows/pages.yml
BRANCH=drop-pages-workflow
DRY=0
[[ ${1:-} == -n ]] && { DRY=1; shift; }

if (($#)); then repos=("$@")
else mapfile -t repos < <(gh repo list "$ORG" --limit 500 --json name -q '.[].name' | grep "^$PREFIX" | sort)
fi

pages_from_docs() {  # $1 = repo
  local cur
  cur=$(gh api "repos/$ORG/$1/pages" -q '.build_type + " " + (.source.branch // "") + " " + (.source.path // "")' 2>/dev/null) || cur=none
  if [[ $cur == "legacy docs /" ]]; then echo "  pages already from docs"; return; fi
  ((DRY)) && { echo "  would set pages: $cur -> legacy docs /"; return; }
  if [[ $cur == none ]]; then
    printf '{"build_type":"legacy","source":{"branch":"docs","path":"/"}}' |
      gh api -X POST "repos/$ORG/$1/pages" --input - >/dev/null || return 1
  else
    printf '{"build_type":"legacy","source":{"branch":"docs","path":"/"}}' |
      gh api -X PUT "repos/$ORG/$1/pages" --input - >/dev/null || return 1
  fi
  gh api -X POST "repos/$ORG/$1/pages/builds" >/dev/null || true
  echo "  pages now from docs"
}

drop_workflow() {  # $1 = repo
  local sha main pr
  sha=$(gh api "repos/$ORG/$1/contents/$WF?ref=main" -q .sha 2>/dev/null) || { echo "  no $WF on main"; return; }
  ((DRY)) && { echo "  would remove $WF via PR"; return; }
  main=$(gh api "repos/$ORG/$1/git/ref/heads/main" -q .object.sha) || return 1
  gh api -X POST "repos/$ORG/$1/git/refs" -f ref="refs/heads/$BRANCH" -f sha="$main" >/dev/null 2>&1 ||
    gh api -X PATCH "repos/$ORG/$1/git/refs/heads/$BRANCH" -f sha="$main" -F force=true >/dev/null || return 1
  gh api -X DELETE "repos/$ORG/$1/contents/$WF" -f branch="$BRANCH" -f sha="$sha" \
    -f message="Serve Pages from the docs branch; drop the deploy workflow" >/dev/null || return 1
  pr=$(gh api -X POST "repos/$ORG/$1/pulls" -f head="$BRANCH" -f base=main \
    -f title="Serve Pages from the docs branch" \
    -f body="Pages now builds straight from the \`docs\` branch, so this workflow is no longer needed. It redeployed the unchanged docs site on every merge to main and failed when deploy-pages could not see its own upload. Made by Sjonabok \`repo-admin/pages-from-docs.sh\`." \
    -q .number) || return 1
  gh api -X PUT "repos/$ORG/$1/pulls/$pr/merge" -f merge_method=squash >/dev/null || return 1
  gh api -X DELETE "repos/$ORG/$1/git/refs/heads/$BRANCH" >/dev/null 2>&1 || true
  echo "  removed $WF (PR #$pr merged)"
}

fail=0
for r in "${repos[@]}"; do
  r=${r#"$ORG/"}
  echo "$r"
  { pages_from_docs "$r" && drop_workflow "$r"; } || { echo "  FAIL"; fail=1; }
done
echo "${#repos[@]} repos"
exit $fail
