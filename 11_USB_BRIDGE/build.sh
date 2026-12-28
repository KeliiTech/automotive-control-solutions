#!/bin/bash
# Build the ACS USB Bridge APK. Mirrors ~/obdbridge-src/build.sh (Springtide BLE bridge):
# same SDK, same debug keystore, javac --release 8, python3 zipfile packaging.
set -e
SDK="$HOME/Android/Sdk"
BT="$SDK/build-tools/35.0.0"
PLATFORM="$SDK/platforms/android-34/android.jar"
cd "$(dirname "$0")"
rm -rf build
mkdir -p build/obj build/dex
echo "[aapt2] compile res"
"$BT/aapt2" compile --dir res -o build/res.zip
echo "[aapt2] link manifest"
"$BT/aapt2" link -o build/base.apk --manifest AndroidManifest.xml -I "$PLATFORM" build/res.zip
echo "[javac] compile"
javac --release 8 -Xlint:-options -nowarn -cp "$PLATFORM" -d build/obj \
  app/src/com/acs/usbbridge/BridgeService.java \
  app/src/com/acs/usbbridge/LauncherActivity.java
echo "[d8] dex"
"$BT/d8" --release --lib "$PLATFORM" --min-api 26 --output build/dex \
  build/obj/com/acs/usbbridge/*.class
echo "[package]"
cp build/base.apk build/unsigned.apk
(cd build/dex && python3 -c "import zipfile; z=zipfile.ZipFile('../unsigned.apk','a',zipfile.ZIP_DEFLATED); z.write('classes.dex'); z.close()")
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk
"$BT/apksigner" sign --ks debug.keystore --ks-pass pass:springtide --key-pass pass:springtide \
  --out usbbridge.apk build/aligned.apk
"$BT/apksigner" verify --print-certs usbbridge.apk | head -2
echo "BUILT: $(pwd)/usbbridge.apk ($(stat -c%s usbbridge.apk) bytes)"
