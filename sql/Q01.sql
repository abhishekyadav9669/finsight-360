SELECT d.month, l.category, SUM(l.principal) AS disbursed
FROM LoanFacts l JOIN Dates d ON l.issued=d.day
GROUP BY d.month, l.category ORDER BY 1,2
