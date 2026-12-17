WITH consent AS (
  SELECT user_id, greatest(agreed_at, now() - interval '30 days') AS since
  FROM app_consent WHERE kind='improve' AND version=%s AND withdrawn_at IS NULL
), shown AS (
  SELECT j.rubric_ver AS rule, j.prompt_ver AS prompt, i.id, last_action.action
  FROM consent c
  JOIN app_review_job j ON j.user_id=c.user_id AND j.kind='review' AND j.status='done'
  JOIN app_review_item i ON i.job_id=j.id AND i.user_id=c.user_id AND i.shown_at>=c.since
  LEFT JOIN LATERAL (
    SELECT action FROM app_review_reaction r
    WHERE r.item_id=i.id AND r.user_id=c.user_id AND r.job_id=j.id
      AND r.created_at>=i.shown_at AND r.action IN ('accepted','edited','rejected')
    ORDER BY r.created_at DESC, r.id DESC LIMIT 1
  ) last_action ON true
), flips AS (
  SELECT e.user_id, e.created_at, e.gap_ver, v.resume_id, t.ref, e.id
  FROM consent c JOIN app_gap_event e ON e.user_id=c.user_id AND e.created_at>=c.since
  JOIN app_gap_target t ON t.id=e.target_id AND t.user_id=c.user_id AND t.kind='job'
  JOIN app_resume_version v ON v.id=e.version_id AND v.user_id=c.user_id
  WHERE e.event='line_flip' AND e.gap_ver IS NOT NULL
), linked AS (
  -- Only recorded improvements before the application date. Same-day ordering is ambiguous.
  SELECT DISTINCT ON (a.id) f.gap_ver, a.reached, a.stage
  FROM flips f JOIN app_application a ON a.user_id=f.user_id AND a.resume_id=f.resume_id
    AND a.ref_kind='job' AND a.ref_id=f.ref
    AND a.applied_on > (f.created_at AT TIME ZONE 'Asia/Seoul')::date
    AND a.applied_on <= (now() AT TIME ZONE 'Asia/Seoul')::date
    AND a.created_at > f.created_at
  ORDER BY a.id, f.created_at DESC, f.id DESC
)
SELECT 'review' AS kind, rule, prompt, count(*) AS total,
  count(*) FILTER (WHERE action='accepted') AS accepted,
  count(*) FILTER (WHERE action='edited') AS edited,
  count(*) FILTER (WHERE action='rejected') AS skipped,
  0 AS progress, 0 AS offers
FROM shown GROUP BY rule,prompt
UNION ALL
SELECT 'gap', gap_ver, '', count(*), 0,0,0,0,0 FROM flips GROUP BY gap_ver
UNION ALL
SELECT 'application', gap_ver, '', count(*), 0,0,0,
  count(*) FILTER (WHERE reached IN ('doc_pass','test','interview','offer')),
  count(*) FILTER (WHERE reached='offer')
FROM linked GROUP BY gap_ver ORDER BY 1,2,3
