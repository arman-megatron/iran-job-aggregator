# Parallel development and integration checkpoints

Split related project work into independent streams when useful. A coordinating
maintainer owns the shared baseline, milestone scope, dependency decisions,
integration, and final review.

| Stream | Typical scope |
| --- | --- |
| Product and data | Source coverage, taxonomy, supply metrics, data quality |
| Design and UI/UX | Card previews, application action, responsive layout, editor usability |
| Backend | Release policy, durable queue, eligibility, journal and publisher logic |
| Infrastructure | Scheduling, deployment, backup/restore, health and reporting |

Use a verified main commit as the integration baseline. Work on separate
branches or isolated working directories; assign ownership of overlapping files.
Do not let multiple workers independently modify a production schedule,
credentials, editorial batch, or deployment. The maintainer reviews all changes
and gathers them into a coherent integration PR when dependencies and scope
allow.

## Test cadence

Develop related changes in meaningful batches. During development, use focused
checks where a defect would block the next task or risk data loss, incorrect
eligibility, duplicate publications, unintended destinations, exposure of
secrets, or a broken integration. A full test run is generally unnecessary after
each small edit. Record untested behavior and provisional design decisions.

At a milestone checkpoint, bring the workstreams together, review the combined
diff and run the complete CI suite against the exact PR head. Resolve failures
before merging. Main CI provides a final check for the integrated version.
Production-impacting changes still require suitable focused tests and any
needed isolated operational verification before activation. Do not shift these
controls to the end of the project.

Integration checkpoints should favor completed slices rather than an arbitrary
number of elapsed hours or lines changed. Keep larger refactors small enough
that a failing test can still be attributed and corrected. Do not turn a
successful unit test into a claim of live production verification.

## Production gates remain separate

- Backup and isolated recovery evidence from production is required before
  migrations. Local recovery drills on synthetic data are not this evidence.
- Publication settings, emergency stops and the journal must preserve expiry
  and duplicate protection. An uncertain Telegram send is never automatically
  replayed.
- New sources require authorization and verified application routes. Offline
  source analytics or design previews do not authorize a new source.
- Keep sample data synthetic in public tests and real review material private.

## Two-checkpoint integration mode

When sequential slices are closely related and both remain offline, keep the
first checkpoint as a reviewed staging boundary and the second as the
integration boundary. Run the required focused checks on risky changes before
using them as a dependency; write the associated tests within each slice.
Run the complete suite once on the combined PR after both slices, then verify
main CI after the SHA-checked merge. Do not merge intermediate untested
production-impacting work. If risk or interdependency grows, split the PR.

Coordinator responsibilities:

1. Verify main SHA, open PRs, and recent collector and health runs. Freeze the
   authorized source list, editorial batch, production schema and operational
   settings for a development-only milestone.
2. Assign separate file ownership and explicit handoff contracts. Start
   independent infrastructure, backend and analytics lanes; reuse available
   slots for UI, quality and architecture/review once dependencies are ready.
3. At checkpoint one, record file lists, test intentions, assumptions and
   blockers; do not activate or merge incomplete stages. At checkpoint two,
   reconcile the contracts and examine the combined diff for side effects.
4. Require the exact combined PR's Tests to pass, confirm main and head SHA
   before merge, verify main CI, and update the two project documents only
   using observed outcomes. Maintain a distinct record of live sends,
   eligible candidates and remaining queue; never trigger a replay to obtain
   evidence.

Parallel work here refers to development agents, not additional production
workers, scheduled collector runs, or increased sending concurrency.
