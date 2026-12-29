# roseOS Updates — infraestructura inicial (sin desplegar)

Un repositorio **independiente** de la ISO y del repositorio de código de la
distribución. Construye y firma localmente los paquetes propios, valida y
publica mediante GitHub Actions + GitHub Pages. Arch y CachyOS siguen aportando
el resto de paquetes. No es aún una actualización funcional a roseOS 5.1:
hay que empaquetar los cambios reales de roseOS e integrarlo en una VM 5.0.

## 1. Configuración inicial del mantenedor

En tu **PC de confianza con EndeavourOS/Arch**, no en una máquina virtual de
usuario final. El kit necesita bash, git, GnuPG, python, pacman/repo-add y
makepkg (base-devel). Ejecuta como usuario normal:

```bash
./scripts/init-key.sh
gpg --list-secret-keys --with-fingerprint
./scripts/export-public-key.sh HUELLA_COMPLETA
./scripts/build-channel.sh
```

La clave privada permanece en tu llavero GPG con contraseña. Haz un respaldo
cifrado fuera de GitHub y conserva el certificado de revocación en un lugar
seguro; no compartas ni subas claves privadas, frases de paso, credenciales ni
contenido de ~/.gnupg. Solo se versiona la clave pública y huella. Comunica
la huella por un canal independiente y verificado. Antes de que expire (dos
años), renueva y distribuye el material público actualizado con un procedimiento
de rotación revisado. Si se compromete, detén el despliegue y revoca/reemplaza
la clave; no mantengas clientes que confíen en una clave comprometida.

El paquete de prueba `roseos-update-channel` 5.0-1 solo indica la versión del
canal en `/usr/share/roseos-updates/channel-version`. No altera el kernel,
el escritorio ni la identidad del sistema. Esto es deliberado: **no se anuncia
una 5.1 real hasta probar sus paquetes**.

## 2. GitHub (una sola vez)

Crea un repositorio público vacío llamado `roseos-updates` en la cuenta que
decidas usar, con rama `main`. No publiques el repositorio completo de roseOS
ni su ISO en este repositorio. Revisa antes de subir:

```bash
git init -b main
git add .github .gitignore README.md scripts packages keys public tests
git status --short
git diff --cached --stat
git diff --cached --name-only
git commit -m "Initialize signed roseOS update channel"
git remote add origin https://github.com/TU_USUARIO/roseos-updates.git
git push -u origin main
```

En GitHub: Settings → Pages → Build and deployment → Source = GitHub Actions.
En Settings → Environments → github-pages, restringe el despliegue a la rama
main. Protege la rama principal y revisa cambios en las acciones y el verificador.
El primer despliegue puede iniciarse en Actions → Validar y publicar →
Run workflow. El workflow solo publica si acepta todas las firmas, hashes,
formatos y la clave pública; no hay secretos de firma en GitHub. Revisar y
fijar acciones por SHA de commit antes de producción es recomendable.

URL final prevista:
`https://TU_USUARIO.github.io/roseos-updates/x86_64/roseos.db`.
Comprueba también que .db.sig, .files, .files.sig y los paquetes son accesibles.
GitHub Pages tiene 1 GB por sitio, 100 GB/mes de ancho de banda flexible y
GitHub limita archivos Git individuales; el verificador impone límites más
conservadores (900 MB total, 95 MB/archivo). Adecuado para metadatos,
configuraciones y utilidades propias. Si crece, usar hosting de repositorios
o almacenar binarios grandes en Releases con un diseño de índices apropiado.
No se duplican paquetes de Arch/CachyOS ni ISOs. Los runners estándar en repos
públicos son gratuitos.

## 3. Activar en instalaciones de 5.0 (primero una VM clonada)

El siguiente paso solo debe ejecutarse después de que Pages esté operativo.
Guarda una instantánea de la VM e inspecciona el script antes de usarlo.
Obtén la clave pública del mantenedor y la huella de un canal independiente.
No confíes simplemente en una huella descargada junto a la clave.

```bash
sudo ./scripts/bootstrap-client.sh https://TU_USUARIO.github.io/roseos-updates keys/roseos-signing.asc HUELLA_VERIFICADA
sudo pacman -Syu roseos/roseos-update-channel
```

Se añade al final de /etc/pacman.conf (menor prioridad respecto a
Arch/CachyOS):

```ini
[roseos]
SigLevel = PackageRequired DatabaseRequired TrustedOnly
Server = https://TU_USUARIO.github.io/roseos-updates/$arch
```

El script no realiza actualizaciones parciales. Conserva una copia de
pacman.conf y no modifica los repositorios existentes. La primera instalación
del paquete de canal es necesaria en 5.0 si no existía. No hace falta
reconstruir ni modificar la ISO archivada. Restaurar pacman.conf desde la
copia y retirar el paquete de canal permite desactivar el canal de prueba; no
retirar claves de Arch o CachyOS. La firma dedicada queda localmente confiada
en pacman tras confirmar la huella; si se retira el repositorio revisa si
también procede retirar esa clave.

