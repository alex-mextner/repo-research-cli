# Live example: a printable morning newspaper

Observed on 2026-12-06 against public GitHub repositories. This is an example of
the pipeline's accounting, not a measured recall benchmark or a list of vetted projects.

The seven queries in `examples/morning-queries.json` expanded to 28 searches across
the default star bands. The run used creation dates 2008-01-01 through 2026-12-06,
two workers, two pages per final window, and a budget of 16 new network requests.
It reused 48 cached responses from an earlier run.

| Observation                            |  Result |
| -------------------------------------- | ------: |
| Unique repositories retained           |    3439 |
| Repositories with zero stars           |    2149 |
| Completed windows                      |      27 |
| Windows split into smaller date ranges |      14 |
| Windows explicitly partial             |       9 |
| Windows stopped by the request budget  |       6 |
| Final search status                    | partial |

Metadata shortlisting with `newspaper`, `broadsheet`, `booklet`, and `print` found
243 matches. A 50-candidate shortlist with 15 reserved zero-star slots contained
32 zero-star projects. A match records the exact term and metadata field. It does
not establish that the repository implements the desired behavior; generic
printing tools and keyword-heavy descriptions can still match.

The full search also surfaced small projects such as
[OffScroll](https://github.com/offscroll/offscroll),
[kushluk](https://github.com/interzettel/kushluk), and
[morning-brief](https://github.com/lgoyal6/morning-brief). These are leads to inspect,
not automatic recommendations. The original search receipt preserves candidates
that the smaller metadata shortlist omits.

An independent source-pack request for
[joshbeckman/paperboy](https://github.com/joshbeckman/paperboy) read 8 selected text
files totaling 25015 bytes in 11 API requests at commit
`4e990ce78f82319aa1aa3bb285db639f57187939`. The pack observed MIT license metadata
and a license file. It includes prompt/configuration files as inert text; no
candidate code or configuration was executed.

The local JSON classifier command contract was exercised by a real subprocess
round trip, and quotes absent from the cited lines were rejected by automated checks.
No live Jev provider classification is claimed by this example.

## Reproduce

```bash
repo-research search --queries-file examples/morning-queries.json \
  --until 2026-12-06 --max-requests 16 --max-pages 2 --workers 2 \
  --output runs/morning/search.json

repo-research shortlist runs/morning/search.json \
  --term newspaper --term broadsheet --term booklet --term print \
  --limit 50 --zero-star-min 15 \
  --output runs/morning/shortlist.json
```

Results will change with GitHub's index, repository changes, and cache state. A
cold-cache run with the same network budget will retrieve fewer query windows.
