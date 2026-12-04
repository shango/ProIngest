#!/bin/bash
# A throwaway installer for ASSISTANT_TASKS 0.3 (plan V3, V4, V5): what a pkg learns about
# the folder it was opened from, and how Ben's Mac treats an unsigned one.
#
# It installs "ProIngest Install Test.app", a placeholder that only shows a message, into
# /Applications, never ProIngest itself. Its postinstall writes what it saw to
# /Library/Application Support/ProIngest/install-test.txt:
#   $1, the package's path (V3: the real folder, or a copy macOS made somewhere else?),
#   $2 and $3, the install location and volume,
#   a listing of the package's folder (can it see the model file beside it?).
# It also writes install-source.json there, as the real pkg will (plan 5.3), so the next
# launch of a ProIngest with Ask looks in that folder for the model file and the manual.
#
#   bash build/pkg_test.sh OUT_DIR     # writes OUT_DIR/ProIngest-Install-Test.pkg (macOS only)
set -euo pipefail

out="${1:?give the folder to write the pkg into}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

app="$work/root/ProIngest Install Test.app"
mkdir -p "$app/Contents/MacOS" "$work/scripts" "$out"

cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key><string>io.github.shango.proingest.installtest</string>
  <key>CFBundleName</key><string>ProIngest Install Test</string>
  <key>CFBundleExecutable</key><string>install-test</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1</string>
</dict>
</plist>
PLIST

cat > "$app/Contents/MacOS/install-test" <<'APP'
#!/bin/bash
osascript -e 'display dialog "The ProIngest install test is installed. You can drag it to the Trash." buttons {"OK"} default button 1'
APP
chmod +x "$app/Contents/MacOS/install-test"

cat > "$work/scripts/postinstall" <<'POST'
#!/bin/bash
support="/Library/Application Support/ProIngest"
report="$support/install-test.txt"
mkdir -p "$support"
folder="$(dirname "$1")"
escaped="$(printf '%s' "$folder" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g')"
printf '{"folder": "%s"}\n' "$escaped" > "$support/install-source.json"
{
  echo "when: $(date)"
  echo "package (\$1): $1"
  echo "install location (\$2): $2"
  echo "volume (\$3): $3"
  echo "the package's folder:"
  ls -la "$(dirname "$1")" 2>&1
} > "$report"
exit 0
POST
chmod +x "$work/scripts/postinstall"

pkgbuild --root "$work/root" --scripts "$work/scripts" --install-location /Applications \
  --identifier io.github.shango.proingest.installtest --version 1 \
  "$out/ProIngest-Install-Test.pkg"
echo "wrote $out/ProIngest-Install-Test.pkg"