## 4. Preparación de actualizaciones futuras

En el mantenedor, construir los paquetes propios reales a partir del código
revisado, asignando versiones monotónicas. No utilizar el canal para
reemplazar paquetes de Arch o CachyOS. Ejemplo de empaquetado general:
una carpeta packages/roseos-<componente>/PKGBUILD con código fijado por versión,
hashes de fuentes, licencia, dependencias y reglas de instalación. Crear
paquetes de sistema compartidos y de perfiles separados según necesidad.
Evitar sobrescribir configuraciones personales, preservar configuración
local con backup=() cuando proceda y usar migraciones idempotentes.

Antes de tocar 5.0, inventariar `pacman -Q`, `pacman -Qm`,
`pacman-conf --repo-list`, `pacman -Qo RUTA` de los archivos que se vayan a
actualizar y las rutas de configuración/repositorios reales. Arch rechaza
colisiones de archivo si una configuración de la ISO no está gestionada por
un paquete o pertenece a otro paquete: diseñar una migración específica, nunca
forzar con --overwrite '*' ni reemplazar /etc/os-release sin revisar su dueño.
Las plantillas de escritorio y el home del usuario requieren especial cuidado.

Para cada nueva publicación:

1. Construir en un entorno limpio de Arch los PKGBUILD revisados. Firmar y
   generar simultáneamente el índice, firmas y archivos publicables:

   ```bash
   ./scripts/stage-release.sh /ruta/roseos-componente-5.1-1-any.pkg.tar.zst /ruta/roseos-update-channel-5.1-1-any.pkg.tar.zst
   ```

   Actualizar el pkgver del marcador **solo cuando estén listos los cambios
   reales**. El script `build-channel.sh` permite construir únicamente el
   marcador en la fase de prueba. El script de staging no ejecuta git push.

2. Verificar en una VM 5.0 de cada perfil; mantener copia de seguridad.
3. Revisar `git diff --stat`, `git status --short`, hacer commit y push de
   archivos públicos a main. GitHub publica automáticamente tras validar.
4. En instalaciones ya activadas, ejecutar `sudo pacman -Syu` y comprobar
   versión, paquetes, arranque, sesión y configuración del usuario.

Cada paquete que se actualice debe estar ya instalado o ser dependencia de
un paquete instalado que lo incorpore. Para que las futuras migraciones sean
completas, adoptar un metapaquete de perfil y dependencias versionadas después
de identificar los paquetes reales de 5.0. No basta con subir un paquete nuevo
a GitHub para que pacman lo instale por sí solo.

## 5. Pruebas y recuperación

- Inicio: publicar 5.0 (marcador) → instalar en clon 5.0 → versión de prueba
  posterior → ejecutar actualización completa → verificar cambio y reinicio.
- Probar KDE, Hyprland y Minimal con los repos de Arch/CachyOS activos.
- Descargar una copia de un paquete y modificar un byte: la validación debe
  rechazarlo; también si falta la firma del índice o cambia la huella.
- Conservar paquetes anteriores y snapshots. Nunca bajar versiones
  automáticamente: revertir con un paquete de *versión superior* que contenga
  el arreglo o recuperación manual desde instantánea.
- Para evitar inconsistencias durante propagación del CDN, no publicar varias
  veces seguidas, esperar confirmación de Pages y conservar los paquetes
  antiguos. Si falla una firma por propagación, no desactivar la verificación:
  esperar y repetir la actualización completa.
- No usar sudo pacman -Sy sin actualización, SigLevel=Never, TrustAll ni
  --overwrite '*' para forzar una instalación.

## Estado de validación

El workflow YAML y los scripts pasaron validación sintáctica. El verificador
fue probado criptográficamente con paquetes/índices **sintéticos** y una clave
efímera en memoria: acepta firmas válidas, rechaza archivo modificado, firma
ausente y huella incorrecta. Para repetir: `python3 tests/test_verifier.py`
(requiere python-cryptography solo para este test, no para el verificador normal).
No se ha compilado un paquete real ni probado pacman porque el entorno usado
para preparar el kit es Debian, carece de makepkg/repo-add/pacman y no tiene el
checkout original. No se ha generado una clave de producción, no se ha creado o
publicado el repositorio y no se ha tocado la ISO.

## Referencias oficiales

- https://man.archlinux.org/man/repo-add.8
- https://man.archlinux.org/man/pacman.conf.5
- https://man.archlinux.org/man/pacman-key.8
- https://docs.github.com/es/pages/getting-started-with-github-pages/github-pages-limits
- https://docs.github.com/es/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages
- https://docs.github.com/en/billing/concepts/product-billing/github-actions
