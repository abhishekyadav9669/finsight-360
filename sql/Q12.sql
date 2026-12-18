WITH months AS (
 SELECT d.month,COALESCE(SUM(l.principal),0) AS issued
 FROM Dates d LEFT JOIN LoanFacts l ON l.issued=d.day GROUP BY d.month),
series AS (SELECT month,issued,LAG(issued) OVER(ORDER BY month) AS prior FROM months)
SELECT month,issued,prior,ROUND(100.0*(issued-prior)/NULLIF(prior,0),2) AS growth_pct FROM series ORDER BY month
