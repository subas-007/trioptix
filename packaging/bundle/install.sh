#!/bin/sh
# Install Trioptix from this package (Linux, macOS, or Windows with Git Bash).
#
#   ./install.sh                 asks a few questions, with sensible defaults
#   ./install.sh --reconfigure   asks them again for an installed copy (data is kept)
#   ./install.sh --yes [options] no questions: the options below, then the defaults
#
# Options:
#   --mode local|network|public|own-cert|proxy   how people reach Trioptix (see INSTALL.md)
#   --host NAME        host name or IP address people type (not for local)
#   --port N           the HTTPS port (local, network) or the HTTP port (proxy); default 8443
#   --trusted-proxies CIDR   the load balancer's addresses (proxy mode)
#   --admin-email EMAIL      the first administrator; the password comes from the
#                            TRIOPTIX_ADMIN_PASSWORD environment variable, or is generated
#   --demo yes|no      load the synthetic demo data (default: yes for local, no otherwise)
#   --smtp-host HOST --smtp-port N --smtp-user USER --smtp-tls yes|no --mail-from ADDRESS
#                      outgoing mail; the password comes from TRIOPTIX_SMTP_PASSWORD
set -eu
cd "$(dirname "$0")"
. ./lib/common.sh

YES=0 RECONF=0 CHOICE="" BIND=""
MODE="" HOST="" PORT="" PROXIES="" ADMIN="" DEMO=""
SMTP_HOST="" SMTP_PORT="" SMTP_USER="" SMTP_TLS="" MAIL_FROM=""
while [ $# -gt 0 ]; do
  case $1 in
    --yes | -y) YES=1 ;;
    --reconfigure) RECONF=1 ;;
    --mode) MODE=$2; shift ;;
    --host) HOST=$2; shift ;;
    --port) PORT=$2; shift ;;
    --trusted-proxies) PROXIES=$2; shift ;;
    --admin-email) ADMIN=$2; shift ;;
    --demo) DEMO=$2; shift ;;
    --smtp-host) SMTP_HOST=$2; shift ;;
    --smtp-port) SMTP_PORT=$2; shift ;;
    --smtp-user) SMTP_USER=$2; shift ;;
    --smtp-tls) SMTP_TLS=$2; shift ;;
    --mail-from) MAIL_FROM=$2; shift ;;
    -h | --help) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "Unknown option $1 (see ./install.sh --help)" ;;
  esac
  shift
done

# ask VAR "Question" DEFAULT: keeps VAR if an option set it; with --yes takes the default.
ask() {
  eval "cur=\${$1:-}"
  if [ -n "$cur" ]; then return; fi
  if [ "$YES" = 1 ] || [ ! -t 0 ]; then
    eval "$1=\$3"
    return
  fi
  if [ -n "$3" ]; then printf '%s [%s]: ' "$2" "$3"; else printf '%s: ' "$2"; fi
  read -r ans || ans=""
  [ -n "$ans" ] || ans=$3
  eval "$1=\$ans"
}

ask_secret() { # ask_secret VAR "Question": not echoed
  printf '%s: ' "$2"
  stty -echo 2>/dev/null || true
  read -r ans || ans=""
  stty echo 2>/dev/null || true
  printf '\n'
  eval "$1=\$ans"
}

yes_no() { case $1 in y | Y | yes | YES | Yes | true | 1) echo yes ;; *) echo no ;; esac; }

say "Trioptix $VERSION installer"
say ""
need_docker

if [ -f .env ] && [ "$RECONF" = 0 ]; then
  say "Trioptix is already installed here (.env exists)."
  say "  To change its settings:   ./install.sh --reconfigure"
  say "  To upgrade to this package: ./trioptix upgrade"
  say "  To start it:              ./trioptix start"
  exit 0
fi

load_images

# --- How people reach it -----------------------------------------------------------------------
if [ -z "$MODE" ] && [ "$YES" = 0 ] && [ -t 0 ]; then
  say ""
  say "How will people reach Trioptix?"
  say "  1) local     only on this computer (https://localhost:8443) - to try it out"
  say "  2) network   from other computers on your network, by this computer's name or IP address"
  say "  3) public    on a public host name, with a free Let's Encrypt certificate (ports 80, 443)"
  say "  4) own-cert  on a host name, with your own certificate files (port 443)"
  say "  5) proxy     behind a load balancer or reverse proxy that handles HTTPS"
  ask CHOICE "Choose 1-5" "1"
  case $CHOICE in
    1 | local) MODE=local ;; 2 | network) MODE=network ;; 3 | public) MODE=public ;;
    4 | own-cert) MODE=own-cert ;; 5 | proxy) MODE=proxy ;; *) die "Choose 1 to 5." ;;
  esac
