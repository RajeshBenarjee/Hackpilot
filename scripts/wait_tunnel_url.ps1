# Print the https URL a cloudflared quick tunnel logged to <logfile>; exit 1 after 90 s.
# Used by run-live.bat.
param([Parameter(Mandatory = $true)][string]$LogFile)
$deadline = (Get-Date).AddSeconds(90)
while ((Get-Date) -lt $deadline) {
    if (Test-Path -LiteralPath $LogFile) {
        $hit = Select-String -LiteralPath $LogFile -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' |
            Where-Object { $_.Matches[0].Value -notlike '*api.trycloudflare.com*' } |
            Select-Object -First 1
        if ($hit) { $hit.Matches[0].Value; exit 0 }
    }
    Start-Sleep -Milliseconds 500
}
exit 1
