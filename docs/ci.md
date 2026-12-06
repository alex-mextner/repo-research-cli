# Project CI decisions

The repository is public. Dependency changes are checked by the SHA-pinned
[GitHub dependency-review action](https://github.com/actions/dependency-review-action)
against GitHub's dependency metadata. The job never checks out pull-request code,
loads pull-request configuration, or runs a package manager in a candidate tree.
It checks runtime, development, and unknown scopes and fails on high-severity or
critical advisories. This is a dependency-diff check; Dependabot alerts remain
enabled for later advisories affecting already merged dependencies.

The ordinary pull-request event verifies the initial workflow before the default
branch contains it. The base-branch pull-request-target event provides the trusted
copy on subsequent changes. The ordinary event is explicitly named
`dependency-review (preview)`; the trusted event retains `dependency-review`.
Both have read-only contents permission and no checkout.

CodeQL scans Python and workflow sources; its JavaScript matrix leg skips analysis
when the repository has no JavaScript source. The leftover-marker parser preserves
filenames with spaces and Unicode and keeps file headers separate from source
hunks. These three workflows are project-owned entries in `ci.known` in
`rig.yaml`. Their catalog `enabled: false` entries stop template regeneration;
the workflow files remain active. `leftover-grep` and the trusted dependency job
use the base branch and cannot run on the pull request that first adds them.
They are not claimed as completed checks for that initial pull request.

## Publication policy

The maintainer retired the generated `PR Checklist` and `review-threads` GitHub
status requirements, workflow files, and unused helper scripts. They are disabled
in `rig.yaml` and are not members of `ci.known`. The ruleset is reconciled with
`rig apply commit --only github,ci` before merging. The observed initial ruleset
readback retained pull-request conversation resolution, force-push protection,
and branch deletion protection, and listed neither retired status context.

Acceptance evidence and automated review quorum are checked by the maintainer's
installed `gh ship --task <issue>` workflow. Those local gates are not enforced
by GitHub's web merge button. Pull-request-body checkboxes are guidance; no
server-side checklist job enforces them. The actual build, type, lint, dependency,
secret-scan and CodeQL workflows remain in place, and `gh ship` checks registered
CI results before an ordinary merge. No admin bootstrap or CI-skip approval is
needed after the scoped policy reconciliation.

Changes from native review are recorded in the pull request. This document does
not claim the retired checks passed, nor that every active workflow ran on the
initial pull request.
