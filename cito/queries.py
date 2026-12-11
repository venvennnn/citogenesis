"""Named Cypher. Dates compare as epoch integers.

`published_epoch` is the start of the known window and `published_epoch_end`
is the end. A loop needs the whole window after the unsourced add and before
the citing revision, so a year-only date is not pinned to 1 January.
A Wayback upper bound leaves `published_epoch` null and cannot open a loop.
"""

LOOP = """
MATCH (r0:Revision)-[a:ADDED]->(c:Claim {id:$claim}),
      (s:Source)-[:ASSERTS|REPEATS]->(c),
      (r1:Revision)-[cite:CITES {for_claim:$claim}]->(s)
WHERE a.sourced = false
  AND s.published_epoch IS NOT NULL
  AND s.published_epoch_end IS NOT NULL
  AND r0.epoch < s.published_epoch
  AND s.published_epoch_end < r1.epoch
RETURN DISTINCT r0.epoch AS t0, r0.revid AS add_revid, s.id AS source_id,
       s.title AS source_title, s.url AS url, s.published AS published,
       s.published_epoch AS t1, s.published_epoch_end AS t1_end,
       r1.epoch AS t2, r1.revid AS cite_revid
ORDER BY r1.epoch
LIMIT 25
"""

CLEARING = """
MATCH (r0:Revision)-[:ADDED]->(c:Claim {id:$claim})
WITH c, min(r0.epoch) AS t0
MATCH (s:Source)-[:ASSERTS|REPEATS]->(c)
WHERE s.published_epoch_end IS NOT NULL AND s.published_epoch_end < t0
RETURN s.id AS id, s.title AS title, s.url AS url, s.published AS published,
       s.published_epoch_end AS published_end, t0
LIMIT 25
"""

ECHO = """
MATCH (s:Source)-[:REPEATS]->(c:Claim {id:$claim})
WHERE s.tier = 'press'
  AND NOT EXISTS { MATCH (:Revision)-[:CITES {for_claim:$claim}]->(s) }
RETURN s.id AS id, s.title AS title, s.url AS url, s.published_epoch AS epoch
LIMIT 25
"""

ADDS = """
MATCH (r:Revision)-[a:ADDED]->(c:Claim {id:$claim})
RETURN r.revid AS revid, r.ts AS ts, r.epoch AS epoch, r.user AS user,
       r.comment AS comment, r.source_url AS source_url, r.fetched_at AS fetched_at,
       a.sourced AS sourced, a.sentence AS sentence,
       a.before AS before_sentence, a.after AS after_sentence
ORDER BY r.epoch
LIMIT 25
"""

SOURCES = """
MATCH (s:Source)
WHERE (s)-[:ASSERTS|REPEATS|DEBUNKS]->(:Claim {id:$claim})
   OR (:Revision)-[:CITES {for_claim:$claim}]->(s)
OPTIONAL MATCH (s)-[rel:ASSERTS|REPEATS|DEBUNKS]->(:Claim {id:$claim})
OPTIONAL MATCH (s)-[:PUBLISHED_BY]->(o:Outlet)
RETURN s.id AS id, s.url AS url, s.title AS title, s.tier AS tier,
       s.published AS published, s.published_epoch AS epoch,
       s.published_epoch_end AS epoch_end, s.date_method AS method,
       s.date_confidence AS confidence, s.archive_url AS archive_url,
       s.fetched_at AS fetched_at, s.source_url AS source_url,
       type(rel) AS rel, rel.curated AS curated, o.name AS outlet
LIMIT 100
"""

CITES = """
MATCH (r:Revision)-[cite:CITES {for_claim:$claim}]->(s:Source)
RETURN r.revid AS revid, r.ts AS ts, r.epoch AS epoch, r.source_url AS source_url,
       r.fetched_at AS fetched_at, s.id AS source_id,
       s.title AS title, s.url AS url
ORDER BY r.epoch
LIMIT 50
"""

DEBUNKS = """
MATCH (s:Source)-[:DEBUNKS]->(c:Claim {id:$claim})
RETURN s.id AS id, s.title AS title, s.url AS url, s.published AS published,
       s.published_epoch AS epoch, s.date_confidence AS confidence
ORDER BY s.published_epoch
LIMIT 25
"""
