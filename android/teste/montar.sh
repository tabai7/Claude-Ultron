#!/usr/bin/env bash
# Monta a voz falsa, usada só por testar.py: android/pronto/voz-falsa.apk
set -euo pipefail
cd "$(dirname "$0")"
ferramentas=$(ls -d "$ANDROID_HOME"/build-tools/* | grep -E '/[0-9.]+$' | sort -V | tail -1)
plataforma=$(ls -d "$ANDROID_HOME"/platforms/android-* | grep -E -- '-[0-9.]+$' | sort -V | tail -1)/android.jar
pronto=../pronto/teste
rm -rf "$pronto" && mkdir -p "$pronto"
"$ferramentas/aapt2" link -o "$pronto/base.apk" -I "$plataforma" --manifest AndroidManifest.xml \
  --min-sdk-version 26 --target-sdk-version 34
javac -Xlint:-options --release 11 -encoding UTF-8 -cp "$plataforma" -d "$pronto" ./*.java
"$ferramentas/d8" --min-api 26 --lib "$plataforma" --output "$pronto" "$pronto"/app/vozfalsa/*.class
(cd "$pronto" && zip -qX base.apk classes.dex)
"$ferramentas/zipalign" -f 4 "$pronto/base.apk" ../pronto/voz-falsa.apk
