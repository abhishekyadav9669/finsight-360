// Create the text parameter ExportFolder before pasting this query.
let
    Folder = Folder.Contents(ExportFolder),
    Load = (name as text, types as list) as table =>
        let
            Data = Folder{[Name = name & ".csv"]}[Content],
            Raw = Csv.Document(Data, [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
            Headers = Table.PromoteHeaders(Raw, [PromoteAllScalars=true]),
            Expected = List.Transform(types, each _{0}),
            Checked = if Table.ColumnNames(Headers) = Expected then Headers
                      else error "Unexpected columns in " & name,
            Blanks = Table.ReplaceValue(Checked, "", null, Replacer.ReplaceValue, Expected),
            Typed = Table.TransformColumnTypes(Blanks, types, "en-US")
        in
            Typed,
    Tables = [
        Metadata = Load("Metadata", {{"snapshot", type text}, {"start_date", type date}, {"end_date", type date}, {"source_as_of", type date}, {"refreshed", type datetimezone}, {"currency", type text}, {"region", type text}, {"category", type text}, {"lender", type text}}),
        Funnel = Load("Funnel", {{"position", Int64.Type}, {"stage", type text}, {"sessions", Int64.Type}}),
        KPIs = Load("KPIs", {{"id", type text}, {"measure", type text}, {"value", type number}, {"unit", type text}, {"numerator", type number}, {"denominator", type number}, {"definition", type text}}),
        Repayments = Load("Repayments", {{"month", type text}, {"scheduled_INR", Currency.Type}, {"collected_INR", Currency.Type}}),
        Vintage = Load("Vintage", {{"cohort", type text}, {"loans", Int64.Type}, {"age_months", Int64.Type}, {"rate_pct", type number}}),
        Dates = Load("Dates", {{"day", type date}, {"month", type text}}),
        Products = Load("Products", {{"category", type text}}),
        Lenders = Load("Lenders", {{"lender", type text}}),
        Regions = Load("Regions", {{"region", type text}}),
        LoanFacts = Load("LoanFacts", {{"issued", type date}, {"category", type text}, {"region", type text}, {"lender", type text}, {"principal", Currency.Type}, {"tenure_months", Int64.Type}}),
        Applications = Load("Applications", {{"submitted", type date}, {"category", type text}, {"region", type text}, {"applications", Int64.Type}, {"approved", Int64.Type}, {"decided", Int64.Type}}),
        Installments = Load("Installments", {{"due", type date}, {"category", type text}, {"region", type text}, {"lender", type text}, {"scheduled_INR", Currency.Type}, {"collected_INR", Currency.Type}}),
        Aging = Load("Aging", {{"as_of", type date}, {"band", type text}, {"loans", Int64.Type}, {"active", Int64.Type}, {"overdue_INR", Currency.Type}, {"principal_INR", Currency.Type}}),
        Quality = Load("Quality", {{"check_name", type text}, {"count", Int64.Type}})
    ]
in
    Tables
