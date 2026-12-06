# Finding small repositories: research and design decisions

Checked 6 December 2026. Primary documentation, repository metadata, and selected source files were read. Candidate projects were not installed or executed.

## The remembered packing tool

**Repopack is now Repomix.** The author announced the rename on 1 December 2024.
https://github.com/yamadashy/repomix/discussions/188

Repomix supports include/ignore filters, token accounting, line numbers, Secretlint checks, multiple output formats, and Tree-sitter compression. Compression removes implementation detail, so it is useful for architecture triage rather than proof of algorithmic correctness.
https://repomix.com/guide/command-line-options
https://repomix.com/guide/code-compress

Alternatives:

- **Gitingest**, MIT: Python ingest/ingest_async API returns a summary, directory tree, and content. It supports include/exclude patterns, branch/tag selection, file-size limits, and CLI output. https://github.com/coderamp-labs/gitingest
- **OneFileLLM**, MIT: aggregates repositories and other source types into structured XML; useful for mixed research packs, broader than needed for repository triage. https://github.com/jimmc414/onefilellm

A million-token dump is unnecessary for each candidate. Start with README/license/manifests, then selected implementation and representative tests. Record omissions and the immutable commit. The proposed 4–12k-token triage and 20–40k-token deeper inspection budgets are design choices, not measured optima; Jev's actual context limits must determine the final profiles.

## Existing discovery projects

