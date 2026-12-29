#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ ! -e keys/fingerprint && ! -e keys/roseos-signing.asc ]] || { echo "Ya hay una clave pública; no se sustituirá." >&2; exit 1; }
echo "Se generará una clave GPG dedicada en tu llavero LOCAL. Usa una buena frase de paso."
gpg --quick-generate-key "roseOS Repository Signing" rsa4096 sign 2y
echo "Consulta: gpg --list-secret-keys --with-fingerprint"
echo "Exporta únicamente la clave pública con: ./scripts/export-public-key.sh HUELLA_COMPLETA"
