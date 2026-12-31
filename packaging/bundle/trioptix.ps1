<#
.SYNOPSIS
  Manage an installed Trioptix on Windows.

.DESCRIPTION
  .\trioptix.ps1 start | stop | restart | status | url | version
  .\trioptix.ps1 logs [SERVICE]         follow the logs (backend, frontend, huey, caddy, postgres)
  .\trioptix.ps1 check                  the production check: settings wrong for a server
  .\trioptix.ps1 backup [DIR]           database + evidence files, in backups\<UTC time> by default
  .\trioptix.ps1 restore DIR [--yes]    REPLACES all data with the backup in DIR
  .\trioptix.ps1 upgrade                after unpacking a newer package over this folder
  .\trioptix.ps1 demo                   load the synthetic demo data (needs DEMO_DATA_ENABLED=True)
  .\trioptix.ps1 admin EMAIL            create the first administrator (only while there is no user)
  .\trioptix.ps1 password EMAIL         set a new password for an account (a locked-out administrator)
  .\trioptix.ps1 uninstall [-DeleteData]

  Backup and restore run the package's shell scripts, through Git for Windows' sh.
#>
param(
    [Parameter(Position = 0)][string]$Command = '',
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest = @(),
    [switch]$DeleteData
)
Set-Location $PSScriptRoot
. .\lib\common.ps1

function Assert-Installed { if (-not (Test-Path .env)) { Stop-WithError "Trioptix is not installed in $(Get-Location) yet: run .\install.ps1" } }
function Invoke-Sh([string]$Script, [string[]]$ScriptArgs) {
    $sh = Find-Sh
    $env:MSYS_NO_PATHCONV = '1'
    & $sh $Script @ScriptArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

switch ($Command) {
    'start' { Assert-Installed; Test-Docker; Start-Stack; Write-Note "Trioptix is running: $(Get-EnvValue APP_URL)" }
    'stop' { Assert-Installed; & docker compose stop }
    'restart' { Assert-Installed; & docker compose up -d --wait --wait-timeout 300 --force-recreate; Write-Note "Restarted: $(Get-EnvValue APP_URL)" }
    'status' {
        Assert-Installed; & docker compose ps; Write-Note ''
        & docker compose exec -T backend python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready/').read().decode())" 2>$null
        if ($LASTEXITCODE -eq 0) { Write-Note "Ready: $(Get-EnvValue APP_URL)" } else { Write-Warn 'Not ready: see .\trioptix.ps1 logs backend' }
    }
    'url' { Assert-Installed; Get-EnvValue APP_URL }
    'version' { Write-Note "Trioptix $script:Version" }
    'logs' { Assert-Installed; & docker compose logs -f --tail=100 @Rest }
    'check' {
        Assert-Installed
        $out = & docker compose exec -T backend python manage.py check --deploy 2>&1 | ForEach-Object { "$_" } | Out-String
        $found = $out -split "`n" | Where-Object { $_ -match 'W\d{3}|HINT|no issues' }
        if ($found) { $found } else { Write-Note 'No findings.' }
    }
    'backup' { Assert-Installed; Invoke-Sh 'scripts/backup.sh' $Rest }
    'restore' {
        Assert-Installed
        if ($Rest.Count -lt 1) { Stop-WithError 'usage: .\trioptix.ps1 restore backups\<dir> [--yes]' }
        Invoke-Sh 'scripts/restore.sh' (@($Rest[0] -replace '\\', '/') + @($Rest | Select-Object -Skip 1))
    }
    'upgrade' {
        Assert-Installed; Test-Docker
        $running = & docker compose ps -q backend 2>$null
        if ($running) {
            Write-Note 'Backing up before the upgrade...'
            Invoke-Sh 'scripts/backup.sh' @("backups/before-$script:Version-$((Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'))")
        } else { Write-Warn 'Trioptix is not running, so no backup was made before the upgrade.' }
        Import-Images; Merge-EnvDefaults; Start-Stack
        Write-Note "Trioptix is now ${script:Version}: $(Get-EnvValue APP_URL)"
        Write-Note 'Old images can be removed with: docker image prune'
    }
    'demo' {
        Assert-Installed
        if ((Get-EnvValue DEMO_DATA_ENABLED) -ne 'True') { Stop-WithError 'Set DEMO_DATA_ENABLED=True in .env and run .\trioptix.ps1 restart first.' }
        & docker compose exec -T backend python manage.py seed_demo
        Write-Note "Demo users: admin@, manager@, analyst@, auditee@, reader@demo.local; password: $(Get-EnvValue DEMO_PASSWORD)"
    }
    'admin' {
        Assert-Installed
        if ($Rest.Count -lt 1) { Stop-WithError 'usage: .\trioptix.ps1 admin EMAIL' }
        if (Test-UsersExist) { Stop-WithError 'Users exist already: an administrator adds people under Administration > Users.' }
        $null = New-FirstAdmin $Rest[0] (Read-Secret 'Password (at least 12 characters)')
    }
    'password' {
        Assert-Installed
        if ($Rest.Count -lt 1) { Stop-WithError 'usage: .\trioptix.ps1 password EMAIL' }
        & docker compose exec backend python manage.py changepassword $Rest[0]
    }
    'uninstall' {
        Assert-Installed
        if ($DeleteData -or $Rest -contains '--delete-data') {
            Write-Note 'This deletes every record, evidence file and certificate of this Trioptix. It cannot be undone.'
            Write-Note 'Make a backup first if you may need them: .\trioptix.ps1 backup'
            if ((Read-Host -Prompt 'Type delete to go on') -ne 'delete') { Stop-WithError 'Nothing was deleted.' }
            & docker compose down -v
            Write-Note "Removed, with all data. The images remain: docker image rm trioptix-backend:$script:Version trioptix-frontend:$script:Version"
        } else {
            & docker compose down
            Write-Note 'Containers removed. The data is kept: .\trioptix.ps1 start brings it back.'
        }
    }
    default { Get-Help $PSCommandPath -Full | Out-String | Write-Host; exit 0 }
}
