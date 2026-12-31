<#
.SYNOPSIS
  Install Trioptix from this package on Windows (Docker Desktop).

.DESCRIPTION
  .\install.ps1                  asks a few questions, with sensible defaults
  .\install.ps1 -Reconfigure     asks them again for an installed copy (data is kept)
  .\install.ps1 -Yes [options]   no questions: the options given, then the defaults

  If Windows refuses to run the script, run it this once with:
    powershell -ExecutionPolicy Bypass -File .\install.ps1

.PARAMETER Mode
  local | network | public | own-cert | proxy  (see INSTALL.md)
#>
param(
    [switch]$Yes,
    [switch]$Reconfigure,
    [ValidateSet('', 'local', 'network', 'public', 'own-cert', 'proxy')][string]$Mode = '',
    [string]$HostName = '',
    [string]$Port = '',
    [string]$TrustedProxies = '',
    [string]$AdminEmail = '',
    [ValidateSet('', 'yes', 'no')][string]$Demo = '',
    [string]$SmtpHost = '',
    [string]$SmtpPort = '',
    [string]$SmtpUser = '',
    [ValidateSet('', 'yes', 'no')][string]$SmtpTls = '',
    [string]$MailFrom = ''
)
Set-Location $PSScriptRoot
. .\lib\common.ps1

$Interactive = (-not $Yes) -and [Environment]::UserInteractive -and -not [Console]::IsInputRedirected

function Ask([string]$Current, [string]$Question, [string]$Default) {
    if ($Current) { return $Current }
    if (-not $Interactive) { return $Default }
    $q = if ($Default) { "$Question [$Default]" } else { $Question }
    $a = Read-Host -Prompt $q
    if ($a) { $a } else { $Default }
}

Write-Note "Trioptix $script:Version installer"
Write-Note ''
Test-Docker

if ((Test-Path .env) -and -not $Reconfigure) {
    Write-Note 'Trioptix is already installed here (.env exists).'
    Write-Note '  To change its settings:     .\install.ps1 -Reconfigure'
    Write-Note '  To upgrade to this package: .\trioptix.ps1 upgrade'
    Write-Note '  To start it:                .\trioptix.ps1 start'
    exit 0
}

Import-Images

# --- How people reach it -----------------------------------------------------------------------
if (-not $Mode -and $Interactive) {
    Write-Note ''
    Write-Note 'How will people reach Trioptix?'
    Write-Note '  1) local     only on this computer (https://localhost:8443) - to try it out'
    Write-Note '  2) network   from other computers on your network, by this computer''s name or IP address'
    Write-Note '  3) public    on a public host name, with a free Let''s Encrypt certificate (ports 80, 443)'
    Write-Note '  4) own-cert  on a host name, with your own certificate files (port 443)'
    Write-Note '  5) proxy     behind a load balancer or reverse proxy that handles HTTPS'
    $choice = Ask '' 'Choose 1-5' '1'
    $Mode = switch ($choice) {
        { $_ -in '1', 'local' } { 'local' } { $_ -in '2', 'network' } { 'network' } { $_ -in '3', 'public' } { 'public' }
        { $_ -in '4', 'own-cert' } { 'own-cert' } { $_ -in '5', 'proxy' } { 'proxy' } default { Stop-WithError 'Choose 1 to 5.' }
    }
}
if (-not $Mode) { $Mode = 'local' }

