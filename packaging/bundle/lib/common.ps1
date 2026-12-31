# Shared by install.ps1 and trioptix.ps1 (Windows PowerShell 5.1 or PowerShell 7).
# Dot-sourced from the package's root folder.

# Continue: Windows PowerShell 5.1 turns a program's stderr into errors, which Stop would make fatal.
# Every docker call checks $LASTEXITCODE instead.
$ErrorActionPreference = 'Continue'
$script:Version = if (Test-Path VERSION) { (Get-Content VERSION -Raw).Trim() } else { 'unknown' }
$script:Utf8 = New-Object System.Text.UTF8Encoding($false)

function Write-Note([string]$Text) { Write-Host $Text }
function Write-Warn([string]$Text) { Write-Host "Warning: $Text" -ForegroundColor Yellow }
function Stop-WithError([string]$Text) { Write-Host "Error: $Text" -ForegroundColor Red; exit 1 }

function Invoke-Compose {
    & docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($args -join ' ') failed" }
}

function Test-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Stop-WithError 'Docker is not installed. Install Docker Desktop: https://docs.docker.com/desktop/setup/install/windows-install/'
    }
    & docker info *> $null
    if ($LASTEXITCODE -ne 0) { Stop-WithError 'Docker is installed but not running. Start Docker Desktop and wait until it says it is running.' }
    & docker compose version *> $null
    if ($LASTEXITCODE -ne 0) { Stop-WithError "Docker Compose v2 is missing (the 'docker compose' command). Update Docker Desktop." }
}

function New-RandomText([int]$Length) {
    $chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'.ToCharArray()
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] ($Length * 2)
    $rng.GetBytes($bytes)
    $out = New-Object System.Text.StringBuilder
    foreach ($b in $bytes) {
        if ($b -lt 248) { [void]$out.Append($chars[$b % 62]) }   # 248 = 4 * 62: no bias
        if ($out.Length -eq $Length) { break }
    }
    if ($out.Length -lt $Length) { return $out.ToString() + (New-RandomText ($Length - $out.Length)) }
    $out.ToString()
}

function New-FernetKey {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
}

function Read-EnvLines { if (Test-Path .env) { [IO.File]::ReadAllLines((Resolve-Path .env), $script:Utf8) } else { @() } }
function Write-EnvLines($Lines) { [IO.File]::WriteAllText((Join-Path (Get-Location) '.env'), (($Lines -join "`n") + "`n"), $script:Utf8) }

function Get-EnvValue([string]$Key) {
    $line = Read-EnvLines | Where-Object { $_.StartsWith("$Key=") } | Select-Object -Last 1
    if ($line) { $line.Substring($Key.Length + 1) } else { '' }
}

function Set-EnvValue([string]$Key, [string]$Value) {
    $lines = [System.Collections.Generic.List[string]]::new()
    $done = $false
    foreach ($l in Read-EnvLines) {
        if ($l.StartsWith("$Key=")) { $lines.Add("$Key=$Value"); $done = $true } else { $lines.Add($l) }
    }
    if (-not $done) { $lines.Add("$Key=$Value") }
    Write-EnvLines $lines
}

function Merge-EnvDefaults {
    $have = @{}
    foreach ($l in Read-EnvLines) { if ($l -match '^([^#=]+)=') { $have[$Matches[1]] = $true } }
    $lines = [System.Collections.Generic.List[string]]::new()
    foreach ($l in Read-EnvLines) { $lines.Add($l) }
    $added = @()
    foreach ($l in [IO.File]::ReadAllLines((Resolve-Path .env.example), $script:Utf8)) {
        if ($l -match '^([^#=]+)=' -and -not $have.ContainsKey($Matches[1])) { $lines.Add($l); $added += $Matches[1] }
    }
    Write-EnvLines $lines
    if ($added) { Write-Note "New settings added to .env with their defaults: $($added -join ' ')" }
}

function Import-Images {
    foreach ($f in Get-ChildItem images -Filter *.tar.gz -ErrorAction SilentlyContinue) {
        Write-Note "Loading $($f.Name -replace '\.tar\.gz$', '')..."
        & docker load -q -i $f.FullName | Out-Null
        if ($LASTEXITCODE -ne 0) { Stop-WithError "Could not load $($f.Name). Is the file complete? Compare it with SHA256SUMS (Get-FileHash)." }
    }
    foreach ($img in 'trioptix-backend', 'trioptix-frontend') {
        & docker image inspect "${img}:$script:Version" *> $null
        if ($LASTEXITCODE -ne 0) { Stop-WithError "The image ${img}:$script:Version is missing: this package looks incomplete." }
    }
}

function Start-Stack {
    Write-Note 'Starting Trioptix (the first start takes a minute: the database is created)...'
    & docker compose up -d --wait --wait-timeout 300
    if ($LASTEXITCODE -ne 0) {
        Write-Warn 'Trioptix did not become healthy. The last log lines:'
        & docker compose logs --tail=30 backend caddy
        Stop-WithError 'Start failed. Fix what the log says, then run .\trioptix.ps1 start.'
    }
}

function Test-UsersExist {
    $out = & docker compose exec -T backend python manage.py shell -c "from iam.models import User; print(User.objects.exists())" 2>$null
    ($out | Select-Object -Last 1) -eq 'True'
}

function New-FirstAdmin([string]$Email, [string]$Password) {
    $env:ADMIN_EMAIL = $Email; $env:ADMIN_PASSWORD = $Password
    try {
        & docker compose exec -T -e ADMIN_EMAIL -e ADMIN_PASSWORD backend python manage.py bootstrap_admin | Out-Host
        $LASTEXITCODE -eq 0
    } finally {
        Remove-Item Env:ADMIN_EMAIL, Env:ADMIN_PASSWORD -ErrorAction SilentlyContinue
    }
}

function Read-Secret([string]$Prompt) {
    $s = Read-Host -Prompt $Prompt -AsSecureString
    [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
}

# A POSIX shell for the backup and restore scripts (Git for Windows has one).
function Find-Sh {
    $cmd = Get-Command sh -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in "$env:ProgramFiles\Git\bin\sh.exe", "${env:ProgramFiles(x86)}\Git\bin\sh.exe", "$env:LOCALAPPDATA\Programs\Git\bin\sh.exe") {
        if ($p -and (Test-Path $p)) { return $p }
    }
    Stop-WithError 'Backups need a POSIX shell. Install Git for Windows (https://git-scm.com/download/win), which brings one, and run this again.'
}
