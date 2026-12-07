#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
sh "$ROOT/SpeakerRouteLab/build.sh"
OUT="$ROOT/BuildSupport/output/speaker-route-lab"
VERSION=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$ROOT/SpeakerRouteLab/Sources/Info.plist")
PACKAGE="$OUT/JackOverride-$VERSION"
ARCHIVE="$PACKAGE-macOS-Intel.zip"
[ ! -e "$PACKAGE" ] && [ ! -e "$ARCHIVE" ] || {
    printf 'El paquete ya existe; conservalo o retiralo antes de reconstruir: %s\n' "$PACKAGE" >&2
    exit 1
}
mkdir "$PACKAGE"
ditto "$OUT/JackOverride.app" "$PACKAGE/JackOverride.app"
cp "$ROOT/SpeakerRouteLab/Instalar-JackOverride.command" "$PACKAGE/"
chmod 755 "$PACKAGE/Instalar-JackOverride.command"
cp "$ROOT/LICENSE" "$ROOT/THIRD_PARTY_NOTICES.md" "$PACKAGE/"
cp "$ROOT/docs/INSTALL.md" "$PACKAGE/LEEME-INSTALL.md"
ditto -c -k --keepParent "$PACKAGE" "$ARCHIVE"
printf 'Installer archive: %s\n' "$ARCHIVE"
shasum -a 256 "$ARCHIVE"
