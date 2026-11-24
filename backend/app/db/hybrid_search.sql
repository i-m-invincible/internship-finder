-- SQLAlchemy text() binds. Array values contain normalized, deduplicated keys.
WITH params AS (
    SELECT websearch_to_tsquery('english', :query) AS english_q,
           websearch_to_tsquery('simple', :query) AS simple_q,
           CAST(:query_embedding AS vector(1536)) AS vec,
           CAST(:user_id AS uuid) AS uid,
           CAST(:locations AS text[]) AS cities,
           CAST(:skills AS text[]) AS wanted,
           CAST(:work_mode AS text) AS mode,
           CAST(:min_stipend_inr AS integer) AS floor_inr
), eligible AS NOT MATERIALIZED (
    SELECT i.* FROM internships i CROSS JOIN params p
    WHERE i.is_active AND (i.expires_at IS NULL OR i.expires_at > statement_timestamp())
      AND (p.floor_inr IS NULL OR i.stipend_min_inr >= p.floor_inr)
      AND (p.mode IS NULL OR i.work_mode = p.mode)
      AND (cardinality(p.cities) = 0 OR lower(i.location) = ANY(p.cities))
      AND (cardinality(p.wanted) = 0 OR jsonb_exists_any(i.skills_json, p.wanted))
      AND NOT EXISTS (SELECT FROM user_interactions h WHERE h.user_id = p.uid
                      AND h.internship_id = i.id AND h.event_type = 'dismiss')
), lexical AS (
    SELECT e.id, ts_rank_cd(e.search_tsv, p.english_q || p.simple_q) AS relevance
    FROM eligible e CROSS JOIN params p
    WHERE e.search_tsv @@ (p.english_q || p.simple_q)
    ORDER BY relevance DESC, e.id LIMIT 100
), semantic AS (
    SELECT e.id, e.embedding <=> (SELECT vec FROM params) AS distance
    FROM eligible e
    WHERE e.embedding IS NOT NULL AND (SELECT vec FROM params) IS NOT NULL
    ORDER BY distance LIMIT 100
), votes AS (
    SELECT id, 1.0 / (60 + row_number() OVER (ORDER BY relevance DESC, id)) AS vote
    FROM lexical
    UNION ALL
    SELECT id, 1.0 / (60 + row_number() OVER (ORDER BY distance, id)) FROM semantic
), fusion AS (
    SELECT id, sum(vote) AS rrf FROM votes GROUP BY id
)
SELECT e.id AS internship_id, e.title, e.company, e.location, e.work_mode,
       e.stipend_min_inr, e.stipend_max_inr, e.apply_url,
       CAST(f.rrf + 0.001 * least(3, (
           SELECT count(DISTINCT skill) FROM unnest(pref.skills) AS s(skill)
           WHERE jsonb_exists(e.skills_json, s.skill)
       )) + CASE WHEN EXISTS (
           SELECT FROM user_interactions h WHERE h.user_id = p.uid
             AND h.internship_id = e.id AND h.event_type = 'click'
       ) THEN 0.002 ELSE 0 END AS double precision) AS score
FROM fusion f JOIN internships e ON e.id = f.id
CROSS JOIN params p LEFT JOIN user_preferences pref ON pref.user_id = p.uid
ORDER BY score DESC, e.id
LIMIT CAST(:limit AS integer)
