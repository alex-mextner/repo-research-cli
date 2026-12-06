# repo-research

Find small public GitHub projects, read the important source files, and make an evidence-backed reuse decision. Zero-star projects are included. Repository code is never installed or executed during discovery or packing.

Python 3.11+, standard library only at runtime. MIT licensed.

## Why another layer?

The search and packing tools already exist: GitHub CLI, Repomix, Gitingest, Brief2Ship, and several repository classifiers. This project adds a narrow workflow: explicit low-star search bands, date partitioning around GitHub's result ceiling, coverage receipts, bounded source packs, and a replaceable JSON classifier. It does not replace GitHub's search index or claim exhaustive recall.

See [the research and reuse assessment](docs/research.md) for alternatives and source links. No upstream implementation code was copied.

The [live newspaper example](docs/live-example.md) records actual search counts,
cache usage, partial coverage, and static source-pack evidence.

## Install

```bash
python3 -m pip install .
repo-research --help
```

For a checkout without installation:

```bash
PYTHONPATH=src python3 -m repo_research --help
```

GitHub authentication uses an existing `gh` login or the `GH_TOKEN` / `GITHUB_TOKEN` environment variables. `--transport auto` uses environment-token HTTP when available, otherwise installed `gh`, otherwise unauthenticated HTTP. The GitHub host is fixed to github.com. Keys are never accepted as command-line values or written into reports or the cache.

## Search

```bash
repo-research plan --queries-file examples/morning-queries.json

repo-research search \
  --queries-file examples/morning-queries.json \
  --brief 'A personal printable newspaper, RSS and selected social updates, A5 booklet' \
  --max-requests 60 --max-pages 3 \
  --output runs/morning/search.json \
  --report runs/morning/search.md
```

Every query expands across `stars:0`, `stars:1..20`, `stars:21..200`, and `stars:>200`. Override with repeated `--star-band` arguments. An explicit `stars:` qualifier is preserved. README search is included unless an `in:` scope is supplied. Archived and older projects remain eligible: a finished useful script need not have recent commits.

The default date window starts at 2008-01-01. Use `--since` and `--until` to narrow it; do not put `created:` into the query itself. Windows with more than 1000 matches or `incomplete_results` are split into nonoverlapping date ranges. A one-day window that still exceeds 1000 is reported as partial and needs a narrower query or star band. The request budget and page ceiling always win.

Scheduling is fair across semantic queries: every query gets its first low-star probe before later star bands; additional pages and partitioned windows wait until the next round. A broad query cannot consume the entire budget recursively before later queries are attempted. A run permits 1–1000 network requests. Pagination duplicates, API timeouts, and changing result counts make coverage partial.

One worker is the default. `--workers 2` through `4` can process independent queries concurrently while sharing one paced request budget. Search requests are spaced at least 2.1 seconds with authentication and 6.1 seconds for unauthenticated HTTP. Rate-limit responses are retained as failures rather than retried indefinitely. Cached responses do not spend the run's request budget. Change `--cache-ttl` or use a fresh cache directory for fresher observations.

`complete` means the recorded query windows completed. It does not mean that all relevant GitHub repositories were found. The JSON records every attempted window, returned count, API incompleteness, failure, and candidate match. Retrieval rank is not a code-quality score.

## Remove obvious noise before reading source

```bash
repo-research shortlist runs/morning/search.json \
  --term newspaper --term broadsheet --term booklet --term print \
  --limit 30 --zero-star-min 10 \
  --output runs/morning/shortlist.json \
  --report runs/morning/shortlist.md
```

The inexpensive filter checks whole words in repository names, descriptions, and topics, retaining the exact matching fields and terms. It reserves up to ten slots for zero-star candidates that actually match. Stars never increase the metadata score. Repositories without matching metadata remain in the original search receipt: a sparse description is not evidence of an irrelevant implementation. This stage is deterministic and does not call a model. Choose source packs from the resulting shortlist before spending classifier tokens.

## Pack source evidence

```bash
repo-research pack joshbeckman/paperboy \
  --term print --term pdf --term layout \
  --max-files 30 --max-bytes 48000 \
  --output runs/morning/paperboy.pack.json \
  --text-output runs/morning/paperboy.pack.txt
```

Packing resolves a commit SHA, reads its Git tree, and fetches selected text blobs. Each blob's size and Git hash are checked. README, license, manifests, entry points, source, and representative tests are prioritized. Whole files are included or omitted; omitted files and reasons remain visible. The text export concatenates files with names, blob identities, and line numbers.

