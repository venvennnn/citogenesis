"""Constraints and indexes Relate 1.6.0 accepted in the spike."""

SCHEMA_STATEMENTS: tuple[str, ...] = (
    "CREATE CONSTRAINT case_id IF NOT EXISTS FOR (n:Case) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT article_id IF NOT EXISTS FOR (n:Article) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT revision_id IF NOT EXISTS FOR (n:Revision) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT claim_id IF NOT EXISTS FOR (n:Claim) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT source_id IF NOT EXISTS FOR (n:Source) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT outlet_id IF NOT EXISTS FOR (n:Outlet) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT trace_id IF NOT EXISTS FOR (n:Trace) REQUIRE n.id IS UNIQUE",
    "CREATE INDEX revision_revid IF NOT EXISTS FOR (n:Revision) ON (n.revid)",
    "CREATE INDEX revision_epoch IF NOT EXISTS FOR (n:Revision) ON (n.epoch)",
    "CREATE INDEX source_epoch IF NOT EXISTS FOR (n:Source) ON (n.published_epoch)",
)
