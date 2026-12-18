SELECT period_month, product, issue, SUM(complaints) AS complaint_count
FROM Complaints
GROUP BY period_month, product, issue
ORDER BY period_month, complaint_count DESC, product, issue
