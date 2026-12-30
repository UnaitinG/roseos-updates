#!/usr/bin/env bash
# Ejecutar como usuario normal en Arch/roseOS/EndeavourOS. Nunca hace git push.
set -euo pipefail
[[ $EUID -ne 0 ]] || { echo "No ejecutes este script como root." >&2; exit 1; }
cd "$(dirname "$0")/.."
root=$PWD
[[ $# -ge 1 ]] || { echo "Uso: $0 paquete.pkg.tar.zst [...]" >&2; exit 1; }
fp=$(<keys/fingerprint)
[[ $fp =~ ^[0-9A-F]{40}$ ]]
command -v repo-add >/dev/null
command -v pacman >/dev/null
gpg --list-secret-keys "$fp" >/dev/null
stage=$(mktemp -d "$root/.stage.XXXXXX")
restore() {
    if [[ -d "$stage/old-public" && ! -e public ]]; then
        mv -- "$stage/old-public" public
    fi
    rm -rf -- "$stage"
}
trap restore EXIT
mkdir "$stage/site"
cp -a public/. "$stage/site/"
dir="$stage/site/x86_64"
mkdir -p "$dir"
rm -f -- "$dir/.gitkeep"
shopt -s nullglob
# Se conserva la base anterior para mantener todos los paquetes existentes.
if [[ -f "$dir/roseos.db" ]]; then
    python3 scripts/verify-release.py "$stage/site" keys
    cp "$dir/roseos.db" "$dir/roseos.db.tar.gz"
    cp "$dir/roseos.db.sig" "$dir/roseos.db.tar.gz.sig"
    cp "$dir/roseos.files" "$dir/roseos.files.tar.gz"
    cp "$dir/roseos.files.sig" "$dir/roseos.files.tar.gz.sig"
fi
declare -a packages=()
for input in "$@"; do
    [[ -f "$input" && ! -L "$input" && "$input" == *.pkg.tar.zst ]]
    input=$(realpath -- "$input")
    read -r name version _ < <(pacman -Qp -- "$input")
    [[ "$name" =~ ^(roseos-[a-z0-9][a-z0-9+_.-]*|rose-browser|rose-ai)$ ]] || { echo "Paquete no propio: $name" >&2; exit 1; }
    base=$(basename -- "$input")
    [[ "$base" == "$name-${version#*:}-x86_64.pkg.tar.zst" || "$base" == "$name-${version#*:}-any.pkg.tar.zst" ]]
    [[ "$base" =~ ^(roseos-[a-z0-9+_.-]+|rose-browser|rose-ai)-[a-zA-Z0-9+_.:~]+-[0-9.]+-(x86_64|any)\.pkg\.tar\.zst$ ]]
    [[ ! -e "$dir/$base" ]] || { echo "No se reutiliza una versión publicada: $base" >&2; exit 1; }
    install -m 644 "$input" "$dir/$base"
    gpg --local-user "$fp" --detach-sign --output "$dir/$base.sig" "$dir/$base"
    packages+=("$dir/$base")
done
# No se eliminan versiones previas: son necesarias para clientes con caché.
repo-add --prevent-downgrade --include-sigs --sign --key "$fp" "$dir/roseos.db.tar.gz" "${packages[@]}"
# GitHub Pages no acepta enlaces simbólicos en su artefacto de despliegue.
for suffix in db db.sig files files.sig; do
    case "$suffix" in
      db) src=roseos.db.tar.gz;;
      db.sig) src=roseos.db.tar.gz.sig;;
      files) src=roseos.files.tar.gz;;
      files.sig) src=roseos.files.tar.gz.sig;;
    esac
    rm -f -- "$dir/roseos.$suffix"
    cp "$dir/$src" "$dir/roseos.$suffix"
done
rm -f -- "$dir"/roseos.{db,files}.tar.gz{,.sig,.old,.sig.old,.old.sig}
cp keys/roseos-signing.asc "$stage/site/roseos-signing.asc"
cp keys/fingerprint "$stage/site/fingerprint"
touch "$stage/site/.nojekyll"
python3 scripts/verify-release.py "$stage/site" keys "${packages[@]##*/}"
# Solo al superar todas las verificaciones, sustituye el directorio de staging.
mv public "$stage/old-public"
if ! mv "$stage/site" public; then
    mv "$stage/old-public" public
    exit 1
fi
echo "Repositorio preparado. Revisa git diff --stat y publica únicamente tras probarlo."
