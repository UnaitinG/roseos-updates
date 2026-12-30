#!/usr/bin/env python3
"""Verifica con una keyring temporal, sin claves secretas ni acceso a red."""
import base64
import hashlib
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile

def require(test, error):
    if not test:
        raise ValueError(error)

def run(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode()

def fields(data):
    lines = data.decode().splitlines()
    result = {}
    i = 0
    while i < len(lines):
        if not lines[i]:
            i += 1
            continue
        require(re.fullmatch(r"%[A-Z0-9_]+%", lines[i]), "Campo ALPM incorrecto")
        field = lines[i][1:-1]
        require(field not in result, "Campo ALPM duplicado")
        i += 1
        values = []
        while i < len(lines) and lines[i]:
            values.append(lines[i])
            i += 1
        result[field] = values
    return result

def one(meta, field):
    values = meta.get(field, [])
    require(len(values) == 1, f"Campo obligatorio: {field}")
    return values[0]

def verify(site, keys, must_reference=()):
    expected = (keys / "fingerprint").read_text().strip()
    require(re.fullmatch(r"[A-F0-9]{40}", expected), "Huella no válida")
    key = keys / "roseos-signing.asc"
    require(key.read_bytes().startswith(b"-----BEGIN PGP PUBLIC KEY BLOCK-----"), "Solo clave pública")
    require((site / "fingerprint").read_text().strip() == expected, "Huella publicada distinta")
    require((site / "roseos-signing.asc").read_bytes() == key.read_bytes(), "Clave publicada distinta")
    directory = site / "x86_64"
    for path in site.rglob("*"):
        require(not path.is_symlink() and (path.is_dir() or path.is_file()), f"Archivo no regular: {path}")
    require(set(p.name for p in site.iterdir()) <= {"x86_64", "fingerprint", "roseos-signing.asc", ".nojekyll"}, "Archivo inesperado en public")
    total = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
    require(total < 900_000_000, "Límite interno: 900 MB. Migrar a otro hosting antes de superar la cuota.")
    with tempfile.TemporaryDirectory() as home:
        pathlib.Path(home).chmod(0o700)
        gpg = ("gpg", "--homedir", home, "--batch", "--no-autostart", "--no-auto-key-retrieve")
        ring = str(pathlib.Path(home) / "roseos.gpg")
        run(*gpg, "--dearmor", "--output", ring, str(key))
        gpg += ("--no-default-keyring", "--keyring", ring)
        fprs = run(*gpg, "--with-colons", "--list-keys")
        primary = []
        want = False
        for line in fprs.splitlines():
            cols = line.split(":")
            if cols[0] == "pub": want = True
            if cols[0] == "fpr" and want:
                primary.append(cols[9])
                want = False
        require(primary == [expected], "La clave no coincide con la huella")
        def signature(path):
            require(path.is_file() and not path.is_symlink(), f"Falta {path}")
            status = run(*gpg, "--status-fd", "1", "--verify", str(path)+".sig", str(path))
            require(not any(tag in status for tag in ("[GNUPG:] EXPKEYSIG", "[GNUPG:] REVKEYSIG", "[GNUPG:] EXPSIG", "[GNUPG:] KEYEXPIRED", "[GNUPG:] SIGEXPIRED")), f"Firma caducada o revocada: {path}")
            valid = [line.split() for line in status.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
            require(len(valid) == 1 and valid[0][-1] == expected, f"Firmante incorrecto: {path}")
        signature(directory / "roseos.db")
        signature(directory / "roseos.files")
        package_files = set()
        for p in directory.iterdir():
            if p.name in {"roseos.db", "roseos.db.sig", "roseos.files", "roseos.files.sig"}:
                continue
            require(p.is_file(), f"Directorio inesperado: {p}")
            require(re.fullmatch(r"(?:roseos-[a-z0-9+_.-]+|rose-browser|rose-ai)-[a-zA-Z0-9+_.:~]+-[0-9.]+-(?:x86_64|any)\.pkg\.tar\.zst(?:\.sig)?", p.name), f"Nombre inesperado: {p}")
            require(p.stat().st_size < 95_000_000, f"Archivo supera límite conservador GitHub: {p}")
            if p.name.endswith(".sig"):
                require(p.with_suffix("").is_file(), f"Firma sin paquete: {p}")
            else:
                signature(p)
                package_files.add(p.name)
        referenced = set()
        names = set()
        with tarfile.open(directory / "roseos.db", "r:*") as archive:
            for member in archive:
                if not member.name.endswith("/desc"):
                    continue
                require(member.isfile() and member.size < 1_000_000, "Metadatos no válidos")
                meta = fields(archive.extractfile(member).read())
                name = one(meta, "NAME")
                file = one(meta, "FILENAME")
                require(re.fullmatch(r"(?:roseos-[a-z0-9][a-z0-9+_.-]*|rose-browser|rose-ai)", name), f"Paquete ajeno: {name}")
                require(file.rsplit("-", 3)[0] == name, f"Nombre incoherente: {file}")
                require(name not in names, f"Duplicado: {name}")
                require(file in package_files, f"Paquete no publicado: {file}")
                require(one(meta, "ARCH") in ("any", "x86_64"), "Arquitectura incorrecta")
                with (directory / file).open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                require(digest == one(meta, "SHA256SUM"), f"SHA256 incorrecto: {file}")
                require(base64.b64decode(one(meta, "PGPSIG"), validate=True) == (directory / (file+".sig")).read_bytes(), f"Firma incrustada distinta: {file}")
                names.add(name)
                referenced.add(file)
        require("roseos-update-channel" in names, "Falta el paquete de canal")
        require(referenced, "Base vacía")
        require(set(must_reference) <= referenced, "Algún paquete nuevo no quedó activo; revisa su versión y nombre")
        print(f"OK: {len(names)} paquetes activos, {len(package_files)} archivos firmados, {total} bytes.")

if __name__ == "__main__":
    try:
        verify(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3:])
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