fi
[ -n "$MODE" ] || MODE=local
case $MODE in local | network | public | own-cert | proxy) ;; *) die "Unknown mode $MODE" ;; esac

case $MODE in
  local)
    ask PORT "HTTPS port" "8443"
    HOST=localhost BIND=127.0.0.1
    SITE="localhost:8443" TLS=internal URL="https://localhost:$PORT"
    ;;
  network)
    guess=$(hostname 2>/dev/null || echo "")
    ask HOST "Name or IP address other computers use to reach this one" "$guess"
    ask PORT "HTTPS port" "8443"
    BIND=0.0.0.0 SITE="$HOST:8443" TLS=internal URL="https://$HOST:$PORT"
    ;;
  public | own-cert)
    ask HOST "Public host name, for example grc.example.com (it must point at this server)" ""
    [ -n "$HOST" ] || die "A host name is needed for $MODE."
    PORT=443 BIND=0.0.0.0 SITE="$HOST" URL="https://$HOST"
    if [ "$MODE" = public ]; then TLS=acme; else TLS=files; fi
    ;;
  proxy)
    ask HOST "Host name people type in the browser (the load balancer's), for example grc.example.com" ""
    [ -n "$HOST" ] || die "A host name is needed for proxy mode."
    ask PORT "Plain HTTP port the load balancer connects to" "8443"
    ask BIND "Address to listen on (0.0.0.0 = all; 127.0.0.1 if the proxy runs on this computer)" "0.0.0.0"
    ask PROXIES "The load balancer's addresses, as CIDR (space separated)" "10.0.0.0/8 172.16.0.0/12 192.168.0.0/16"
    SITE="http://:8443" TLS=off URL="https://$HOST"
    ;;
esac
case $HOST in *[!A-Za-z0-9.:-]*) die "The host name '$HOST' has characters a host name cannot have." ;; esac

if [ "$MODE" = own-cert ]; then
  mkdir -p certs
  if [ ! -f certs/cert.pem ] || [ ! -f certs/key.pem ]; then
    say ""
    say "Put your certificate in $(pwd)/certs:"
    say "  cert.pem  the certificate with its full chain"
    say "  key.pem   its private key"
    if [ "$YES" = 0 ] && [ -t 0 ]; then
      printf 'Press Enter when they are there. '
      read -r _ || true
    fi
    [ -f certs/cert.pem ] && [ -f certs/key.pem ] || die "certs/cert.pem and certs/key.pem are needed for own-cert mode."
  fi
fi

# --- Demo data and mail ------------------------------------------------------------------------
if [ "$MODE" = local ]; then demo_default=yes; else demo_default=no; fi
ask DEMO "Load the synthetic demo data (made-up companies, users and records to explore)? yes/no" "$demo_default"
DEMO=$(yes_no "$DEMO")

if [ -z "$SMTP_HOST" ] && [ "$YES" = 0 ] && [ -t 0 ]; then
  say ""
  say "Outgoing mail sends password resets, invitations and notifications."
  say "Leave the server empty to set it up later (notifications still show in the app)."
fi
ask SMTP_HOST "Mail server (SMTP host)" ""
SMTP_PASSWORD=${TRIOPTIX_SMTP_PASSWORD:-}
if [ -n "$SMTP_HOST" ]; then
  ask SMTP_PORT "Mail server port" "587"
  ask SMTP_USER "Mail user name (empty if none)" ""
  if [ -n "$SMTP_USER" ] && [ -z "$SMTP_PASSWORD" ] && [ "$YES" = 0 ] && [ -t 0 ]; then
    ask_secret SMTP_PASSWORD "Mail password"
  fi
  ask SMTP_TLS "Use STARTTLS? yes/no" "yes"
  ask MAIL_FROM "Send mail from address" "trioptix@$HOST"
fi

# --- Write .env --------------------------------------------------------------------------------
if [ ! -f .env ]; then
  umask 077
  cp .env.example .env
  env_set DJANGO_SECRET_KEY "$(rnd 60)"
  env_set POSTGRES_PASSWORD "$(rnd 32)"
  env_set DEMO_PASSWORD "Demo-$(rnd 16)"
  env_set INTEGRATIONS_KEY "$(fernet_key)"
  umask 022
