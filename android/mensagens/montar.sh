#!/usr/bin/env bash
# Monta o aplicativo opcional das mensagens, ainda sem assinatura: android/mensagens-VERSAO.apk
# Depois de mudar algo nesta pasta, aumente o número em versao.txt e rode este arquivo.
set -euo pipefail
cd "$(dirname "$0")"
versao=$(cat versao.txt)
ferramentas=$(ls -d "$ANDROID_HOME"/build-tools/* | grep -E '/[0-9.]+$' | sort -V | tail -1)
plataforma=$(ls -d "$ANDROID_HOME"/platforms/android-* | grep -E -- '-[0-9.]+$' | sort -V | tail -1)/android.jar
pronto=../pronto/mensagens
rm -rf "$pronto" && mkdir -p "$pronto"/{gerado,classes,dex}
"$ferramentas/aapt2" compile --dir ../res -o "$pronto/res.zip"
"$ferramentas/aapt2" link "$pronto/res.zip" -o "$pronto/base.apk" -I "$plataforma" \
  --manifest AndroidManifest.xml --java "$pronto/gerado" --min-sdk-version 26 --target-sdk-version 34 \
  --version-code "$versao" --version-name "$versao"
javac -Xlint:-options --release 11 -encoding UTF-8 -cp "$plataforma" -d "$pronto/classes" \
  $(find app "$pronto/gerado" -name '*.java')
"$ferramentas/d8" --release --min-api 26 --lib "$plataforma" --output "$pronto/dex" \
  $(find "$pronto/classes" -name '*.class')
(cd "$pronto/dex" && zip -qX ../base.apk classes.dex)
rm -f ../mensagens-*.apk
"$ferramentas/zipalign" -f 4 "$pronto/base.apk" "../mensagens-$versao.apk"
ls -l "../mensagens-$versao.apk"
