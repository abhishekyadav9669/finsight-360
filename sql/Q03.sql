SELECT d.month, SUM(i.scheduled_INR) AS scheduled, SUM(i.collected_INR) AS collected,
 ROUND(100.0*SUM(i.collected_INR)/NULLIF(SUM(i.scheduled_INR),0),2) AS collection_pct
FROM Installments i JOIN Dates d ON d.day=i.due GROUP BY d.month ORDER BY 1
