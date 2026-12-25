#!/usr/bin/env bash
# Monta o aplicativo do celular: android/pronto/ultron.apk
# Precisa do Java 17+ e das ferramentas do Android (variável ANDROID_HOME).
set -euo pipefail
cd "$(dirname "$0")"

ferramentas=$(ls -d "$ANDROID_HOME"/build-tools/* | grep -E '/[0-9.]+$' | sort -V | tail -1)
plataforma=$(ls -d "$ANDROID_HOME"/platforms/android-* | grep -E -- '-[0-9.]+$' | sort -V | tail -1)/android.jar
rm -rf pronto && mkdir -p pronto/{telas,gerado,classes,dex}

# As telas do aplicativo usam o mesmo visual da tela do notebook.
cp -r telas/. ../web/estilo.css ../web/nucleo.js ../web/fontes pronto/telas/

"$ferramentas/aapt2" compile --dir res -o pronto/res.zip
"$ferramentas/aapt2" link pronto/res.zip -o pronto/base.apk -I "$plataforma" \
  --manifest AndroidManifest.xml -A pronto/telas --java pronto/gerado \
  --min-sdk-version 26 --target-sdk-version 34 --version-code 1 --version-name 1.0
javac -Xlint:-options --release 11 -encoding UTF-8 -cp "$plataforma" -d pronto/classes \
  $(find codigo pronto/gerado -name '*.java')
"$ferramentas/d8" --release --min-api 26 --lib "$plataforma" --output pronto/dex \
  $(find pronto/classes -name '*.class')
(cd pronto/dex && zip -q ../base.apk classes.dex)
"$ferramentas/zipalign" -f 4 pronto/base.apk pronto/alinhado.apk

# Todo aplicativo Android precisa de uma assinatura. Esta é criada na hora, só para uso
# pessoal: para instalar uma versão nova, desinstale a anterior.
keytool -genkeypair -keystore pronto/assinatura.jks -storepass ultron -alias ultron \
  -keyalg RSA -keysize 2048 -validity 10000 -dname CN=Ultron 2>/dev/null
"$ferramentas/apksigner" sign --ks pronto/assinatura.jks --ks-pass pass:ultron \
  --out pronto/ultron.apk pronto/alinhado.apk
"$ferramentas/apksigner" verify pronto/ultron.apk
ls -l pronto/ultron.apk
