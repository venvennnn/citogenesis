# cito — Citogenesis Hunter

Time a Wikipedia claim against the sources that were later attached to it.

## Use case

A claim can enter Wikipedia without a citation, get repeated by newspapers and books, and then be cited back to those repeats. The relationships that matter are dated: which revision added the phrase, whether that sentence had a citation, when each cited source was published, and which later revision attached the source. cito keeps those relationships in one graph and flags a **suspected** loop when the only known sources are newer than the unsourced edit and are cited after they were published.

## How it uses Relate

- Mode: single file
- Why this mode: the whole evidence graph is one file committed to the repo, so judges can open, query and diff it; re-running a trace merges into the same file.
- What the graph models: revisions, claims, sources, outlets and their dated relationships.

## Setup and run

Prerequisites: Python 3.11+, [uv](https://docs.astral.sh/uv/), and Node 22 if you rebuild the frontend. The committed store and `data/cache/` are enough for an offline run. The Relate CLI is optional; install notes are in `docs/RELATE_NOTES.md`.

```bash
uv sync --extra dev
make test
CITO_OFFLINE=1 uv run cito rebuild
CITO_OFFLINE=1 uv run cito serve
```

Open http://127.0.0.1:8000/traces/coati . `make demo` rebuilds the store from the cache and serves the same page. `docker compose up` serves it on port 8000 with `CITO_OFFLINE=1`.

Trace one claim against the network (the client sends `maxlag=5`, a descriptive User-Agent, and caches every response):

```bash
uv run cito trace "Coati" "Brazilian aardvark"
uv run cito suite run --offline
```

## Where the data lives

`data/cito.rl` (Relate store), `data/cache/` (raw API responses), `cases/` (curated cases with citations).

## Chart

The Coati trace, rebuilt offline from the cache. The dashed orange edge is the Bucks Free Press article (published 2013-02-20) cited by a later revision. The green edge is the New Yorker piece, whose fetched text debunks the nickname. Nodes with no publication date sit in the undated gutter and are not given a guessed year.

![Coati swimlane, with the orange cite-back edge and the green debunk edge](docs/coati-chart.png)

## Verdicts

| Verdict | Meaning |
| --- | --- |
| `LOOP_SUSPECTED` | The phrase was added without a citation, a cited source was published after that edit, that source was cited after publication, and no source dated before the edit is known. |
| `ECHO_NO_LOOP` | A press source repeats the claim and no cached revision cites it back. |
| `CLEAN` | A source for the claim is dated before the first appearance. |
| `UNCHECKABLE` | The article is missing or deleted. |
| `INCONCLUSIVE` | A date, the phrase, or the citation state is missing. |

Each verdict has a `reasons` list. The strongest result is a suspicion about timing. cito does not claim a loop is proven.

## Limitations

- The tool shows timing, not proof. A newspaper can share a source with Wikipedia without copying the article.
- A deleted article, or a history that the API will not return, is `UNCHECKABLE`.
- Paywalled and dead pages often have no publication date. A missing date stays null and the UI says unknown. A Wayback capture is only an upper bound and cannot by itself open a loop.
- Phrase matching is a normalised substring. A later rewrite that drops the exact phrase is a removal, not a continuation.

## Query the graph

With the server stopped (a `.rl` file has a single writer):

```bash
relate query --database data/cito.rl \
  "MATCH (r:Revision)-[a:ADDED]->(c:Claim) WHERE a.sourced = false RETURN c.phrase, r.revid, r.ts LIMIT 25"
```

MCP, read-only, for a coding agent:

```bash
relate serve --mcp stdio --database data/cito.rl --read-only
```

Sample question: "Which sources for the Coati claim were published after the unsourced add and cited by a later revision?"

## Licence

Apache-2.0. See `LICENSE`.

Repository topics: `relate`, `relate-neo4j-hackathon`.
