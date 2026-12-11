# Wait until <url> answers (any HTTP status counts), up to <seconds>. Exit 1 on timeout.
# Used by run-live.bat / run-fake.bat before opening the browser.
param([Parameter(Mandatory = $true)][string]$Url, [int]$Seconds = 180)
$deadline = (Get-Date).AddSeconds($Seconds)
while ((Get-Date) -lt $deadline) {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 5 | Out-Null
        exit 0
    } catch {
        if ($_.Exception.Response) { exit 0 }  # 401 etc.: the server is up
    }
    Start-Sleep -Seconds 2
}
exit 1
