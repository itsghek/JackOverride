#!/bin/sh
set -eu

finish() {
    result=$?
    if [ "$result" -ne 0 ]; then
        printf '\nInstalacion incompleta (codigo %s). Lee el error anterior.\n' "$result" >&2
    fi
    if [ -t 0 ]; then
        printf '\nPulsa Enter para cerrar esta ventana.'
        read -r answer
    fi
}
trap finish EXIT

fail() { printf '%s\n' "$1" >&2; exit 1; }
BASE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
APP="$BASE/JackOverride.app"
APPS="$HOME/Applications"
DEST="$APPS/JackOverride.app"
IDENTIFIER=local.cs4208.output-menu
id_of() { /usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$1/Contents/Info.plist"; }

[ "$(id -u)" -ne 0 ] || fail 'Ejecuta este instalador como tu usuario, sin sudo.'
[ -d "$APP" ] && [ ! -L "$APP" ] || fail 'Falta JackOverride.app junto al instalador.'
[ "$(id_of "$APP")" = "$IDENTIFIER" ] || fail 'El bundle de origen no es JackOverride.'
/usr/bin/codesign --verify --deep --strict "$APP"
"$APP/Contents/MacOS/JackOverride" --can-install
[ ! -L "$APPS" ] && [ ! -L "$DEST" ] || fail 'El destino no puede ser un enlace simbolico.'
mkdir -p "$APPS"
[ "$BASE" != "$(CDPATH= cd -- "$APPS" && pwd)" ] || fail 'Ejecuta el instalador desde la carpeta descargada, no desde Applications.'
if [ -e "$DEST" ]; then
    [ -d "$DEST" ] && [ "$(id_of "$DEST")" = "$IDENTIFIER" ] ||
        fail 'Existe un destino que no es JackOverride; no se reemplazo.'
fi

STAGE=$(mktemp -d "$APPS/.JackOverride-install.XXXXXX")
/usr/bin/ditto "$APP" "$STAGE/JackOverride.app"
/usr/bin/codesign --verify --deep --strict "$STAGE/JackOverride.app"
BACKUP=
if [ -e "$DEST" ]; then
    BACKUP="$STAGE/JackOverride.previous.app"
    mv "$DEST" "$BACKUP"
fi
if ! mv "$STAGE/JackOverride.app" "$DEST"; then
    if [ -n "$BACKUP" ]; then
        mv "$BACKUP" "$DEST" || fail "No se pudo restaurar la copia anterior: $BACKUP"
    fi
    fail "No se pudo activar la app nueva. Revisa $STAGE"
fi
if [ -n "$BACKUP" ]; then
    printf 'Copia anterior conservada en: %s\n' "$BACKUP"
else
    rmdir "$STAGE"
fi

printf 'App instalada en: %s\n' "$DEST"
# Registration runs from the installed bundle, not from the downloaded copy.
if "$DEST/Contents/MacOS/JackOverride" --enable-login; then
    printf 'Instalacion completada con inicio automatico verificado.\n'
else
    result=$?
    printf 'La app esta copiada, pero el inicio automatico NO esta confirmado.\n' >&2
    printf 'Revisa Ajustes del Sistema > General > Items de inicio.\n' >&2
    exit "$result"
fi
printf 'Puedes abrir JackOverride.app ahora. Al abrirla seleccionara Altavoces.\n'
printf 'Si tenias un item de inicio antiguo de IndividualSource, retiralo para evitar duplicados.\n'
