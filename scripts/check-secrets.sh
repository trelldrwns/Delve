#!/usr/bin/env bash
# Pre-commit secret check: blocks .env files and obvious keys in staged files.
set -euo pipefail

status=0
for f in "$@"; do
  case "$f" in
    .env|*/.env|.env.*|*/.env.*)
      [[ "$f" == *.env.example ]] && continue
      echo "secret-check: refusing to commit env file: $f"; status=1; continue ;;
  esac
  [[ -f "$f" ]] || continue
  if grep -nEI \
    -e 'AIza[0-9A-Za-z_-]{35}' \
    -e 'sk-[A-Za-z0-9]{20,}' \
    -e 'AKIA[0-9A-Z]{16}' \
    -e '-----BEGIN [A-Z ]*PRIVATE KEY-----' \
    -e '(api[_-]?key|secret|password|token)[A-Za-z_]*[[:space:]]*[:=][[:space:]]*["'"'"']?[A-Za-z0-9_/+=-]{24,}' \
    "$f"; then
    echo "secret-check: possible secret in $f"; status=1
  fi
done
exit $status