Dependencies, generated bundles, large lockfiles, binary formats, credential filenames, symlinks, and submodules are omitted. Common secret patterns cause a file to be omitted. These filters reduce accidental exposure; they are not a guarantee that every secret can be recognized. Source filenames are never extracted onto disk.

Packing stops immediately when its API request budget is exhausted. Diagnostic details are capped at 2000 omitted paths and 50 read errors, with aggregate counts and truncation flags retained. At most 20000 tree entries are considered; larger or API-truncated trees are explicitly partial.

Byte ceilings are hard bounds on included source content. `approximate_tokens` is only a byte/4 estimate; it is not a model-tokenizer guarantee. A file-count or byte limit makes the pack status partial. The classifier receives omissions so absence of a file cannot silently become evidence that a feature is missing.

Repomix is still a good option for deeper, operator-controlled inspection. This minimal packer avoids loading any candidate-supplied Repomix configuration or processor. It does not reimplement Repomix's language parsing or compression.

## Classify with Jev or another model

Classification is optional and runs only when explicitly requested. There is no hardcoded model or automatic paid fallback.

```bash
# OPENROUTER_API_KEY is already set in the environment.
# Choose an available model rather than relying on a historical model name.
repo-research classify runs/morning/paperboy.pack.json \
  --brief 'Find reusable primitives for an A5 personal newspaper' \
  --model "$REPO_RESEARCH_MODEL" \
  --max-input-bytes 100000 --max-output-tokens 1500 \
  --output runs/morning/paperboy.assessment.json
```

The built-in adapter calls an OpenAI-compatible chat-completions endpoint, defaulting to OpenRouter. The selected model must support JSON object output. `--endpoint` and `--api-key-env` are configurable. The historical Jev identifier is deliberately not a default; provider availability and the user's current deployment must be checked separately.

A local Jev adapter can instead use a trusted command configured by the operator:

```bash
repo-research classify runs/morning/paperboy.pack.json \
  --brief 'Personal newspaper printing' \
  --command-json '["/absolute/path/to/jev-json-adapter"]' \
  --output runs/morning/paperboy.assessment.json
```

The command receives one JSON envelope on stdin and must return one JSON object on stdout. It is invoked without a shell; its command is never read from the candidate repository. The API or command adapter has one bounded attempt. Raw error bodies and command stderr are not printed.

The envelope schema is `repo-research/classifier-input-v2`. Classifier files contain
`numbered_content` with LF source lines prefixed as `N:` instead of raw `content`.
Citations use at most 40 lines and a quote of at least 8 normalized characters; the line prefix is
not part of the quote. The same LF numbering is used for packing and validation.

Output fields are `disposition`, `relevance`, `confidence`, `summary`, `evidence`, `unknowns`, `useful_ideas`, and `license_assessment`. Dispositions are `reuse`, `adapt`, `study`, `irrelevant`, and `insufficient_evidence`. Every non-inconclusive decision must cite an included file and valid line range with a quote that actually occurs there. Invalid responses are rejected. Stars and retrieval rank are excluded from classifier input.

This verifies the existence of citations, not the truth of arbitrary model reasoning. Runtime behavior, test success, and production suitability still need targeted validation before adoption. The local command contract is tested; a live Jev result must be reported separately from that test.

## Reports and exit codes

```bash
repo-research report runs/morning/paperboy.assessment.json \
  --output runs/morning/paperboy.assessment.md
```

| Exit | Meaning                                                                           |
| ---: | --------------------------------------------------------------------------------- |
|    0 | Requested command completed within its recorded scope                             |
|    2 | Invalid input, unavailable dependency, failed API call, or invalid classification |
|    3 | A search or source pack was saved with explicit partial coverage                  |

Partial output is usable research evidence. It is not proof that no suitable project exists. There is no automatic publish, star, fork, install, test, or code-execution action against discovered repositories.

## Verification

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src
```

The checks cover zero-star discovery, nonoverlapping date partitioning, retained partial results, failed-response handling, cache budgets, source identity, omitted secrets and symlinks, bounded packing, classifier JSON round trips, evidence validation, and report escaping. Fixture tests measure these contracts, not real-world search recall.

Planned additions: direct Brief2Ship receipt import, incremental saved searches, tokenizer-specific context accounting, an evaluated Jev triage profile, and a manually labelled recall benchmark across new project briefs.
