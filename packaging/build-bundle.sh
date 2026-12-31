#!/bin/sh
# Build the Trioptix installation package: the app images, built from this checkout, with the
# installer, the management command and the documentation, in dist/.
#
#   sh packaging/build-bundle.sh [--offline] [--allow-dirty]
#
#   --offline      also put the PostgreSQL and Caddy images in the package, so it installs on a
#                  server without internet access (about 150 MB more)
#   --allow-dirty  build from a working tree with uncommitted changes (the commit then says so)
#
# Writes dist/trioptix/ and, from it, dist/trioptix-<version>[-offline].tar.gz and .zip, each
# with a .sha256 file. The folder in the archives is trioptix/, so a newer package unpacks over an
# installed one and keeps its .env, certs/ and backups/ (packaging/README.md).
set -eu
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

OFFLINE=0 DIRTY=0
for a in "$@"; do
  case $a in
    --offline) OFFLINE=1 ;;
    --allow-dirty) DIRTY=1 ;;
    *) echo "Unknown option $a" >&2; exit 1 ;;
  esac
done

VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' backend/pyproject.toml | head -n 1)
FRONT=$(sed -n 's/.*"version": "\(.*\)".*/\1/p' frontend/package.json | head -n 1)
[ -n "$VERSION" ] || { echo "No version in backend/pyproject.toml" >&2; exit 1; }
[ "$VERSION" = "$FRONT" ] || { echo "Versions differ: backend $VERSION, frontend $FRONT" >&2; exit 1; }
COMMIT=$(git rev-parse --short HEAD)
if [ -n "$(git status --porcelain)" ]; then
  [ "$DIRTY" = 1 ] || { echo "The working tree has uncommitted changes (use --allow-dirty to build anyway)." >&2; exit 1; }
  COMMIT="$COMMIT-dirty"
fi
echo "Trioptix $VERSION ($COMMIT)"

# Every setting of the repository's .env.example must be in the package's.
missing=""
for key in $(sed -n 's/^\([A-Z_][A-Z0-9_]*\)=.*/\1/p' .env.example); do
  grep -q "^$key=" packaging/bundle/.env.example || missing="$missing $key"
done
[ -z "$missing" ] || { echo "packaging/bundle/.env.example lacks:$missing" >&2; exit 1; }

echo "Building the images..."
docker build -q -t "trioptix-backend:$VERSION" --build-arg "BUILD_VERSION=$VERSION" \
  --build-arg "BUILD_COMMIT=$COMMIT" backend >/dev/null
docker build -q -t "trioptix-frontend:$VERSION" frontend >/dev/null

OUT=dist/trioptix
rm -rf "$OUT"
mkdir -p "$OUT/images" "$OUT/scripts" "$OUT/lib" "$OUT/docs" "$OUT/certs" "$OUT/backups"

B=packaging/bundle
for f in docker-compose.yml docker-compose.public.yml install.sh install.ps1 trioptix trioptix.ps1 \
  .env.example INSTALL.md lib/common.sh lib/common.ps1 certs/README.txt; do
  sed "s/@VERSION@/$VERSION/g" "$B/$f" >"$OUT/$f"
done
chmod 755 "$OUT/install.sh" "$OUT/trioptix"
cp Caddyfile LICENSE NOTICE.md "$OUT/"
cp scripts/backup.sh scripts/restore.sh "$OUT/scripts/"
cp docs/CHANGELOG.md "$OUT/docs/"
cp frontend/static/docs/trioptix-user-guide.pdf "$OUT/docs/"
printf '%s\n' "$VERSION" >"$OUT/VERSION"
printf 'Trioptix %s, commit %s, built %s\n' "$VERSION" "$COMMIT" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >"$OUT/BUILD"
: >"$OUT/backups/.keep"

echo "Saving the images..."
docker save "trioptix-backend:$VERSION" | gzip -6 >"$OUT/images/trioptix-backend.tar.gz"
docker save "trioptix-frontend:$VERSION" | gzip -6 >"$OUT/images/trioptix-frontend.tar.gz"
SUFFIX=""
if [ "$OFFLINE" = 1 ]; then
  for img in postgres:18 caddy:2.11; do
    docker pull -q "$img" >/dev/null
    docker save "$img" | gzip -6 >"$OUT/images/${img%%:*}.tar.gz"
  done
  SUFFIX="-offline"
fi

if command -v sha256sum >/dev/null 2>&1; then SHA="sha256sum"; else SHA="shasum -a 256"; fi
(cd "$OUT" && find . -type f ! -name SHA256SUMS | sed 's|^\./||' | LC_ALL=C sort | xargs $SHA >SHA256SUMS)

NAME="trioptix-$VERSION$SUFFIX"
rm -f "dist/$NAME.tar.gz" "dist/$NAME.zip"
echo "Packing..."
tar -C dist -czf "dist/$NAME.tar.gz" trioptix
if command -v zip >/dev/null 2>&1; then
  (cd dist && zip -qr "$NAME.zip" trioptix)
elif [ -x /c/Windows/System32/tar.exe ]; then
  (cd dist && /c/Windows/System32/tar.exe -a -cf "$NAME.zip" trioptix)
else
  echo "No zip tool found: only the .tar.gz was made." >&2
fi
for f in "dist/$NAME.tar.gz" "dist/$NAME.zip"; do
  [ -f "$f" ] && (cd dist && $SHA "$(basename "$f")" >"$(basename "$f").sha256")
done
ls -l dist | sed -n '/trioptix-/p'
echo "Done: dist/$NAME.tar.gz (Linux, macOS) and dist/$NAME.zip (Windows)."
