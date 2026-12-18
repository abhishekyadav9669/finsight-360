# FinSight 360 | Power BI Desktop and Excel guide

Use the local analyst dashboard to set the period and select **Power BI data** under Portfolio reports. Extract the ZIP to a private folder. The supplied example covers 1 December 2024 through 1 December 2026, inclusive. The portfolio is synthetic and denominated in INR. The credit research data is excluded. This package contains CSV inputs and build instructions. No Desktop report has been verified.

## Load the 14 tables with one Power Query definition

1. Extract the portfolio ZIP to a dedicated folder. In Power BI Desktop, open Transform data and create a Text parameter named `ExportFolder` with the full folder path. Use the folder containing the CSV files directly.
2. Create a blank query named `FinSight`. In Advanced Editor replace its contents with [FinSight.pq](FinSight.pq). The result is a record containing 14 tables. Disable load for this helper query.
3. Create a blank query called `LoanFacts` with the formula `= FinSight[LoanFacts]`. Create the remaining references the same way for Metadata, Funnel, KPIs, Repayments, Vintage, Dates, Products, Lenders, Regions, Applications, Installments, Aging and Quality. Apply the changes and create the relationships in step 3 below.
4. The query expects exact column names and order, converts blank cells to null and reads dot-decimal amounts. To refresh, extract a complete new export to another folder, update the parameter and refresh. The import definition has a schema test. Execution in Power BI Desktop and the DAX visual checks are still pending.

## Manual import and relationships

1. In Power BI Desktop use Get Data, Text/CSV and Transform Data for each table. Use UTF-8, comma separator and first row as headers. Name each query after its filename without the extension. Use the same export for every table.
2. Use Date for Dates[day], LoanFacts[issued], Applications[submitted], Installments[due], Aging[as_of] and the two Metadata range fields. Keep month and cohort as YYYY-MM text. Use fixed decimals for money, whole numbers for counts, decimals for rates. Preserve blanks for unobserved cohorts. Disable automatic relationship detection and remove unintended joins.
3. Mark Dates as the date table on day. Create one-to-many, single-direction relationships from Dates[day] to issued, submitted, due and as_of. Join Products[category] and Regions[region] to the same fields on LoanFacts, Applications and Installments. Lenders[lender] filters LoanFacts and Installments only. Leave Metadata, KPIs, Repayments, Funnel, Quality and Vintage disconnected.
4. Use the printed range, snapshot and refresh time from Metadata as a subtitle. Each Aging row describes one band at one reporting cutoff, including loans issued before the selected window. Product, region and lender filters for Aging or Vintage must be set before export. Dates filter the observed rows. Changing a visual's date filter cannot recompute past decisions or payments at a new cutoff. Re-export for a different historical cutoff.
5. For a refresh, replace the entire CSV set from one new download in the same folder, then Refresh All. Compare KPI inputs before publishing or sharing any report.

## Measures

Create each expression separately. Format the two rate measures as percentages.

```dax
Total Disbursed = SUM(LoanFacts[principal])
Approved Applications = SUM(Applications[approved])
Decided Applications = SUM(Applications[decided])
Approval Rate = DIVIDE([Approved Applications], [Decided Applications])
Collected Against Dues = SUM(Installments[collected_INR])
Scheduled Due = SUM(Installments[scheduled_INR])
Collection Rate = DIVIDE([Collected Against Dues], [Scheduled Due])
Active Loans = VAR Cutoff = MAX(Aging[as_of]) RETURN CALCULATE(SUM(Aging[active]), Aging[as_of] = Cutoff)
Overdue = VAR Cutoff = MAX(Aging[as_of]) RETURN CALCULATE(SUM(Aging[overdue_INR]), Aging[as_of] = Cutoff)
Loans at Cutoff = VAR Cutoff = MAX(Aging[as_of]) RETURN CALCULATE(SUM(Aging[loans]), Aging[as_of] = Cutoff)
```

## Build and check

