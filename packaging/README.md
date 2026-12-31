# Packaging

`build-bundle.sh` makes the installation package: what an administrator downloads to install
Trioptix without the source code, Python or Node.

```sh
sh packaging/build-bundle.sh              # dist/trioptix-<version>.tar.gz and .zip
sh packaging/build-bundle.sh --offline    # dist/trioptix-<version>-offline.*: PostgreSQL and Caddy included
```

It builds the two app images from the current commit (it refuses uncommitted changes unless given
`--allow-dirty`), saves them into the package with the files of `bundle/`, and writes
`SHA256SUMS` inside and a `.sha256` file beside each archive. The version is the one in
`backend/pyproject.toml` and `frontend/package.json`, which must agree.

## What goes in

| From | To |
|---|---|
| `bundle/*` | the package root; `@VERSION@` is replaced by the version |
| `Caddyfile`, `LICENSE`, `NOTICE.md` | the package root, unchanged |
| `scripts/backup.sh`, `scripts/restore.sh` | `scripts/`, unchanged: they work on the folder above them |
| `frontend/static/docs/trioptix-user-guide.pdf`, `docs/CHANGELOG.md` | `docs/` |
| the images `trioptix-backend:<version>`, `trioptix-frontend:<version>` | `images/*.tar.gz` |

`bundle/INSTALL.md` is the administrator's guide; it travels in the package.

## Keeping it in step with the repository

- `bundle/docker-compose.yml` is the repository's `docker-compose.yml` with `image:` in place of
  `build:`, a fixed project name (`trioptix`) and a configurable published port. A change to the
  services, their settings or their hardening goes into both files.
- `bundle/.env.example` must hold every setting of the root `.env.example`: the build stops and
  names any that is missing.
- Settings: the installers write `.env` with `COMPOSE_FILE`, so plain `docker compose` (and the
  backup scripts) pick up `docker-compose.public.yml` in the public and own-cert modes.

## Upgrades

The archives hold a `trioptix/` folder without the version in its name, so a newer package
unpacks over an installed one: `.env`, `certs/*.pem` and `backups/` are not in the package and
stay. `./trioptix upgrade` then backs up, loads the new images, adds new settings to `.env` and
restarts; the API migrates the database as it starts.

## Checked

Before a release, install from the archive on a machine without the source (or another folder):
`install.sh --yes` in each mode, `install.ps1` on Windows, then `trioptix status`, `check`,
`backup` (with a passphrase), `restore`, an `upgrade` over the installed folder, and
`uninstall --delete-data`. For 0.1.0 this was done on 2026-12-31 on Windows 11 with Docker
Desktop: local, network, proxy and own-cert installs, Let's Encrypt mode by `caddy validate`.
