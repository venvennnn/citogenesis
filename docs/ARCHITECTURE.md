# Architecture

cito times a Wikipedia phrase against the sources later attached to its sentence. The verdict is a suspicion about timing. It is computed in Cypher from the Relate graph, then shown as a swimlane.

## Pipeline

1. `wiki.py` calls the English Wikipedia API (`formatversion=2`, `maxlag=5`) and stores each response under `data/cache/wiki/`. `CITO_OFFLINE=1` reads that cache and errors on a miss.
2. `history.py` binary-searches the ordered revision list, then scans backward in windows of 50 because presence is not monotonic. A miss scans the whole range, so a short-lived insertion is still found.
3. `wikitext.py` splits sentences without breaking inside templates, links, or refs. A citation that sits against the preceding period stays with that sentence. `{{Citation needed}}` is not a source.
4. `dating.py` dates each cited URL from JSON-LD, Open Graph, a `time` element, an htmldate value whose year is actually in the page, the citation template, then the earliest Wayback capture. Wayback is an upper bound only: `published_epoch` stays null, so it cannot open a loop.
5. `fetch.py` allows only public http(s) addresses, re-checks redirects, caps the body at 5 MB, and caches HTML under `data/cache/http/`.
6. `cases.py` loads curated downstream works. Each one needs a URL, ISBN, or DOI. `cited_back_on_wikipedia: true` is rejected unless a cached revision contains that identifier.
7. `store.py` is the only module that opens Relate. It writes one `.rl` file with `MERGE`, replacing a claim's edges on each rewrite so a re-trace does not keep a citation that is no longer in the text.
8. `verdict.py` reads the named queries in `queries.py` and nothing else. Priority is missing article, claim not found, a source dated before the first appearance, a loop, an unsourced press repeat that was never cited back, then inconclusive.

## Dates

Every instant is an ISO-8601 string plus an integer epoch. A partial date is a window (`published_epoch` through `published_epoch_end`), not a guessed day. A loop requires the whole window to fall after the unsourced add and before the citing revision.

## API

FastAPI serves the built SPA from `cito/static` on the same origin. `POST /api/traces` is rate-limited and runs one trace per article title at a time. Trace progress is a `(:Trace)` node so a poll does not wait on the writer that is fetching revisions.
