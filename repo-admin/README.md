# Dataset repo admin

`protect-data-repos.sh` puts the `protect-main` ruleset (`protect-main.json`) on every
`sjonabok/data-*` repo:

- changes reach `main` only through a pull request (0 approvals needed, so a one-person
  team can merge its own PRs);
- no direct pushes, force-pushes or deleting `main`;
- repo admins can bypass (GitHub shows a warning when they do).

Other branches (for example `docs`) and tags are not touched.

When a new dataset repo is created, run `make protect-data-repos` again (it finds all
`data-*` repos and updates rather than duplicates), or
`make protect-data-repos REPOS=data-<id>`. `DRY=1` shows what would change.

Each PR merged into a dataset's `main` should come with a release: minor for corrections
and re-reads, major for a proper dataset update.

## Pages from the docs branch

`pages-from-docs.sh` sets each `data-*` repo's GitHub Pages to "Deploy from a branch:
`docs` /" and removes the old "Deploy motif gallery" workflow
(`.github/workflows/pages.yml`) from `main` through a pull request it merges at once.
The workflow ran on every merge to `main` but always deployed `docs`, so it redeployed an
unchanged site and failed when many repos were merged together. After the switch, a push
to `docs` rebuilds the site and merges to `main` start nothing.

Run `make pages-from-docs DRY=1` first, then `make pages-from-docs`. It needs `gh` signed
in as an admin with the `workflow` scope (`gh auth refresh -s workflow`); cloud sessions
cannot change workflow files or Pages settings.
