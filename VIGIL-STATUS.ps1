# Check whether the VIGIL server is running or stopped, and test the site.
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
$INSTANCE = "i-05c6c2b830800552d"
$REGION   = "us-east-1"
$URL      = "https://vigil-nu.duckdns.org"
$state = aws ec2 describe-instances --instance-ids $INSTANCE --region $REGION --query "Reservations[0].Instances[0].State.Name" --output text
Write-Host "Server state: $state" -ForegroundColor Cyan
if ($state -eq "running") {
  try {
    $ProgressPreference='SilentlyContinue'
    $h = Invoke-WebRequest -Uri "$URL/api/health" -UseBasicParsing -TimeoutSec 15
    Write-Host "Website: ONLINE (HTTP $($h.StatusCode)) -> $URL" -ForegroundColor Green
  } catch { Write-Host "Server is on but the app is still starting up. Wait a minute and re-check." -ForegroundColor Yellow }
}
Read-Host "Press Enter to close"
