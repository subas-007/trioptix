# Installing Trioptix @VERSION@

Trioptix is a governance, risk and compliance (GRC) platform that you host yourself. This package
holds everything needed to run it: the application, ready to start, an installer, a management
command and the user guide (`docs/trioptix-user-guide.pdf`).

- [1. What you need](#1-what-you-need)
- [2. Choose how people will reach it](#2-choose-how-people-will-reach-it)
- [3. Install](#3-install)
- [4. First sign-in](#4-first-sign-in)
- [5. Day-to-day management](#5-day-to-day-management)
- [6. Backups](#6-backups)
- [7. Upgrading](#7-upgrading)
- [8. Changing settings](#8-changing-settings)
- [9. Troubleshooting](#9-troubleshooting)
- [10. Uninstalling](#10-uninstalling)
- [11. What is in this package](#11-what-is-in-this-package)

## 1. What you need

| | To try it | For a team |
|---|---|---|
| Computer | any recent laptop | a server or virtual machine |
| Operating system | Windows 10/11, macOS or Linux | Linux (Ubuntu 22.04+, Debian 12+, RHEL 9+ or similar) |
| Memory | 4 GB free | 8 GB |
| Disk | 5 GB free | 20 GB, plus room for evidence files and backups |
| Processor | 2 cores | 4 cores |
| Software | Docker Desktop | Docker Engine 24+ with the Compose plugin |

**Docker** runs the application's parts in containers:

- Windows and macOS: install [Docker Desktop](https://docs.docker.com/get-docker/) and start it.
  On Windows, keep the default (WSL 2) setting.
- Linux: install [Docker Engine](https://docs.docker.com/engine/install/) and the
  `docker-compose-plugin` package. Then let your user run it (`sudo usermod -aG docker $USER`, log
  out and in again), or run the commands below with `sudo`.

Check that it works: `docker compose version` should print a version (2.20 or later).

**Internet access** is needed during installation to download PostgreSQL and Caddy (about
150 MB), unless you have the **offline** package (`trioptix-@VERSION@-offline`), which includes
them. Once installed, Trioptix needs no internet access, except to obtain a public certificate in
the `public` mode, and for mail or integrations you set up.

## 2. Choose how people will reach it

The installer asks this first. You can change it later (section 8).

| Mode | Choose it when | Address people use | Certificate |
|---|---|---|---|
| **local** | you want to try Trioptix on your own computer | `https://localhost:8443` | a local one; the browser warns once |
| **network** | colleagues on your office network or VPN use it, with no public name | `https://<computer name or IP>:8443` | a local one; each browser warns once (or trust it, section 9) |
| **public** | the server has a public host name, such as `grc.example.com` | `https://grc.example.com` | free, from Let's Encrypt, renewed automatically |
| **own-cert** | your organisation issues its own certificates | `https://grc.example.com` | yours, in `certs/` |
| **proxy** | a load balancer or reverse proxy in front handles HTTPS | the proxy's address | on the proxy |

For **public**: first point the host name's DNS record at the server, and open ports **80 and
443** in its firewall. Let's Encrypt checks both before it issues the certificate.

For **own-cert**: have the certificate (with its full chain) and its private key ready as two PEM
files. The installer tells you where to put them.

For **proxy**: point the proxy at the server's port 8443 (plain HTTP), and have it add the
visitor's address to `X-Forwarded-For` (most do). The installer asks for the proxy's addresses so
that sign-in limits apply per visitor, not to everyone at once.

## 3. Install

Unpack the package and run the installer from its folder.

**Linux and macOS**

```sh
tar xzf trioptix-@VERSION@.tar.gz
cd trioptix
./install.sh
```

**Windows** (PowerShell)

1. Right-click `trioptix-@VERSION@.zip`, choose **Extract All**, and open the `trioptix` folder.
2. In the folder, click the address bar, type `powershell` and press Enter.
3. Run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```

The installer:

1. checks Docker, and loads the application images (a minute or two);
2. asks how people will reach Trioptix (section 2), and the host name or port if the mode needs
   them;
3. asks whether to load the **demo data**: made-up companies, users and records to explore. Say
   yes to try it out, and no on a server that will hold real data;
4. asks for the **mail server** (SMTP). Mail sends password resets, invitations and notifications.
   Leave it empty to set it up later; notifications still appear in the app;
5. writes the settings to `.env` with new random secrets, and starts Trioptix;
6. asks for the **first administrator's** email and password (at least 12 characters). Leave the
   password empty to have one generated: it is shown once. The password is not stored in `.env`;
7. prints the address to open.

Each question has a default in brackets: press Enter to take it.

**Without questions** (for scripts and automated servers), give the answers as options:

```sh
TRIOPTIX_ADMIN_PASSWORD='a-long-password' ./install.sh --yes --mode public \
  --host grc.example.com --admin-email admin@example.com --demo no \
  --smtp-host smtp.example.com --smtp-user trioptix --mail-from grc@example.com
```

The mail password comes from `TRIOPTIX_SMTP_PASSWORD`. On Windows the options are
`-Yes -Mode public -HostName grc.example.com -AdminEmail ... -Demo no -SmtpHost ...`.
`./install.sh --help` lists them all.

## 4. First sign-in

1. Open the address the installer printed.
2. In the **local** and **network** modes the browser warns that the connection is not private.
   That is expected: the certificate was made by this installation, not by a public authority.
   Choose **Advanced**, then **Continue** (or **Proceed**). Section 9 shows how to trust it so the
   warning stops.
3. Sign in as the administrator you created. If you skipped that step, the first page asks you to
   create the administrator account.
4. Follow the user guide's **Getting started** chapter: set up your organisation's domains, invite
   people, and load the frameworks you work with. The guide is in `docs/trioptix-user-guide.pdf`
   and, inside the app, under **Help & docs**.

With the demo data loaded, you can also sign in as `admin@demo.local`, `manager@demo.local`,
`analyst@demo.local`, `auditee@demo.local` or `reader@demo.local`. The installer printed their
password; it is `DEMO_PASSWORD` in `.env`.

## 5. Day-to-day management

Use the `trioptix` command in the package folder. On Windows, use `.\trioptix.ps1` with the same
commands.

| Command | Does |
|---|---|
| `./trioptix status` | shows each part and whether Trioptix is ready |
| `./trioptix stop` / `start` / `restart` | stops, starts, restarts (after changing `.env`) |
| `./trioptix logs [backend]` | follows the logs (Ctrl+C to stop) |
| `./trioptix url` | prints the address |
| `./trioptix check` | lists settings that are fine on a laptop and wrong on a server |
| `./trioptix backup` | makes a backup (section 6) |
| `./trioptix restore <folder>` | restores a backup |
| `./trioptix upgrade` | installs a newer package (section 7) |
| `./trioptix password <email>` | sets a new password for an account, for example a locked-out administrator |
| `./trioptix demo` | loads the demo data (with `DEMO_DATA_ENABLED=True`) |
| `./trioptix uninstall` | removes Trioptix (section 10) |

Trioptix starts again by itself when the computer or Docker restarts.

## 6. Backups

```sh
./trioptix backup                          # into backups/<date and time>/
./trioptix backup /srv/backups/today       # or a folder you choose
```

A backup holds the database, every evidence file and a manifest of the version that made it.
Trioptix keeps running while it is made.

**Encrypt your backups.** Without a passphrase a backup holds every record in clear. Put a
passphrase of at least 12 characters in a file only you can read, and name the file:

```sh
BACKUP_PASSPHRASE_FILE=/root/trioptix-backup.pass ./trioptix backup
```

Keep the passphrase apart from the backups, for example in a password manager: without it a
backup cannot be restored, and nobody can recover it. Keep a copy of `.env` apart as well: its
`INTEGRATIONS_KEY` opens the stored connection secrets and is not in the backup.

**Restore** replaces everything with the backup. It checks the backup first, then asks you to
type `restore`:

```sh
./trioptix restore backups/20270115T020000Z
BACKUP_PASSPHRASE_FILE=/root/trioptix-backup.pass ./trioptix restore backups/20270115T020000Z
```

**Schedule backups** with the server's scheduler. A daily cron line at 02:00:

```
0 2 * * * cd /opt/trioptix && BACKUP_PASSPHRASE_FILE=/root/trioptix-backup.pass ./trioptix backup /srv/backups/$(date -u +\%F)
```

Copy backups to another machine or storage, and delete old ones on a schedule too. On Windows,
backup and restore need [Git for Windows](https://git-scm.com/download/win) (it brings the shell
they run in); schedule them with Task Scheduler.

## 7. Upgrading

1. Download the newer package.
2. Unpack it **over the installed folder**: its files replace the old ones, and your `.env`,
   `certs/` and `backups/` stay.

   ```sh
   tar xzf trioptix-<new version>.tar.gz -C /opt      # the folder that holds trioptix/
   cd /opt/trioptix
   ./trioptix upgrade
   ```

   On Windows, extract the zip to the same place and answer **Replace** when asked, then run
   `.\trioptix.ps1 upgrade`.

`upgrade` makes a backup first (in `backups/before-<version>-...`), loads the new images, adds any
new settings to `.env` with their defaults, and restarts. To encrypt that backup, run it as
`BACKUP_PASSPHRASE_FILE=/root/trioptix-backup.pass ./trioptix upgrade`. The database is updated as Trioptix
starts. To go back, unpack the previous package again and restore the backup it made:
database updates are not undone in place.

## 8. Changing settings

Settings live in `.env` in the package folder. It holds secrets: only its owner can read it.

- **Change the mode, host name, port, demo data or mail** by answering the questions again:
  `./install.sh --reconfigure`. Your data is kept.
- **Or edit `.env`** and run `./trioptix restart`. The groups are explained in the file itself.

| To | Set |
|---|---|
| set up mail later | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` |
| allow larger evidence files | `ATTACHMENT_MAX_SIZE_MB` (25 by default) |
| sign people out sooner or later | `AUTH_TOKEN_TTL` (seconds) |
| send logs to a collector | `LOG_FORMAT=json` |
| monitor with Prometheus | `METRICS_TOKEN` (32+ random characters), then scrape `/api/health/metrics/` |
| publish events to Kafka | `KAFKA_BOOTSTRAP_SERVERS` and the `KAFKA_*` settings |

Do not change `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` or `INTEGRATIONS_KEY` on an installation
in use: the database was created with the password, and stored secrets were sealed with the key.

**Before going live with real data**, run `./trioptix check`. It lists, for example, demo data
left on or mail not set up.

## 9. Troubleshooting

**The browser warns about the certificate** (local and network modes). To stop the warning, trust
the installation's own certificate authority on each computer that uses Trioptix:

```sh
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt trioptix-root.crt
```

Then open `trioptix-root.crt`. On Windows, choose **Install Certificate**, then **Local
Machine**, then **Trusted Root Certification Authorities**. On macOS, add it to the System
keychain in **Keychain Access** and mark it **Always Trust**. On Linux, copy it to
`/usr/local/share/ca-certificates/` and run `sudo update-ca-certificates`. Restart the browser.

**"port is already allocated"**: another program uses the port. Choose another one with
`./install.sh --reconfigure`, or stop the other program.

**Trioptix does not start**: `./trioptix status`, then `./trioptix logs backend`. The installer
also prints the last log lines when the start fails.

**The public certificate is not issued** (public mode): check that the host name points at this
server (`nslookup grc.example.com`) and that ports 80 and 443 are open to the internet. Then
`./trioptix logs caddy` shows what Let's Encrypt answered. Caddy retries by itself.

**Colleagues cannot reach it** (network mode): open the port (8443) in this computer's firewall,
and use the name or address the installer was given. On Windows Docker Desktop may ask to allow
it through the firewall: allow it.

**Nobody receives mail**: check the `EMAIL_*` settings, then `./trioptix logs huey`: mail is sent
in the background, and its errors appear there.

**Forgot the administrator password**: with mail set up, **Forgot password?** on the sign-in page
sends a reset link. Without mail, set a new one from the package folder:
`./trioptix password admin@example.com` (it asks for the new password twice).

**Windows refuses to run the scripts**: start them with
`powershell -ExecutionPolicy Bypass -File .\trioptix.ps1 <command>`, or allow local scripts once
with `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 10. Uninstalling

```sh
./trioptix uninstall                 # removes the containers; the data is kept
./trioptix uninstall --delete-data   # also deletes every record, file and certificate (asks first)
```

Make a backup first if you may need the data again. Then delete the package folder. The images
stay in Docker until you remove them (`docker image rm`, the command prints their names).

## 11. What is in this package

| Path | What |
|---|---|
| `install.sh`, `install.ps1` | the installer (Linux and macOS; Windows) |
| `trioptix`, `trioptix.ps1` | the management command |
| `docker-compose.yml`, `docker-compose.public.yml` | how the parts run; the second adds ports 80 and 443 |
| `Caddyfile` | the web server's configuration: HTTPS and the security headers |
| `.env.example` | every setting, with its default; the installer makes `.env` from it |
| `images/` | the Trioptix application images (and, in the offline package, PostgreSQL and Caddy) |
| `scripts/` | the backup and restore scripts |
| `certs/` | your own certificate, in own-cert mode |
| `backups/` | where backups go by default |
| `docs/trioptix-user-guide.pdf` | the user guide |
| `docs/CHANGELOG.md` | what changed in each release |
| `SHA256SUMS` | checksums: `sha256sum -c SHA256SUMS` checks that every file arrived complete |
| `LICENSE`, `NOTICE.md` | Apache License 2.0, and the open-source components used |

**How it runs.** Five containers on a private network: PostgreSQL (the database), the API, a
background worker (mail, webhooks, daily tasks), the web app, and Caddy, which is the only one
reachable from outside and serves everything over HTTPS. The containers run with a read-only file
system, as non-root users where the image allows, and without extra privileges. The data is kept
in Docker volumes named `trioptix_*`, which survive restarts and upgrades.
