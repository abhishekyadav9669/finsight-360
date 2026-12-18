# Demo extracts · schema 1

The generator produces CSV input files for staging. External keys are local to one version. A future loader must map these to version-scoped UUIDs and convert currency to Decimal128 before publication.

| File | Grain and links |
|---|---|
| customers | One synthetic ID, region, signup date, age group, monthly income and existing debt in INR |
| lenders / loan_products | Fictional funding entities and terms. Annual rate is a fraction. |
| loan_applications | One request per application ID, customer and product reference. Pending decisions have no decision date. |
| loans | One disbursal per funded application, lender reference, INR principal and tenure in months |
| repayment_schedules | One loan and installment number. Amount due equals principal plus interest. |
| repayments | One allocation per payment ID. Multiple payments can belong to a schedule. |
| transactions | Mirrored disbursals and repayment entries. Never add these to repayments to measure collections. |
| campaigns | Synthetic channel, period and spend |
| website_sessions | UTC visits, campaign reference and pseudonymous visitor key. Customer link left empty. |
| website_events | ISO UTC event time, session, unique event key and one-based sequence |
| dirty_fixture | Isolated test CSV with seven intentional quality issues. Exclude from publication. |

Simulated assumptions include uniform incomes, sampled fixed rates, assigned decision counts, possible late or split payments and seasonal visits. The funnel is independent from loan contracts. Dates are business days in ISO calendar format without holiday adjustment. Manifest indices for dirty rows start at zero.
