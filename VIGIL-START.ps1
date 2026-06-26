# Turn the VIGIL server ON. The app containers auto-start on boot, so the site
# is back ~1-2 minutes after this finishes. The web address never changes.
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
$INSTANCE = "i-05c6c2b830800552d"
$REGION   = "us-east-1"
$URL      = "https://vigil-nu.duckdns.org"
Write-Host "Starting VIGIL server ($INSTANCE)..." -ForegroundColor Yellow
aws ec2 start-instances --instance-ids $INSTANCE --region $REGION --output table
Write-Host "Waiting for the server to boot..." -ForegroundColor Yellow
aws ec2 wait instance-running --instance-ids $INSTANCE --region $REGION
Write-Host ""
Write-Host "Server is ON. Give the app ~1-2 minutes to finish starting, then open:" -ForegroundColor Green
Write-Host "  $URL" -ForegroundColor Cyan
Write-Host "Login: admin@vigil.com" -ForegroundColor Cyan
Read-Host "Press Enter to close"
