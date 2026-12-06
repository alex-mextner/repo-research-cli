# Changelog

## 0.1.0 — 2026-12-06

Initial public release: diversified GitHub search, fair date partitioning and pagination,
explicit partial-coverage receipts, metadata shortlists with zero-star reservations,
bounded source packs, optional JSON classification, and Markdown reports.

The classifier validates citations against packed file lines. It does not execute
candidate code, prove runtime correctness, or assume that a historical Jev model is
still available.

Before merge, native review tightened CI provenance, source citation boundaries,
numeric reports and normalized metadata terms. The command-adapter input uses
`repo-research/classifier-input-v2`: each file exposes `numbered_content` with LF
line numbers and recomputed bounds. Raw source packs remain `pack-v1`.
