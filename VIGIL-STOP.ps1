# Turn the VIGIL server OFF to stop paying for compute.
# Storage + the fixed IP stay (a few cents/day), so the same URL works when you start again.
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
$INSTANCE = "i-05c6c2b830800552d"
$REGION   = "us-east-1"
Write-Host "Stopping VIGIL server ($INSTANCE)..." -ForegroundColor Yellow
aws ec2 stop-instances --instance-ids $INSTANCE --region $REGION --output table
Write-Host ""
Write-Host "Stopping. Compute charges halt within ~1 minute." -ForegroundColor Green
Write-Host "To bring it back, run VIGIL-START.ps1" -ForegroundColor Cyan
Read-Host "Press Enter to close"
