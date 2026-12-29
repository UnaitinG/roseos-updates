#!/usr/bin/env bash
# Solo en una instalación de roseOS, preferentemente clon de VM primero.
# No toca la ISO, no instala paquetes, no ejecuta una actualización parcial.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo tras leer este script." >&2; exit 1; }
[[ $# -eq 3 ]] || { echo "Uso: $0 https://USUARIO.github.io/roseos-updates clave-publica.asc HUELLA_COMPLETA" >&2; exit 1; }
url=${1%/}
key=$2
fp=${3^^}
[[ $url =~ ^https://[a-zA-Z0-9-]+\.github\.io/roseos-updates$ ]]
[[ -f "$key" && ! -L "$key" && $fp =~ ^[A-F0-9]{40}$ ]]
if grep -Eq '^[[:space:]]*\[roseos\]' /etc/pacman.conf; then
    echo "Ya existe [roseos]; revisa su configuración manualmente. No se modificarán repos existentes." >&2
    exit 1
fi
if pacman-conf --repo-list | grep -Fxq roseos; then
    echo "Ya existe [roseos] mediante Include; abortando." >&2
    exit 1
fi
home=$(mktemp -d)
trap 'rm -rf -- "$home"' EXIT
chmod 700 "$home"
mapfile -t identities < <(gpg --homedir "$home" --batch --with-colons --show-keys "$key" | awk -F: '$1=="pub"{nextf=1;next} $1=="fpr" && nextf {print $10;nextf=0}')
[[ ${#identities[@]} -eq 1 && ${identities[0]} == "$fp" ]] || { echo "Huella incorrecta; NO se importará." >&2; exit 1; }
grep -q '^-----BEGIN PGP PUBLIC KEY BLOCK-----$' "$key"
if [[ ! -f /etc/pacman.d/gnupg/pubring.gpg && ! -f /etc/pacman.d/gnupg/pubring.kbx ]]; then
    echo "El llavero pacman no está inicializado. Revisa antes de continuar." >&2
    exit 1
fi
echo "Comprueba esta huella con la mostrada al generar la clave local:"
echo "$fp"
read -r -p "Escribe CONFIRMO si coincide y confías en este firmante: " confirm
[[ $confirm == CONFIRMO ]]
# La confianza se concede explícitamente al firmante verificado, no a cualquier clave.
pacman-key --add "$key"
pacman-key --lsign-key "$fp"
backup="/etc/pacman.conf.roseos-backup.$(date +%Y%m%d-%H%M%S)"
cp -p /etc/pacman.conf "$backup"
if ! printf '\n[roseos]\nSigLevel = PackageRequired DatabaseRequired TrustedOnly\nServer = %s/$arch\n' "$url" >> /etc/pacman.conf; then
    cp -p "$backup" /etc/pacman.conf
    exit 1
fi
if ! pacman-conf --repo-list | grep -Fxq roseos; then
    cp -p "$backup" /etc/pacman.conf
    echo "Configuración no válida; restaurada." >&2
    exit 1
fi
echo "Configuración habilitada. Copia de seguridad: $backup"
echo "Primera vez: sudo pacman -Syu roseos/roseos-update-channel"
echo "Después: sudo pacman -Syu"
