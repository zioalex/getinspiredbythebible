<!--
Title must follow Conventional Commits (enforced by commitlint):
  type(scope): short imperative summary
  e.g. feat(api): add per-language model fallback chain (BITB-144)
Name every story the PR implements (BITB-NNN); they must share one `kind`
(docs/backlog/LEGEND.md), and chore/spike work never uses feat:/fix:.
Keep the PR small and focused on a single concern.
-->

## Outcome

<!-- Filled from the stories in the title by pr-kind.yml (BITB-366): the PR is labelled
     kind/<kind> and put in the stories' milestone. One kind and one milestone per PR. -->

- **Kind:** <!-- feature | nfr | fix | chore | spike — from the story's front matter -->
- **Release train:** <!-- R1, R2, ... = the stories' `milestone`; `none` only for chore/spike work -->
- **Completes:** <!-- BITB-NNN this PR finishes: `status: done` here, every criterion ticked -->
- **Part of:** <!-- BITB-NNN this PR advances but does not finish (owner steps or more PRs left) -->
- **Outcome:** <!-- one sentence, in the user's words: what changes for them (chore: for us) -->

<!-- PR Kind (BITB-420) checks these lines: every story in the title is under Completes or Part of
     (delete the unused line), and each of those stories lists this PR's number in `prs:` - push
     that one-line front-matter edit right after opening the PR. -->

## What

<!-- Bullet-point summary of the changes and why they're needed.
     Link the backlog story (BITB-xxx / docs/BACKLOG_STORIES/) if one exists. -->

-

## Test plan

<!-- How a reviewer can verify this works — exact commands, and what you ran. -->

- [ ] Tests added/updated for changed behaviour (`make test`, `cd frontend && npm test`, `./gradlew test` as applicable)
- [ ] `make pre-commit` passes locally
- [ ]

## Migration checklist

<!-- Only fill this in if this PR adds or changes an Alembic revision
     (api/alembic/versions/**) -- delete the whole section otherwise.
     See docs/MIGRATION_GUIDELINES.md, "Locking & scale (Alembic revisions)". -->

- [ ] Docstring states lock level + duration at production scale (>=400k rows), or says "unknown"
- [ ] No table-rewriting DDL in the CI path (`ADD COLUMN ... STORED`, `ALTER COLUMN ... TYPE`, plain `DROP INDEX`/`CREATE INDEX` on a hot table, etc.)
- [ ] `SET LOCAL lock_timeout` / `statement_timeout` set inside the revision
- [ ] Backward-compatible with the currently-deployed app (Rule #7, expand/contract)
- [ ] `alembic downgrade -1` then `alembic upgrade head` run locally

## Notes

<!-- Optional: scope cuts, follow-ups deferred to another PR, migration or
     rollout steps, new dependencies/permissions and why. Delete if empty. -->
