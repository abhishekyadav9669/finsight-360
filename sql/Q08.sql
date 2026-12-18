WITH flow AS (
 SELECT position, stage, sessions, LAG(sessions) OVER (ORDER BY position) AS previous_stage
 FROM Funnel)
SELECT stage, sessions, CASE WHEN previous_stage>0 THEN ROUND(100.0*sessions/previous_stage,2) END AS retained_pct
FROM flow ORDER BY position
