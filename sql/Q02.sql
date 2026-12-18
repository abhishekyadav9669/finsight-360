SELECT d.month, SUM(a.approved) AS approved, SUM(a.decided) AS decided,
 ROUND(100.0*SUM(a.approved)/NULLIF(SUM(a.decided),0),2) AS approval_pct
FROM Applications a JOIN Dates d ON d.day=a.submitted
GROUP BY d.month HAVING SUM(a.applications)>0 ORDER BY 1