$Bind = ''; $Proxies = $TrustedProxies
switch ($Mode) {
    'local' {
        $Port = Ask $Port 'HTTPS port' '8443'
        $HostName = 'localhost'; $Bind = '127.0.0.1'; $Site = 'localhost:8443'; $Tls = 'internal'; $Url = "https://localhost:$Port"
    }
    'network' {
        $HostName = Ask $HostName 'Name or IP address other computers use to reach this one' $env:COMPUTERNAME
        $Port = Ask $Port 'HTTPS port' '8443'
        $Bind = '0.0.0.0'; $Site = "${HostName}:8443"; $Tls = 'internal'; $Url = "https://${HostName}:$Port"
    }
    { $_ -in 'public', 'own-cert' } {
        $HostName = Ask $HostName 'Public host name, for example grc.example.com (it must point at this server)' ''
        if (-not $HostName) { Stop-WithError "A host name is needed for $Mode." }
        $Port = '443'; $Bind = '0.0.0.0'; $Site = $HostName; $Url = "https://$HostName"
        $Tls = if ($Mode -eq 'public') { 'acme' } else { 'files' }
    }
    'proxy' {
        $HostName = Ask $HostName 'Host name people type in the browser (the load balancer''s), for example grc.example.com' ''
        if (-not $HostName) { Stop-WithError 'A host name is needed for proxy mode.' }
        $Port = Ask $Port 'Plain HTTP port the load balancer connects to' '8443'
        $Bind = Ask '' 'Address to listen on (0.0.0.0 = all; 127.0.0.1 if the proxy runs on this computer)' '0.0.0.0'
        $Proxies = Ask $Proxies 'The load balancer''s addresses, as CIDR (space separated)' '10.0.0.0/8 172.16.0.0/12 192.168.0.0/16'
        $Site = 'http://:8443'; $Tls = 'off'; $Url = "https://$HostName"
    }
}
if ($HostName -notmatch '^[A-Za-z0-9.:-]+$') { Stop-WithError "The host name '$HostName' has characters a host name cannot have." }

New-Item -ItemType Directory -Force certs, backups | Out-Null
if ($Mode -eq 'own-cert' -and -not ((Test-Path certs\cert.pem) -and (Test-Path certs\key.pem))) {
    Write-Note ''
    Write-Note "Put your certificate in $(Join-Path (Get-Location) 'certs'):"
    Write-Note '  cert.pem  the certificate with its full chain'
    Write-Note '  key.pem   its private key'
    if ($Interactive) { Read-Host -Prompt 'Press Enter when they are there' | Out-Null }
    if (-not ((Test-Path certs\cert.pem) -and (Test-Path certs\key.pem))) { Stop-WithError 'certs\cert.pem and certs\key.pem are needed for own-cert mode.' }
}

# --- Demo data and mail ------------------------------------------------------------------------
$Demo = Ask $Demo 'Load the synthetic demo data (made-up companies, users and records to explore)? yes/no' $(if ($Mode -eq 'local') { 'yes' } else { 'no' })
$Demo = if ($Demo -match '^(y|yes|true|1)$') { 'yes' } else { 'no' }

if (-not $SmtpHost -and $Interactive) {
    Write-Note ''
    Write-Note 'Outgoing mail sends password resets, invitations and notifications.'
    Write-Note 'Leave the server empty to set it up later (notifications still show in the app).'
}
$SmtpHost = Ask $SmtpHost 'Mail server (SMTP host)' ''
$SmtpPassword = $env:TRIOPTIX_SMTP_PASSWORD
if ($SmtpHost) {
    $SmtpPort = Ask $SmtpPort 'Mail server port' '587'
    $SmtpUser = Ask $SmtpUser 'Mail user name (empty if none)' ''
    if ($SmtpUser -and -not $SmtpPassword -and $Interactive) { $SmtpPassword = Read-Secret 'Mail password' }
    $SmtpTls = Ask $SmtpTls 'Use STARTTLS? yes/no' 'yes'
    $MailFrom = Ask $MailFrom 'Send mail from address' "trioptix@$HostName"
}