- Executive page. Add cards for Total Disbursed, Active Loans, Approval Rate and Collection Rate. Plot disbursal by Dates[month] in a column chart, rates by month in a line chart. Use the full range to match KPIs. Approval uses decided applications only. Collections are capped by scheduled obligation at the export cutoff.
- Repayment page. Put Aging[band] against Loans at Cutoff. Use Dates[month] and Overdue for a trend. Build a matrix with Vintage[cohort] on rows, age_months on columns and MAX(rate_pct) on values. The rate is already on a 0–100 scale. Blank cells are unobserved months. Do not add balances across snapshots.
- Customer and lender page. Set the same portfolio filters in **Borrowers** and download `Borrower_segments.csv`. Import it as `BorrowerSegments` and leave it disconnected because its rows already represent the selected filters and cutoff. Add a single-select slicer on `dimension` and a bar chart of distinct borrowers by `segment`. Show funded INR and on-time rate in a matrix. Borrowers can appear in multiple loan categories, so turn off distinct-borrower totals. For lender share, use `Lenders[lender]` on the axis and use the measure below. Compare funded amounts and shares with the **Lenders** page.
- Marketing page. In **Marketing → Acquisition** apply the intended date, channel and follow-up settings, then download the summary ZIP. Import `stages.csv` as `VisitorStages` and `campaigns.csv` as `Campaigns`. Keep them separate from portfolio facts. Plot `VisitorStages[visitors]` by `stage` in the order exported and compare the first and last stage totals with the app. Chart campaign entrants and funded visitors by `Campaigns[source]`. Use the estimated CAC measure below. Leave it blank for groups with unknown spend or no acquisitions. The core portfolio export's `Funnel` table counts sessions independently of loan filters.
- Data quality page. Put `Quality[check_name]` and `Quality[count]` in a table. Pending applications are a workflow state. Nonpositive disbursements and collections above scheduled dues are validation checks. For a trend, keep each `Quality.csv` with its `Metadata.csv` in a separate export folder. Add that export's `snapshot`, `end_date` and filter fields to the corresponding quality rows before appending repeat exports. Deduplicate by snapshot, end date, filters and check name. Plot counts by cutoff for a single check and an identical filter selection. Widening the date range changes the population.
- Full example targets. INR 298,891,000 disbursed, 1,153 active, approval 1,200 / 1,447 or 82.93%, collection 146,217,965.11 / 181,762,651.08 or 80.44%, overdue INR 35,153,333.15. Compare against KPIs.csv and run the verification script in the project README.

```dax
Lender Share = DIVIDE([Total Disbursed], CALCULATE([Total Disbursed], ALLSELECTED(Lenders[lender])))

Estimated CAC =
VAR Unpriced = COUNTROWS(FILTER(Campaigns, ISBLANK(Campaigns[spend])))
RETURN IF(Unpriced > 0, BLANK(), DIVIDE(SUM(Campaigns[spend]), SUM(Campaigns[acquired])))
```

Format Lender Share as a percentage and Estimated CAC as INR. The visitor export uses first-touch attribution and a 30-day follow-up. Keep its date range, channel and follow-up policy visible beside the visuals.

## Check the Excel report

The funding matrix starts at row 23 on KPI Summary. Each detail cell uses SUMIFS against Loan Pivot Input. Totals recalculate when Excel opens the workbook. A period without issues shows a message instead of an empty chart. The matrix is formula-based. Export again to include new regions or categories.

With Microsoft Excel installed, run the following in a Windows PowerShell window from the project directory. Use only a workbook generated by the local app.

```powershell
.\scripts\verify_excel.ps1 -Path "C:\Reports\FinSight_Funding.xlsx"
```

Replace the sample path with the report location. The checker opens a separate Excel instance, recalculates five reference formulas and builds a temporary native PivotTable for a populated report. It compares the pivot and matrix grand totals with M01 and closes without saving. Windows must allow Excel automation.

## Excel PivotTable

Open the matching workbook and select a populated cell in Loan Pivot Input. Use Insert, PivotTable, New Worksheet. Place category in Rows, region in Columns, and principal in Values with Sum and INR formatting. Optional lender goes in Filters. An unfiltered grand total should equal M01. Use Refresh after changing source data. The workbook supplies table inputs and two charts. A native PivotTable must be created in Excel. Recalculate formulas before comparing the examples in KPI Summary with column D.