fi
env_merge >/dev/null
env_set TRIOPTIX_BIND "$BIND"
env_set TRIOPTIX_PORT "$PORT"
env_set CADDY_SITE "$SITE"
env_set CADDY_TLS "$TLS"
env_set APP_URL "$URL"
env_set ORIGIN "$URL"
if [ "$MODE" = local ]; then
  env_set ALLOWED_HOSTS "localhost,127.0.0.1,backend"
else
  env_set ALLOWED_HOSTS "${HOST%%:*},localhost,127.0.0.1,backend"
fi
env_set CADDY_TRUSTED_PROXIES "${PROXIES:-127.0.0.1/32}"
case $MODE in
  public | own-cert) env_set COMPOSE_FILE "docker-compose.yml:docker-compose.public.yml" ;;
  *) env_set COMPOSE_FILE "docker-compose.yml" ;;
esac
env_set COMPOSE_PATH_SEPARATOR ":"
if [ "$DEMO" = yes ]; then env_set DEMO_DATA_ENABLED True; else env_set DEMO_DATA_ENABLED False; fi
if [ -n "$SMTP_HOST" ]; then
  env_set EMAIL_HOST "$SMTP_HOST"
  env_set EMAIL_PORT "$SMTP_PORT"
  env_set EMAIL_HOST_USER "$SMTP_USER"
  env_set EMAIL_HOST_PASSWORD "$SMTP_PASSWORD"
  if [ "$(yes_no "$SMTP_TLS")" = yes ]; then env_set EMAIL_USE_TLS True; else env_set EMAIL_USE_TLS False; fi
  env_set DEFAULT_FROM_EMAIL "$MAIL_FROM"
fi
chmod 600 .env 2>/dev/null || true
mkdir -p certs backups

# --- Start -------------------------------------------------------------------------------------
say ""
stack_up

# --- The first administrator -------------------------------------------------------------------
ADMIN_PASSWORD_SHOWN=""
if [ "$(users_exist)" != True ]; then
  say ""
  say "Create the first administrator."
  ask ADMIN "Administrator email" ""
  if [ -n "$ADMIN" ]; then
    PASS=${TRIOPTIX_ADMIN_PASSWORD:-}
    while :; do
      if [ -z "$PASS" ] && [ "$YES" = 0 ] && [ -t 0 ]; then
        ask_secret PASS "Password (at least 12 characters; empty = generate one)"
      fi
      if [ -z "$PASS" ]; then
        PASS="$(rnd 6)-$(rnd 6)-$(rnd 6)"
        ADMIN_PASSWORD_SHOWN=$PASS
      fi
      if create_admin "$ADMIN" "$PASS"; then break; fi
      [ "$YES" = 0 ] && [ -t 0 ] || die "The administrator could not be created (see the message above)."
      say "Try another password."
      PASS="" ADMIN_PASSWORD_SHOWN=""
    done
  else
    say "No administrator created now: the first person to open $URL creates one."
  fi
fi

if [ "$DEMO" = yes ]; then
  say ""
  say "Loading the demo data..."
  $COMPOSE exec -T backend python manage.py seed_demo || warn "The demo data could not be loaded; try again later with ./trioptix demo"
fi

# --- Done --------------------------------------------------------------------------------------
say ""
say "Trioptix $VERSION is running: $URL"
[ -z "$ADMIN" ] || say "  Administrator: $ADMIN"
[ -z "$ADMIN_PASSWORD_SHOWN" ] || say "  Generated password: $ADMIN_PASSWORD_SHOWN   (shown once: write it down, then change it in the app)"
if [ "$DEMO" = yes ]; then
  say "  Demo users: admin@, manager@, analyst@, auditee@, reader@demo.local"
  say "  Demo password: $(env_get DEMO_PASSWORD)"
fi
case $TLS in internal) say "  Your browser will warn about the certificate the first time: it is a local one (see INSTALL.md to trust it)." ;; esac
[ -n "$SMTP_HOST" ] || say "  Mail is off: set it up later in .env (EMAIL_*), then ./trioptix restart."
say ""
say "Manage it with ./trioptix (start, stop, status, logs, backup, restore, upgrade). See INSTALL.md."
say "The user guide is docs/trioptix-user-guide.pdf, and in the app under Help & docs."
