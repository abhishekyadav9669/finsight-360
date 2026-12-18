SELECT region, SUM(borrowers) AS total_borrowers,
 SUM(CASE WHEN issued_loans > 1 THEN borrowers ELSE 0 END) AS repeat_borrowers
FROM Borrowers GROUP BY region ORDER BY 1
