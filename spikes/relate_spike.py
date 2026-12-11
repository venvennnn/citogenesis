"""Prove the relate-db single-file API. Run: python spikes/relate_spike.py"""

import relate

PATH = "spikes/spike.rl"

def main() -> None:
    db = relate.Database(path=PATH)
    db.execute(
        "CREATE (a:Article {title:$title, epoch:$epoch, seen:$seen, tags:$tags})"
        "-[:CITES {when:$when}]->(s:Source {name:$name, n:$n})",
        {
            "title": "Coati",
            "epoch": 1217289600,
            "seen": "2008-07-29T00:00:00Z",
            "tags": ["mammal", "claim"],
            "when": "2008-07-29T00:00:00Z",
            "name": "Independent",
            "n": 1,
        },
    )
    db.close()
    db = relate.Database(path=PATH)
    row = db.execute(
        "MATCH (a:Article)-[r:CITES]->(s:Source) WHERE a.title = $t "
        "RETURN a.seen AS seen, a.epoch AS epoch, r.when AS when, s.n AS n, a.tags AS tags",
        {"t": "Coati"},
    ).data
    assert row and row[0]["n"] == 1 and row[0]["tags"] == ["mammal", "claim"]
    db.execute("MERGE (c:Claim {id:$id}) ON CREATE SET c.phrase = $p", {"id": "x", "p": "phrase"})
    assert db.execute("MATCH (a:Article) WHERE NOT EXISTS { MATCH (a)-[:CITES]->(:Source {name:'nope'}) } RETURN a.title AS t").data
    assert db.execute("MATCH (a:Article)-[*1..6]->(s) RETURN s.name AS name").data[0]["name"] == "Independent"
    dated = db.execute("RETURN datetime($s) > datetime('2000-01-01T00:00:00Z') AS ok", {"s": row[0]["when"]}).data
    assert dated[0]["ok"] is True
    print("ok", row[0]["seen"], "rows_returned", len(db.execute("UNWIND range(1,250) AS i RETURN i").data))
    db.close()


if __name__ == "__main__":
    main()
