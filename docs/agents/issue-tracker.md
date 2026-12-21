# Issue tracker: GitHub

Issues and specs for this repo live in GitHub Issues at
https://github.com/CelioJr/cleanGalaxyWatch. Use `gh` from this repo.

## Conventions

- Create: `gh issue create --title "..." --body-file <file>`.
- Read: `gh issue view <number> --json number,title,body,labels,comments`.
- List: `gh issue list --state open --json number,title,labels`.
- Comment: `gh issue comment <number> --body-file <file>`.
- Label: `gh issue edit <number> --add-label "<label>"` or
  `--remove-label "<label>"`.
- Close: comment with the reason, then `gh issue close <number>`.
- Link children with GitHub sub-issues. Record blockers using native issue
  dependencies; if unavailable, put `Blocked by: #<number>` in the issue body.

Before creating an issue, check `gh repo view --json nameWithOwner`.
Create issues only in `CelioJr/cleanGalaxyWatch`.

## Pull requests as a triage surface

PRs as a request surface: no.

## Skill operations

"Publish to the issue tracker" means create a GitHub issue. "Fetch the
relevant ticket" means read that issue with `gh issue view`.

For `/wayfinder`, create a map issue labelled `wayfinder:map` and link child
issues to it. Label each child `wayfinder:<type>`, assign a claimed child to
the driving developer, and use native issue dependencies for blockers.
Resolve a child by commenting with the answer, closing it, and linking the
result from the map.
