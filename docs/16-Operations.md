# 16 — Operations

How to run Trioptix on a server: going live, certificates, a load balancer, backups, upgrades and
monitoring. A laptop needs none of this: `make up` is enough (README).

## 1. Going live

1. `make env` writes `.env` with random secrets. Then edit it:
   - `CADDY_SITE` — the public host name, for example `grc.example.com` (no port).
   - `ORIGIN` and `APP_URL` — `https://grc.example.com`.
   - `ALLOWED_HOSTS` — `grc.example.com,localhost,127.0.0.1,backend` (the web app calls the API as
     `backend`, and the containers' health checks call it as `127.0.0.1`).
   - `EMAIL_HOST` and the `EMAIL_*` settings — password resets and invitations need mail.
   - `DEMO_DATA_ENABLED=False`, `E2E_CLOCK_ENABLED=False`, `DJANGO_DEBUG=False` (the defaults).
   - Keep `INTEGRATIONS_KEY` set and keep a copy of it apart from the backups: it seals the
     stored connection secrets, and a backup restored without it cannot open them.
2. Choose how the certificate is obtained (section 2) and start:

   ```sh
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --wait
   ```

3. Read the production check in the API's log. At start, with `DJANGO_DEBUG` off, the API runs
   `manage.py check --deploy` and logs a warning for each setting that is fine on a laptop and
   wrong on a server. The stack still starts.

   ```sh
   docker compose logs backend | grep -E "trioptix\.W|security\.W"
   ```

   | Id | Says | Fix |
   |---|---|---|
   | trioptix.W001 | Demo data is on | `DEMO_DATA_ENABLED=False` |
   | trioptix.W002 | The test clock is on | `E2E_CLOCK_ENABLED=False` |
   | trioptix.W003 | The secret key is short or simple | a random `DJANGO_SECRET_KEY` of 50 characters or more |
   | trioptix.W004 | `INTEGRATIONS_KEY` is empty | set it (see `.env.example`) |
   | trioptix.W005 | Mail is off | `EMAIL_HOST` and the `EMAIL_*` settings |
   | trioptix.W006 | `APP_URL` is not on HTTPS | an `https://` address |
   | trioptix.W007 | `ALLOWED_HOSTS` accepts any host | list the host names |

   Two of Django's own checks are switched off on purpose (`SILENCED_SYSTEM_CHECKS` in
   `config/settings.py`): `security.W008` (redirect to HTTPS), because Caddy redirects and the API
   is never reached directly, and `security.W021` (HSTS preload), a decision for whoever owns the
   domain.

## 2. Certificates

`CADDY_TLS` chooses where Caddy's certificate comes from. Every mode was checked with
`caddy validate`, and the address handling (section 3) was checked against a running Caddy.

| `CADDY_TLS` | Certificate | Compose files | Notes |
|---|---|---|---|
| `internal` (default) | a local one Caddy signs | `docker-compose.yml` | browsers warn; for a laptop or a closed test |
| `acme` | a public one from Let's Encrypt or ZeroSSL, obtained and renewed by Caddy | add `docker-compose.prod.yml` | `CADDY_SITE` must be a public name pointing at the server; ports 80 and 443 must reach it |
| `files` | your own | add `docker-compose.prod.yml` | put `cert.pem` (full chain) and `key.pem` in `./certs`; `CADDY_TLS_CERT` and `CADDY_TLS_KEY` are their paths inside the container (`/certs/...`). Caddy does not renew them: replace the files and run `docker compose restart caddy` |
| `off` | none: plain HTTP | `docker-compose.yml` | only behind a load balancer that ends TLS (section 3); set `CADDY_SITE=http://:8443` |

Caddy keeps the certificates it obtains in the `caddy_data` volume: keep that volume across
upgrades, or Caddy asks for new ones and may meet the issuer's rate limits.

## 3. Behind a load balancer

With a load balancer (or a reverse proxy) in front, Caddy must know which addresses are the
balancer's, or every visitor appears to come from the balancer: the per-visitor limits on sign-in,
password reset, invitations and upload links would then be shared by everyone.

- Set `CADDY_TRUSTED_PROXIES` to the balancer's addresses, as CIDR ranges separated by spaces, for
  example `CADDY_TRUSTED_PROXIES=10.0.0.0/8`.
- The balancer must add the visitor's address to `X-Forwarded-For` (most do).
- Caddy reads that header from right to left, skips the trusted addresses and passes the first
  other one on, as the only address, to the web app and the API. An address a browser writes into
  the header itself is never believed.
- The default (`127.0.0.1/32`) trusts no one: without a balancer, nothing changes.
- Ending TLS at the balancer: `CADDY_TLS=off` and `CADDY_SITE=http://:8443`, and point the
  balancer at port 8443 of the server. The base file publishes it on 127.0.0.1 only: if the
  balancer is another machine, publish it on the private address in an override of your own.
  Keep `ORIGIN` and `APP_URL` on `https://`: they are what the browser sees.

## 4. Backups

A backup is the database, the evidence files, and a manifest that says which version wrote it.

```sh
make backup                   # backups/<UTC time>/  (or: make backup DIR=/srv/trioptix-backups/today)
make restore BACKUP=backups/20261225T020000Z

# Encrypted: the same commands with a passphrase (at least 12 characters)
BACKUP_PASSPHRASE_FILE=/root/trioptix-backup.pass make backup
BACKUP_PASSPHRASE_FILE=/root/trioptix-backup.pass make restore BACKUP=backups/20261225T020000Z
```

- **What is in it.** `db.dump` (PostgreSQL custom format), `attachments.tar.gz` (the evidence
  volume), `manifest.json` (product, version, commit, time, and every applied migration) and
  `SHA256SUMS`. It is written with permissions for its owner only.
