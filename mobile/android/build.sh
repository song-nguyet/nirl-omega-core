#!/usr/bin/env bash
# Build NIRL Omega Core APK without Gradle:
# aapt2 compile/link + javac + d8 + zipalign + apksigner.
# Toolchain (override via env): JDK 17 + Android build-tools + platform android.jar.
# On this VM they live under $HOME/android-sdk (zips fetched directly from
# dl.google.com; sdkmanager breaks behind the proxy — see AGENTS.md).
set -euo pipefail
cd "$(dirname "$0")"

export JAVA_HOME="${JAVA_HOME:-$HOME/android-sdk/jdk-17.0.21+9}"
BT="${ANDROID_BUILD_TOOLS:-$HOME/android-sdk/build-tools-tmp/android-16}"
ANDROID_JAR="${ANDROID_JAR:-$HOME/android-sdk/platforms-tmp/android-35/android.jar}"
export PATH="$JAVA_HOME/bin:$BT:$PATH"

for f in "$JAVA_HOME/bin/javac" "$BT/aapt2" "$BT/d8" "$BT/zipalign" "$BT/apksigner" "$ANDROID_JAR"; do
  [ -e "$f" ] || { echo "MISSING toolchain file: $f" >&2; exit 1; }
done

rm -rf build && mkdir -p build/classes build/dex build/res-compiled

# Resources (none beyond manifest today; compile step kept for future res/)
if find res -type f | grep -q .; then
  aapt2 compile --dir res -o build/res-compiled/res.zip
  RES_ZIP=build/res-compiled/res.zip
else
  RES_ZIP=""
fi

aapt2 link -o build/unsigned.apk \
  -I "$ANDROID_JAR" \
  --manifest AndroidManifest.xml \
  -A assets \
  --min-sdk-version 26 --target-sdk-version 35 \
  --version-code 1 --version-name 1.0 \
  $RES_ZIP

javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$ANDROID_JAR" \
  -d build/classes $(find src -name '*.java')

d8 --lib "$ANDROID_JAR" --min-api 26 --output build/dex \
  $(find build/classes -name '*.class')

# Add classes.dex into the APK, align, sign.
(cd build/dex && zip -q ../unsigned.apk classes.dex)
zipalign -f -p 4 build/unsigned.apk build/aligned.apk

if [ ! -f debug.keystore ]; then
  keytool -genkeypair -keystore debug.keystore -storepass android -keypass android \
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=NIRL Omega Core Debug,O=NIRL,C=VN"
  echo "Created debug.keystore (DO NOT COMMIT — see .gitignore)"
fi

apksigner sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android \
  --out nirl-omega-core.apk build/aligned.apk
apksigner verify --verbose nirl-omega-core.apk
echo "Built: $(pwd)/nirl-omega-core.apk ($(stat -c%s nirl-omega-core.apk) bytes)"
