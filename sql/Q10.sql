SELECT as_of, SUM(principal_INR) AS outstanding, SUM(active) AS active FROM Aging GROUP BY as_of ORDER BY 1