- **Encryption.** Set `BACKUP_PASSPHRASE`, or better `BACKUP_PASSPHRASE_FILE` (a file holding it,
  readable by its owner only), and the dump and the files are written as `db.dump.enc` and
  `attachments.tar.gz.enc` instead. They are encrypted inside the backend container as they are
  written, so nothing unencrypted reaches the disk:
  - AES-256-GCM in 64 KiB chunks, with a key derived from the passphrase by scrypt (N = 2¹⁷, r = 8,
    p = 1);
  - each chunk is authenticated and bound to its position and to the end of the file, so a changed,
    reordered or cut-short file is refused;
  - the code is in `backend/core/backup_crypto.py`.

  `manifest.json` stays readable: it holds only the version and the migrations.
- **Keep the passphrase apart from the backups.** Without it a backup cannot be restored, and
  nobody can recover it. Store a copy where you keep other recovery secrets, such as a password
  manager or a sealed envelope. Do not keep it in the backup's folder or in `.env`.
- **Without a passphrase a backup is not encrypted.** It holds every record and file in clear, and
  `make backup` says so. Copy it off the server only to a place at least as well protected (an
  encrypted volume, or a bucket with server-side encryption and narrow access).
- **`INTEGRATIONS_KEY` is not in the backup.** Stored connection secrets are sealed with it, so
  keep that key apart too.
- **The stack stays up** while it runs. The dump is one consistent snapshot; the files are copied
  after it, so every file the database names is there (a file uploaded in between is copied too,
  harmlessly).
- **Schedule it** with the server's own scheduler, for example a cron line
  `0 2 * * * cd /srv/trioptix && make backup DIR=/srv/backups/$(date -u +\%F)`, and delete old
  ones with the same scheduler.
- **Restoring replaces** everything in the stack with the backup. `restore` first checks the
  checksums and that this version of Trioptix knows every migration in the backup (a backup from a
  newer version is refused: upgrade first), then asks you to type `restore`. It stops the app,
  replaces the database and the files, and starts the app again, which applies any migration the
  backup does not have yet. An encrypted backup needs its passphrase. Both files are decrypted in
  full once as a check before anything is stopped, so a wrong passphrase or a changed file changes
  nothing. Add `--yes` (`scripts/restore.sh DIR --yes`) to skip the question in a
  script.
- **Checked.** `make test-backup` runs the whole round trip on a separate stack: demo data and a
  file, a backup, a damaged backup and a newer one refused, the stack wiped, the backup restored,
  every table's row count and every file's checksum compared, and a sign-in. It then does the same
  with an encrypted backup:
  - no file holds the dump in clear;
  - a restore without the passphrase, or with a wrong one, is refused and the stack keeps working;
  - a short passphrase is refused;
  - a restore from a passphrase file matches.

  CI runs it on every change.

## 5. Upgrades

1. `make backup`.
2. `git pull` (or check out the release tag).
3. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait`.

The API applies migrations at start, before it serves (`startup.sh`); the worker and the web app
wait for it to be healthy. To go back, check out the previous release and `make restore` the
backup from step 1: migrations are not reversed in place.

## 6. Monitoring

| What | Where | Answers |
|---|---|---|
| Liveness | `GET /api/health/` | 200 while the API answers and reaches the database. The API container's own health check |
| Readiness | `GET /api/health/ready/` | 200 when every part works, else 503, with each check: `database`, `migrations` (all applied), `evidence_storage` (the volume is writable) and `worker` (its heartbeat is under 3 minutes old). Point a load balancer or an uptime check here |
| Worker | its container's health check | healthy while its heartbeat is under 3 minutes old. The worker writes it at start and every minute |
| Metrics | `GET /api/health/metrics/` with `Authorization: Bearer <METRICS_TOKEN>` | Prometheus text. Off (404) while `METRICS_TOKEN` is empty; 401 with a wrong token |
| Logs | `docker compose logs` | one line per event; `LOG_FORMAT=json` for one JSON object per line, for a log collector. Passwords, tokens, secrets and cookies are redacted |

**Metrics.** All are gauges, read when scraped:

| Metric | Meaning |
|---|---|
| `trioptix_build_info{version,commit}` | always 1; the running version |
| `trioptix_ready` | 1 when every readiness check passes |
| `trioptix_check{name}` | each readiness check, 1 when it passes |
| `trioptix_worker_heartbeat_age_seconds` | seconds since the worker's last heartbeat |
| `trioptix_jobs_pending` | background jobs (mail, webhook deliveries and the like) waiting for the worker |
| `trioptix_unapplied_migrations` | should be 0 |
| `trioptix_users_active` | active accounts |
| `trioptix_webhook_deliveries{status}` | pending, delivered and failed webhook deliveries |
| `trioptix_records{kind}` | audits, applied controls, risk scenarios, evidence, assets, incidents |

A Prometheus job:

```yaml
- job_name: trioptix
  scheme: https
  metrics_path: /api/health/metrics/
  authorization: { credentials: <METRICS_TOKEN> }
  static_configs: [{ targets: ["grc.example.com"] }]
```

Worth alerting on: `trioptix_ready == 0` for 5 minutes; `trioptix_worker_heartbeat_age_seconds > 300`;
`trioptix_jobs_pending` growing for 30 minutes; `increase(...)` of failed webhook deliveries.

**Request ids.** Every API response carries `X-Request-ID`, and every log line of that request
carries the same `request_id`. A caller (a load balancer, say) can send its own id: one of up to 64
letters, digits, dots, dashes or underscores is kept, anything else replaced.
