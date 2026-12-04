# Local Windows/PowerShell check. Uses dedicated volumes; never uses the dev DB.
param([switch]$BuildOnly, [switch]$Stop)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$envPath = '.env.p19g.local'
if (-not (Test-Path $envPath)) {
    if ($Stop) { throw 'No local P19G environment found.' }
    $secret = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $mfa = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $db = [Guid]::NewGuid().ToString('N')
    @(
        'IMMO_DOMAIN=immo-check.example.invalid'
        "DJANGO_SECRET_KEY=$secret"
        "MFA_MASTER_KEY=$mfa"
        "POSTGRES_PASSWORD=$db"
        'POSTGRES_DB=immo_mali'
        'POSTGRES_USER=immo'
        'EMAIL_HOST=localhost'
        'EMAIL_HOST_USER=smoke'
        'EMAIL_HOST_PASSWORD=smoke'
        'DEFAULT_FROM_EMAIL=smoke@example.invalid'
        'CELERY_WORKER_CONCURRENCY=1'
        'BACKUP_RETENTION_DAYS=14'
        'SASPAY_LIVE_ENABLED=0'
        'WEB_PUSH_ENABLED=0'
    ) | Set-Content -Path $envPath -Encoding ascii
}
# Compose's explicit project name overrides the production project name.
$composeArgs = @('compose','-p','immo-mali-p19g-check','--env-file',$envPath,
    '-f','compose.production.yaml','-f','compose.production.smoke.yaml')
function Invoke-Compose {
    & docker @composeArgs @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed (exit $LASTEXITCODE)." }
}
if ($Stop) {
    Invoke-Compose down
    return
}
Invoke-Compose config --quiet
Invoke-Compose build
if ($BuildOnly) { return }
Invoke-Compose up -d --wait --wait-timeout 300
Invoke-Compose exec -T backend python -m pip check
Invoke-Compose exec -T backend python manage.py check --deploy --fail-level WARNING
Invoke-Compose exec -T backend python manage.py makemigrations --check --dry-run
Invoke-Compose exec -T backend python manage.py check_production_gateway
Invoke-Compose exec -T worker sh -c 'celery -A config inspect ping --destination "celery@$HOSTNAME" --timeout 10'
Invoke-Compose exec -T backup bash /ops/backup.sh health
Invoke-Compose --profile restore run --rm --no-deps --build restore-check restore-check latest
Invoke-Compose ps
Write-Host 'P19G local smoke check passed. Stop with: .\ops\check_production.ps1 -Stop'
