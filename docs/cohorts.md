# Borrower and lender analysis

Use **Borrowers** or **Lenders** in the portfolio workspace. Both read the active synthetic loan portfolio. Uploaded transactions and the UCI studies stay separate. Admin, analyst, risk and manager accounts with portfolio permission can open these views. Marketing and auditor accounts have no access.

## Borrowers

The period selects loans by their issue dates, including both endpoints. The borrower total counts each customer with an eligible loan once. A repeat borrower has at least two distinct funded loans across the portfolio by the end date, including earlier periods and other categories or lenders. The Loans tab retains its existing cumulative counts within its filters.

Choose a grouping in **Group by**. Selecting a category applies the same filter to the rest of the portfolio. Category counts can overlap because one borrower can have loans in several categories.

| Group | Calculation |
| --- | --- |
| Monthly income in INR | Below 25,000, then 25,000 to below 50,000, then 50,000 to below 1,00,000, then at least 1,00,000 |
| Debt to income | Existing monthly debt divided by monthly income. Breaks at 20%, 40% and 60% include the lower boundary of the next band. |
| Loan category | Product category on the funded application |

Missing or nonpositive income goes into Unknown for both bands. Missing or negative debt gives an unknown ratio. Only band names and aggregate counts are returned. These breakdowns describe simulated groups and are unsuitable for credit decisions.

## Lenders

The funding table orders lenders by issued principal. Click a lender to filter the trend, cohort performance and category matrix. Reset clears all filters. Missing lenders use Unknown and stay in the funding denominator.

The principal and average count each eligible loan once, independent of the number of payments. Cancelled, reversed, pending and rejected records are excluded. The Herfindahl-Hirschman Index (HHI) sums squared fractions of total funded principal before rounding. A single selected lender gives 1 when funding is positive. No loans give an empty state. The chart covers months with funding.

Both tabs compare on-time payments. The denominator counts installments due by the end date on the selected loans. Successful payments on or before each due date must cover the full installment to count in the numerator. Recent loans may have few or no installments due. The rate requires at least ten distinct borrowers with dues. Funding size and on-time rates are descriptive and do not estimate profits.

## Privacy and test scope

The manager view checks the selected cohort and each breakdown for at least ten distinct borrowers. It hides an extra group if one suppressed group could be reconstructed from the total. It withholds HHI for a partially hidden lender list and the whole matrix for sparse cells. Small repeat counts and their small complements are also hidden. The existing application cohort check can block a narrow manager filter before analysis starts. These controls do not guarantee anonymity across arbitrary overlapping queries.

The T14 tests use a hand-calculated fixture, the seeded MongoDB replica and a Chrome session. They check that funding of 100 and 300 yields shares of 25% and 75% and HHI of 0.625. Other cases cover split payments, previous and future loans, distinct counts, role access, small cells, expired snapshots and filtered totals.