# --- Write .env --------------------------------------------------------------------------------
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Set-EnvValue DJANGO_SECRET_KEY (New-RandomText 60)
    Set-EnvValue POSTGRES_PASSWORD (New-RandomText 32)
    Set-EnvValue DEMO_PASSWORD ('Demo-' + (New-RandomText 16))
    Set-EnvValue INTEGRATIONS_KEY (New-FernetKey)
}
Merge-EnvDefaults | Out-Null
Set-EnvValue TRIOPTIX_BIND $Bind
Set-EnvValue TRIOPTIX_PORT $Port
Set-EnvValue CADDY_SITE $Site
Set-EnvValue CADDY_TLS $Tls
Set-EnvValue APP_URL $Url
Set-EnvValue ORIGIN $Url
if ($Mode -eq 'local') { Set-EnvValue ALLOWED_HOSTS 'localhost,127.0.0.1,backend' }
else { Set-EnvValue ALLOWED_HOSTS ("$(($HostName -split ':')[0]),localhost,127.0.0.1,backend") }
Set-EnvValue CADDY_TRUSTED_PROXIES $(if ($Proxies) { $Proxies } else { '127.0.0.1/32' })
if ($Mode -in 'public', 'own-cert') { Set-EnvValue COMPOSE_FILE 'docker-compose.yml:docker-compose.public.yml' }
else { Set-EnvValue COMPOSE_FILE 'docker-compose.yml' }
Set-EnvValue COMPOSE_PATH_SEPARATOR ':'
Set-EnvValue DEMO_DATA_ENABLED $(if ($Demo -eq 'yes') { 'True' } else { 'False' })
if ($SmtpHost) {
    Set-EnvValue EMAIL_HOST $SmtpHost
    Set-EnvValue EMAIL_PORT $SmtpPort
    Set-EnvValue EMAIL_HOST_USER $SmtpUser
    Set-EnvValue EMAIL_HOST_PASSWORD $SmtpPassword
    Set-EnvValue EMAIL_USE_TLS $(if ($SmtpTls -match '^(y|yes|true|1)$') { 'True' } else { 'False' })
    Set-EnvValue DEFAULT_FROM_EMAIL $MailFrom
}
# Only the current user may read .env: it holds the secrets.
& icacls .env /inheritance:r /grant:r "$($env:USERNAME):F" *> $null

# --- Start -------------------------------------------------------------------------------------
Write-Note ''
Start-Stack

# --- The first administrator -------------------------------------------------------------------
$Generated = ''
if (-not (Test-UsersExist)) {
    Write-Note ''
    Write-Note 'Create the first administrator.'
    $AdminEmail = Ask $AdminEmail 'Administrator email' ''
    if ($AdminEmail) {
        $pass = $env:TRIOPTIX_ADMIN_PASSWORD
        while ($true) {
            if (-not $pass -and $Interactive) { $pass = Read-Secret 'Password (at least 12 characters; empty = generate one)' }
            if (-not $pass) { $pass = "$(New-RandomText 6)-$(New-RandomText 6)-$(New-RandomText 6)"; $Generated = $pass }
            if (New-FirstAdmin $AdminEmail $pass) { break }
            if (-not $Interactive) { Stop-WithError 'The administrator could not be created (see the message above).' }
            Write-Note 'Try another password.'
            $pass = ''; $Generated = ''
        }
    } else {
        Write-Note "No administrator created now: the first person to open $Url creates one."
    }
}

if ($Demo -eq 'yes') {
    Write-Note ''
    Write-Note 'Loading the demo data...'
    & docker compose exec -T backend python manage.py seed_demo
    if ($LASTEXITCODE -ne 0) { Write-Warn 'The demo data could not be loaded; try again later with .\trioptix.ps1 demo' }
}

# --- Done --------------------------------------------------------------------------------------
Write-Note ''
Write-Host "Trioptix $script:Version is running: $Url" -ForegroundColor Green
if ($AdminEmail) { Write-Note "  Administrator: $AdminEmail" }
if ($Generated) { Write-Note "  Generated password: $Generated   (shown once: write it down, then change it in the app)" }
if ($Demo -eq 'yes') {
    Write-Note '  Demo users: admin@, manager@, analyst@, auditee@, reader@demo.local'
    Write-Note "  Demo password: $(Get-EnvValue DEMO_PASSWORD)"
}
if ($Tls -eq 'internal') { Write-Note '  Your browser will warn about the certificate the first time: it is a local one (see INSTALL.md to trust it).' }
if (-not $SmtpHost) { Write-Note '  Mail is off: set it up later in .env (EMAIL_*), then .\trioptix.ps1 restart.' }
Write-Note ''
Write-Note 'Manage it with .\trioptix.ps1 (start, stop, status, logs, backup, restore, upgrade). See INSTALL.md.'
Write-Note 'The user guide is docs\trioptix-user-guide.pdf, and in the app under Help & docs.'
