#!/usr/bin/env sh
# Spec §18.5 / SC-04: RoleAssignment may only be queried inside backend/iam/.
# Any `RoleAssignment.objects` use elsewhere in Python code fails the build.
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"
[ -d "$root/backend" ] || { echo "single-access-path: no backend/ yet, nothing to check"; exit 0; }
hits="$(grep -rn --include='*.py' 'RoleAssignment\.objects' "$root/backend" | grep -v "^$root/backend/iam/" || true)"
if [ -n "$hits" ]; then
  echo "single-access-path: RoleAssignment.objects used outside backend/iam/:"
  echo "$hits"
  exit 1
fi
echo "single-access-path: OK"
