# Dataset repo admin

`protect-data-repos.sh` puts the `protect-main` ruleset (`protect-main.json`) on every
`HiDefTextiles/sjonabok-data-*` repo:

- changes reach `main` only through a pull request (0 approvals needed, so a one-person
  team can merge its own PRs);
- no direct pushes, force-pushes or deleting `main`;
- repo admins can bypass (GitHub shows a warning when they do).

Other branches (for example `docs`) and tags are not touched.

When a new dataset repo is created, run `make protect-data-repos` again (it finds all
`sjonabok-data-*` repos and updates rather than duplicates), or
`make protect-data-repos REPOS=sjonabok-data-<id>`. `DRY=1` shows what would change.

Each PR merged into a dataset's `main` should come with a release: minor for corrections
and re-reads, major for a proper dataset update.
