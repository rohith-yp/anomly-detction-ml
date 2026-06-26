# PERMANENTLY DELETE all VIGIL AWS resources so nothing can ever be billed.
# Use this only when you are completely done with the project. This cannot be undone.
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
$INSTANCE = "i-05c6c2b830800552d"
$REGION   = "us-east-1"
$EIP_ALLOC = "eipalloc-02b57a8e06e013ed3"
$SG       = "sg-03619416fb45f0742"
$KEY      = "vigil-key"

Write-Host "This will PERMANENTLY DELETE the VIGIL server, its disk, the fixed IP, firewall, and SSH key." -ForegroundColor Red
$c = Read-Host "Type DELETE to confirm"
if ($c -ne "DELETE") { Write-Host "Cancelled."; Read-Host "Press Enter to close"; exit }

Write-Host "Terminating server..." -ForegroundColor Yellow
aws ec2 terminate-instances --instance-ids $INSTANCE --region $REGION --output table
aws ec2 wait instance-terminated --instance-ids $INSTANCE --region $REGION
Write-Host "Releasing fixed IP..." -ForegroundColor Yellow
aws ec2 release-address --allocation-id $EIP_ALLOC --region $REGION
Write-Host "Deleting firewall..." -ForegroundColor Yellow
try { aws ec2 delete-security-group --group-id $SG --region $REGION } catch { Write-Host "SG delete will succeed once the instance fully detaches; re-run if needed." }
Write-Host "Deleting SSH key..." -ForegroundColor Yellow
aws ec2 delete-key-pair --key-name $KEY --region $REGION
Write-Host "Deleting billing budget..." -ForegroundColor Yellow
$acct = aws sts get-caller-identity --query Account --output text
try { aws budgets delete-budget --account-id $acct --budget-name vigil-credit-guard } catch {}
Write-Host ""
Write-Host "All VIGIL AWS resources deleted. Nothing will be billed going forward." -ForegroundColor Green
Read-Host "Press Enter to close"