| Project | Observed implementation | Gap for this request |
|---|---|---|
| [five0nit/brief2ship](https://github.com/five0nit/brief2ship) | Python CLI, GitHub plus package registries/local search, multiple queries and reciprocal-rank fusion, static inspection, explicit inconclusive decisions, evidence receipts; actual MIT LICENSE. 8 stars when checked. | GitHub provider requests page 1 for up to three variants. No explicit zero-star coverage or date sharding was found. A good integration candidate. |
| [fulvian/github-discovery](https://github.com/fulvian/github-discovery) | Multi-channel discovery, metadata/static screening, Repomix adapter, model assessment, star-neutral scoring. Source confirms stars do not alter value_score. 3 stars. | SearchChannel defaults to a 180-day push cutoff and excludes archived projects, losing old finished tools. README says MIT but no license file exists in the checked tree and GitHub reports license=null. Do not copy implementation code based only on the badge. |
| [chriscarrollsmith/github_repo_classifier](https://github.com/chriscarrollsmith/github_repo_classifier) | Bash composition of gh, Repomix, and llm. Searches several query variants and classifies a packed repository into JSON. 17 stars. | Low-star query is 1..20, missing zero; small fixed result samples, no date partitioning; stars are included in model prompts. README claims MIT but LICENSE.md is missing from the checked tree. The README also incorrectly credits Repomix to Simon Willison. |
| [shreeshjha/RepoScout](https://github.com/shreeshjha/RepoScout) | Rust CLI/TUI with multi-platform search, cache, semantic/discovery modes, and exports described in its README. | Deeper source-pack classification was not verified. RepoScout is already an existing project name. |
| [h-kod/github_search](https://github.com/h-kod/github_search) | Small Python CLI/TUI; explainable keyword score and cached searches. | Rank uses metadata plus stars/recency; does not establish implementation evidence. |
| [capuz/silentstars](https://github.com/capuz/silentstars) | Nightly directory for lesser-known projects. | Default stars 5..500 and recent-push filter omit the zero-star and historical cases requested here. |

Exact revisions examined:

- brief2ship: 1c6e4c7155c38fa76a8be05f418070d8be32ae1f
- github-discovery: 4024481761ca7b2691a6a447f30f2c6d4c967a99
- github_repo_classifier: feb15dca18f9e8eb85ae6313742d9a309ee99e37

Relevant source:
https://github.com/five0nit/brief2ship/blob/1c6e4c7155c38fa76a8be05f418070d8be32ae1f/src/brief2ship/discovery_providers.py
https://github.com/fulvian/github-discovery/blob/4024481761ca7b2691a6a447f30f2c6d4c967a99/src/github_discovery/discovery/search_channel.py
https://github.com/fulvian/github-discovery/blob/4024481761ca7b2691a6a447f30f2c6d4c967a99/src/github_discovery/scoring/value_score.py
https://github.com/chriscarrollsmith/github_repo_classifier/blob/feb15dca18f9e8eb85ae6313742d9a309ee99e37/search_repos.sh

**Decision:** retain the small missing orchestration layer in a separate repository, reuse GitHub CLI authentication, support existing pack/classifier ecosystems, and consider importing Brief2Ship receipts later. The implementation is original; no ambiguous-license upstream code was copied. It is incorrect to claim no equivalent discovery tools exist.

## Why basic GitHub searches miss things

Repository search and code search are different. Repository search defaults to name, description, and topics. Add in:readme to search README text; arbitrary implementation files still require code search.
https://docs.github.com/en/search-github/searching-on-github/searching-for-repositories

The REST search API returns up to 1000 results per query and at most 100 per page. Authenticated search normally allows 30 requests/minute; code search requires authentication and allows 10/minute. It exposes incomplete_results on a timeout and documents a separate repository-scope limit. A large result count does not mean the client can page through everything.
https://docs.github.com/en/rest/search/search

GraphQL search has the same 1000-result ceiling.
https://docs.github.com/en/graphql/reference/search

GitHub CLI's code search uses the legacy API engine. New website code-search regex features are not exposed there, and results can differ.
https://cli.github.com/manual/gh_search_code

The modern website code search is also non-exhaustive: only default branches; limited result pages; generated/binary/oversized files excluded; not all repositories indexed.
https://docs.github.com/en/search-github/github-code-search/about-github-code-search

## A better search procedure

1. Query short families of synonyms: desired result, workflow, and implementation clues. Newspaper examples: personal newspaper, printable digest, morning printer, RSS PDF, booklet, CUPS, WeasyPrint, Typst.
2. Sample zero-star, 1–20-star, 21–200-star and higher-star bands separately. Use stars for sampling coverage, never as a substitute for merit.
3. Search name/description/README; use code search separately for concrete dependencies and implementation clues.
4. Keep historical projects eligible. Old does not mean unusable; frequent commits do not prove quality.
5. Divide overbroad created-date windows into nonoverlapping ranges. Preserve API incompleteness and residual truncation.
6. Follow related-project links, authors' other repositories, package metadata, and forks with original changes.
7. Deduplicate by numeric repository identity.
8. Read source before proposing reuse. Do not execute discovery candidates.

Official CLI reference: https://cli.github.com/manual/gh_search_repos

During this research, low-star README queries found cruftbox/firstlight, peterjmartinson/screamsheet, diegomarino/pressedslip, drkpxl/morning-briefing and matt-w-horn/morningprint. Other candidate leads included falense/openpaper, joshbeckman/paperboy, sturker4/paperboy and Smengerl/goosepaper-addon. These names are discovery leads, not blanket quality endorsements.

## Jev assessment design

The historical model identifier typesafe/jev-1.14-20261014 is not assumed to remain available. The operator supplies the current model or JSON command adapter.

The initial task is high-recall relevance triage, not a universal code-quality score. The output distinguishes reuse, adapt, study, irrelevant, and insufficient_evidence. Stronger claims need included-file line references and quotes. Unknowns stay explicit. Stars are omitted from inference input.

The implementation checks JSON types and source quotes. It does not prove the model's semantic conclusions. Evaluate false negatives on a manually labelled set of useful <=20-star repositories before making classifier rejection automatic.

## Verification scope

The new CLI's tests cover partitioning, zero-star inclusion, partial-result preservation, cache budgets, safe source selection, SHA integrity, source-byte limits, classifier JSON exchange, evidence references, and output escaping. They are contract tests, not measurements of discovery recall.

A real network search, a real source-pack run, and any live Jev inference must be reported separately. No successful model call or real-world quality metric is implied by the fixture suite.

