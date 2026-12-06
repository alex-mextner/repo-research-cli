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

CodeQL includes Python as well as workflows and the small JavaScript gate helper.
The leftover-marker parser preserves filenames with spaces and Unicode and keeps
file headers separate from source hunks. These three workflows are project-owned
entries in `ci.known` in `rig.yaml`. Their catalog `enabled: false` entries stop
template regeneration; the actual active workflows and their checks remain in place.
The other standard Rig gates continue to be managed normally.

No review, secret-scan, conversation-resolution, acceptance, or CI requirement was
waived to publish this project. Changes from native review are recorded in the
pull request and focused regression checks.
