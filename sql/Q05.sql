WITH funding AS (SELECT lender, SUM(principal) AS amount FROM LoanFacts GROUP BY lender),
shares AS (SELECT lender,amount,amount/NULLIF(SUM(amount) OVER(),0) AS share FROM funding)
SELECT lender, amount, share, SUM(share*share) OVER() AS hhi FROM shares ORDER BY amount DESC
