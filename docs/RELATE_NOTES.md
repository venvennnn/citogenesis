# Relate notes

Verified on 2026-12-11 against the installed binaries, not from memory of an older release.

## Install

CLI (the script checks the release signature and SHA-256, then writes `relate` to `~/.local/bin`):

```bash
curl -sSfL https://relatedb.ai/install.sh -o "${TMPDIR:-/tmp}/relate-install.sh"
bash "${TMPDIR:-/tmp}/relate-install.sh"
export PATH="$HOME/.local/bin:$PATH"
```

Installed version: `relate --version` → `Relate v1.6.0`.

Python package (import name is `relate`, distribution name is `relate-db`):

```bash
uv add relate-db
# or: pip install relate-db
```

Installed and imported: `relate-db==1.2.0`, `relate.__version__ == "1.2.0"`.

Agent skill, for this repo's coding agents:

```bash
relate skill install --agent cursor
```

That writes the skill under the agent's skill directory. `relate agent-context` prints the command index for the installed binary.

## Python API

```python
import relate

db = relate.Database(path="data/cito.rl")  # creates the file if missing
db.execute("MATCH (n) RETURN n", {"optional": "params"})
db.close()
```

| Call | Behaviour |
| --- | --- |
| `relate.connect(database="data/cito.rl", namespace="neo4j", read_only=False)` | PEP 249 connection. `execute` returns a `Cursor` of `Record` dicts. `autocommit` defaults to `True`. `commit()` returns a bookmark `relate:<n>` or `None`. |
| `relate.Database(path="data/cito.rl", namespace="neo4j", read_only=False)` | Engine handle. `execute(query, params)` returns `QueryResult` with `.data` (list of dicts), `.columns`, `.stats`, `.column_types`. |
| `with relate.connect(...) as conn` | Closes on exit. |

Parameters are `$name` with a dict (`paramstyle == "named"`). `None` binds to Cypher `NULL`.

## File extension and layouts

A path ending in `.rl` is a single-file store. A directory path is a directory store. `":memory:"` is in-process only. cito uses one `.rl` file so the evidence graph is a single committed artifact.

A file-backed store allows one writing open at a time, in this process or any other. A second open raises `relate.OperationalError` (`storage locked: <path>`). A `.rl` file cannot be opened read-only beside a writer (a directory store can). `Connection` and `Database` are thread-affine: a call from another thread raises `ProgrammingError` with `kind == "WrongThread"`.

## Transactions

`Database.supports_transactions()` is `True`.

```python
db.begin_transaction()
db.execute("...")
bookmark = db.commit_transaction()  # or db.rollback_transaction()
```

On a `Connection`, set `autocommit = False`, then `commit()` or `rollback()`. Each auto-commit statement commits on its own. `flush()` checkpoints a file store. `close()` checkpoints, then closes.

## Types used by cito

Properties accept string, int, float, bool, and lists of those. cito stores every instant as an ISO-8601 string (`ts` / `published`) **and** an integer Unix `epoch` / `published_epoch`. Comparisons in the verdict queries use the integers.

`datetime('2008-07-29T00:00:00Z')` works in this build and returns an aware `datetime.datetime`. `datetime(prop) > datetime('2000-01-01T00:00:00Z')` also works when `prop` is an ISO string. The verdict queries still compare `epoch` integers so a future build with a thinner temporal implementation keeps the same results.

## Cypher features that were checked

All of the following succeeded on `relate-db` 1.2.0 / Relate 1.6.0:

| Feature | Statement shape | Result |
| --- | --- | --- |
| `MERGE` | `MERGE (c:Claim {id:$id}) ON CREATE SET c.phrase = $p` | Works, including `ON CREATE SET`. |
| `NOT EXISTS {}` | `WHERE NOT EXISTS { MATCH (a)-[:CITES]->(:Source {name:'nope'}) }` | Works. |
| Variable-length paths | `MATCH (a)-[*1..6]->(s)` | Works. |
| `datetime()` | `RETURN datetime('2008-07-29T00:00:00Z')` | Works; value is an aware `datetime`. |
| `datetime()` comparison | `WHERE datetime(r.when) > datetime('2000-01-01T00:00:00Z')` | Works on an ISO string property. |
| Relationship type alternation | `(s)-[:ASSERTS\|REPEATS]->(c)` | Works. The loop and clearing queries in `cito/queries.py` use this form. |
| Uniqueness constraint | `CREATE CONSTRAINT claim_id IF NOT EXISTS FOR (c:Claim) REQUIRE c.id IS UNIQUE` | Works. `SHOW CONSTRAINTS` lists it as `NODE_PROPERTY_UNIQUENESS`. |
| Range index | `CREATE INDEX article_title IF NOT EXISTS FOR (a:Article) ON (a.title)` | Works. `SHOW INDEXES` reports `state: ONLINE`. |

Nothing in that list failed. No Cypher fallback to Bolt was required. `cito/store.py` still isolates every call so a Bolt driver could replace the body later.

`SHOW CONSTRAINTS` on a fresh `:memory:` database returns no rows until a constraint is created. Lookup indexes for nodes and relationships exist by default.

## Row cap and truncation

The Python client has no agent-mode row cap. `UNWIND range(1, 250) AS i RETURN i` returned 250 rows, and `QueryResult` has no `truncated` field. Bound every non-aggregate read with `LIMIT` anyway.

The CLI, under an agent harness, caps at 100 rows. The same `UNWIND range(1, 150)` with `relate --mode envelope` returned 100 rows and `"truncated": true`. Override with `--max-rows` when a person asks for more. cito does not depend on the CLI for verdicts.

## Serve (MCP / HTTP / Bolt)

```bash
relate serve --mcp stdio --database data/cito.rl --read-only
relate serve --bolt 7687 --http 7474 --database data/cito.rl
```

HTTP speaks the Neo4j Query API v2 shape. MCP tools and the read-only flag are documented in the README. A second process cannot open the `.rl` file while cito holds it for writing.
