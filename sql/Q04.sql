SELECT band, loans, active, overdue_INR FROM Aging
WHERE as_of=(SELECT MAX(as_of) FROM Aging) ORDER BY overdue_INR DESC
