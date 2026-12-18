# Process-local settings for PowerShell 7 demo and QA sessions. Dot-source in a fresh shell.
$env:POWERSHELL_TELEMETRY_OPTOUT = '1'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:OTEL_SDK_DISABLED = 'true'
$env:NO_PROXY = '127.0.0.1,localhost,::1'
# Port zero is intentionally unusable. No forwarding service or certificate is installed.
$env:HTTP_PROXY = 'http://127.0.0.1:0'
$env:HTTPS_PROXY = $env:HTTP_PROXY
$env:ALL_PROXY = $env:HTTP_PROXY
$proxy = [System.Net.WebProxy]::new([Uri]$env:HTTP_PROXY, $false, [string[]]@('^https?://(127\.0\.0\.1|localhost|\[::1\])(:[0-9]+)?(/|$)'))
[System.Net.Http.HttpClient]::DefaultProxy = $proxy
[System.Net.WebRequest]::DefaultWebProxy = $proxy
if ($proxy.IsBypassed([Uri]'https://example.invalid') -or !$proxy.IsBypassed([Uri]'http://127.0.0.1:3000')) {
    throw 'Local proxy checks failed'
}
