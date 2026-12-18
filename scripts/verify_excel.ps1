# Read the generated local report in an independent Excel instance, without saving.
param([Parameter(Mandatory=$true)][string]$Path)
$ErrorActionPreference = 'Stop'
$filePath = (Resolve-Path -LiteralPath $Path).Path
if ([IO.Path]::GetExtension($filePath) -ne '.xlsx') {throw 'Expected a generated XLSX report'}
$app = $null
$book = $null
try {
    $app = New-Object -ComObject Excel.Application
    $app.Visible = $false
    $app.DisplayAlerts = $false
    $app.EnableEvents = $false
    $app.AutomationSecurity = 3
    $app.AskToUpdateLinks = $false
    $book = $app.Workbooks.Open($filePath,0,$true)
    $sheet = $book.Worksheets.Item('KPI Summary')
    $app.CalculateFull()
    if ($book.Worksheets.Count -ne 7) {throw 'Expected seven worksheets'}
    foreach ($r in 16..20) {
        $computed = $sheet.Range("C$r").Value2
        $expected = $sheet.Range("D$r").Value2
        if (-not $sheet.Range("C$r").HasFormula) {throw "Missing formula in row $r"}
        if ($null -eq $expected -and $computed -eq "N/A") {continue}
        if ($null -eq $expected -or $computed -isnot [double] -or [math]::Abs($computed-$expected) -gt 0.005) {throw "Mismatch on row $r"}
        Write-Output "C$r OK ($computed)"
    }
    $source = $book.Worksheets.Item('Loan Pivot Input')
    $rowCount = $source.UsedRange.Rows.Count
    if ($rowCount -gt 1) {
        $report = $book.Worksheets.Add()
        $cache = $book.PivotCaches().Create(1, "'Loan Pivot Input'!R1C1:R${rowCount}C6")
        $pivot = $cache.CreatePivotTable($report.Range("A3"), "FundingCheck")
        $pivot.PivotFields("category").Orientation = 1
        $pivot.PivotFields("region").Orientation = 2
        $null = $pivot.AddDataField($pivot.PivotFields("principal"),"Issued INR",-4157)
        if (-not $pivot.RefreshTable()) {throw "Pivot refresh failed"}
        $app.CalculateFull()
        $body = $pivot.DataBodyRange
        $amount = $body.Cells.Item($body.Rows.Count,$body.Columns.Count).Value2
        $total = $sheet.Range("C2").Value2
        if ($amount -isnot [double] -or [math]::Abs($amount-$total) -gt 0.005) {throw "Pivot total mismatch"}
        if ($sheet.Range("B23").Value2) {
            $matrix = $sheet.Range("B24").CurrentRegion
            $grand = $matrix.Cells.Item($matrix.Rows.Count,$matrix.Columns.Count)
            if (-not $grand.HasFormula -or $grand.Value2 -isnot [double] -or [math]::Abs($grand.Value2-$total) -gt 0.005) {throw "Category matrix mismatch"}
        }
        Write-Output "PivotTable total verified ($amount)"
    } elseif ($sheet.Range("C2").Value2 -ne 0) {throw "Empty export has nonzero funding"}
    Write-Output "Excel $($app.Version) verified"
} finally {
    if ($book) {$book.Close($false)}
    if ($app) {$app.Quit()}
    foreach ($obj in @($grand,$matrix,$body,$pivot,$cache,$report,$source,$sheet,$book,$app)) {
        if ($obj) {[void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($obj)}
    }
}
