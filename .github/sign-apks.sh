#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${MANGA_SIGNING_B64:?Missing Android signing keystore}"
: "${MANGA_SIGNING_PASSWORD:?Missing Android signing password}"
(( $# > 0 )) || exit 1
tools=""
# SDK installations can expose build-tools via symlinks.
for candidate in "$ANDROID_HOME"/build-tools/{35.*,36.*,*}/apksigner; do
  if [[ -x "$candidate" ]]; then
    tools="$candidate"
    break
  fi
done
if [[ -z "$tools" ]]; then
  echo "::error::Android SDK apksigner is missing"
  exit 1
fi
echo "Signing with $tools"
key=$(mktemp "$RUNNER_TEMP/manga-sign.XXXXXXXX")
trap 'rm -f "$key"' EXIT
printf '%s' "$MANGA_SIGNING_B64" | base64 --decode > "$key"
unset MANGA_SIGNING_B64
expected=d7e5a3c9c6ff07edb4b2cc5365714c5e9fba47f81cdc41055aff88aee141d47f
for apk in "$@"; do
  echo "Checking $apk"
  [[ -s "$apk" ]] || { echo "::error::APK missing"; exit 1; }
  "$tools" sign --ks "$key" --ks-key-alias manga \
    --ks-pass env:MANGA_SIGNING_PASSWORD --key-pass env:MANGA_SIGNING_PASSWORD \
    --v1-signing-enabled true --v2-signing-enabled true \
    --v3-signing-enabled true --v4-signing-enabled false "$apk"
  info=$("$tools" verify --verbose --print-certs "$apk")
  printf '%s\n' "$info"
  if ! grep -Fiq "certificate SHA-256 digest: $expected" <<< "$info"; then
    echo "::error::Unexpected Android signing certificate"
    exit 1
  fi
  if ! grep -Eq 'Verified using v2 scheme.*true' <<< "$info"; then
    echo "::error::Missing APK Signature Scheme v2"
    exit 1
  fi
  sha256sum "$apk"
done
