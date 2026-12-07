#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUT="$ROOT/BuildSupport/output/speaker-route-lab"
mkdir -p "$OUT"
xcrun clang -arch x86_64 -mmacosx-version-min=14.0 -fobjc-arc \
    -Wall -Wextra -Werror -framework Foundation -framework IOKit \
    "$ROOT/SpeakerRouteLab/Sources/probe.m" -o "$OUT/cs4208-probe"
printf 'Built: %s/cs4208-probe\n' "$OUT"
xcrun clang -arch x86_64 -mmacosx-version-min=14.0 -fobjc-arc \
    -Wall -Wextra -Werror -framework Foundation -framework CoreAudio \
    "$ROOT/SpeakerRouteLab/Sources/route.m" -o "$OUT/cs4208-route"
printf 'Built: %s/cs4208-route\n' "$OUT"
APP="$OUT/JackOverride.app"
mkdir -p "$APP/Contents/MacOS"
cp "$ROOT/SpeakerRouteLab/Sources/Info.plist" "$APP/Contents/Info.plist"
cp "$OUT/cs4208-route" "$APP/Contents/MacOS/cs4208-route"
xcrun clang -arch x86_64 -mmacosx-version-min=14.0 -fobjc-arc \
    -Wall -Wextra -Werror -framework Cocoa -framework ServiceManagement \
    "$ROOT/SpeakerRouteLab/Sources/main.m" -o "$APP/Contents/MacOS/JackOverride"
codesign --force --sign - "$APP/Contents/MacOS/cs4208-route"
codesign --force --sign - "$APP"
printf 'Built: %s\n' "$APP"