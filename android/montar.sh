#!/usr/bin/env bash
# Monta o aplicativo do celular, ainda sem assinatura: android/ultron-VERSAO.apk
# Depois de mudar algo nesta pasta, aumente o número em versao.txt e rode este arquivo.
# Precisa do Java 17+ e das ferramentas do Android (variável ANDROID_HOME).
set -euo pipefail
cd "$(dirname "$0")"

versao=${VERSAO:-$(cat versao.txt)}
destino=${DESTINO:-.}
ferramentas=$(ls -d "$ANDROID_HOME"/build-tools/* | grep -E '/[0-9.]+$' | sort -V | tail -1)
plataforma=$(ls -d "$ANDROID_HOME"/platforms/android-* | grep -E -- '-[0-9.]+$' | sort -V | tail -1)/android.jar
rm -rf pronto && mkdir -p pronto/{telas,gerado,classes,dex} "$destino"

# As telas do aplicativo usam o mesmo visual da tela do notebook.
cp -r telas/. ../web/. pronto/telas/
# Sem o notebook, quem responde à página é o cerebro.js, que precisa vir antes dela.
sed -i 's#<script src="app.js"#<script src="cerebro.js" defer></script>\n  &#' pronto/telas/index.html
grep -q cerebro.js pronto/telas/index.html

"$ferramentas/aapt2" compile --dir res -o pronto/res.zip
"$ferramentas/aapt2" link pronto/res.zip -o pronto/base.apk -I "$plataforma" \
  --manifest AndroidManifest.xml -A pronto/telas --java pronto/gerado \
  --min-sdk-version 26 --target-sdk-version 34 \
  --version-code "$versao" --version-name "$versao"
javac -Xlint:-options --release 11 -encoding UTF-8 -cp "$plataforma" -d pronto/classes \
  $(find codigo pronto/gerado -name '*.java')
"$ferramentas/d8" --release --min-api 26 --lib "$plataforma" --output pronto/dex \
  $(find pronto/classes -name '*.class')
(cd pronto/dex && zip -qX ../base.apk classes.dex)
rm -f "$destino"/ultron-*.apk
"$ferramentas/zipalign" -f 4 pronto/base.apk "$destino/ultron-$versao.apk"
ls -l "$destino/ultron-$versao.apk"
