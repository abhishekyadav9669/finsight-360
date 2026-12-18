# Dataset decisions · 15 December 2026

Two source archives were downloaded directly from UCI, opened and profiled locally. The manifests give the SHA-256 of each archive and selected inner file. These checksums identify the initial download for future comparisons. They are not a publisher signature.

| Study | Selected file | Observed outcomes | Decision |
|---|---|---|---|
| Taiwan, credit defaults | default of credit card clients.xls, second row as header | 6,636 defaults and 23,364 non-defaults | G3 research only, next-month classification |
| Portugal, marketing | bank.zip → bank-full.csv, semicolon | 5,289 subscriptions and 39,922 negatives | G6 research only, separate pre-call experiment |

Both have zero empty cells and zero duplicate full rows. The credit table has 30,000 distinct client IDs, with 35 additional matches on all columns except ID. Do not infer identity from a match. At training time group identical predictor vectors before splitting, exclude ID, target, demographics and any future information, record the actual split sizes and compare performance against a dummy classifier. Never convert a credit score from this experiment to Indian loan eligibility.

For the marketing file, unknown job 288, education 1,857, contact 13,020 and previous outcome 36,959. Inspect previous contact indicators before imputing. Never sum these as distinct people. Remove duration, unobserved call-specific fields and current campaign outcome from pre-contact inputs. A stable client identifier is unavailable. Document repeat-caller risk and retain row order for holdout design. Report precision, recall, PR-AUC and calibration. Do not tune against the final test partition.

## Attribution and scope

- [Yeh, I. (2009). Default of Credit Card Clients. UCI](https://doi.org/10.24432/C55S3H).
- [Moro, S., Rita, P., & Cortez, P. (2014). Bank Marketing. UCI](https://doi.org/10.24432/C5K306).
- Both [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Files remain unchanged. Derived outputs include column statistics, label counts, duplicate checks and percentages.
- [CFPB](https://www.consumerfinance.gov/data-research/consumer-complaints/) selected for G5. Public use confirmed. Limit to product, issue, received date and response fields initially. No complaint file imported. Never export personal narratives.
- [RBI sectoral bank credit](https://rbi.org.in/Scripts/PublicationsView.aspx?id=23867) is aggregate context only. It cannot identify individual repayments. Verify reuse terms and series units before any import. No data.gov.in file approved yet.
- Competitor facts will need direct citations, dates, product, rate unit and conditions. No observations fabricated.
- DEMO-FIN and DEMO-WEB are generated locally. No public record is linked to an invented Indian borrower. Loan ledgers, web tracking and unusual transactions use simulation until suitable alternative sources meet all data contracts.
