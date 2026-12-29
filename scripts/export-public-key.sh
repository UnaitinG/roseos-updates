#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
fp=${1^^}
[[ $fp =~ ^[0-9A-F]{40}$ ]] || { echo "Se necesita la huella completa de 40 caracteres." >&2; exit 1; }
[[ ! -e keys/fingerprint && ! -e keys/roseos-signing.asc ]] || { echo "No se sobrescribe una clave; rotación manual requerida." >&2; exit 1; }
gpg --list-secret-keys "$fp" >/dev/null
actual=$(gpg --batch --with-colons --fingerprint "$fp" | awk -F: '$1=="fpr"{print $10; exit}')
[[ $actual == "$fp" ]]
tmp=$(mktemp)
trap 'rm -f -- "$tmp"' EXIT
gpg --armor --export "$fp" > "$tmp"
grep -q '^-----BEGIN PGP PUBLIC KEY BLOCK-----$' "$tmp"
install -m 644 "$tmp" keys/roseos-signing.asc
printf '%s\n' "$fp" > keys/fingerprint
echo "Huella pública: $fp"
