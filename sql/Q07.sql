SELECT channel, SUM(visits) AS visits, SUM(funded) AS funded,
 ROUND(100.0*SUM(funded)/NULLIF(SUM(visits),0),2) AS conversion_pct
FROM Campaigns GROUP BY channel ORDER BY visits DESC
