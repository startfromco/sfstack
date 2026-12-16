#!/bin/sh
# Render an SVG app icon to a macOS .icns, plus Dock-size previews.
# Usage: svg-to-icns.sh <icon.svg> <out.icns> [preview dir]
set -eu
svg=$1 out=$2
work=$(mktemp -d)
previews=${3:-$work/previews}
mkdir -p "$previews" "$work/icon.iconset"

# 1024px render with a transparent background. Chrome draws SVG text and filters
# the way a browser does; Quick Look is the fallback when Chrome is missing.
chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
abs=$(cd "$(dirname "$svg")" && pwd)/$(basename "$svg")
if [ -x "$chrome" ]; then
  "$chrome" --headless --disable-gpu --hide-scrollbars --default-background-color=00000000 \
    --window-size=1024,1024 --screenshot="$work/icon.png" "file://$abs" >/dev/null 2>&1
else
  qlmanage -t -s 1024 -o "$work" "$svg" >/dev/null
  mv "$work/$(basename "$svg").png" "$work/icon.png"
fi
[ "$(sips -g pixelWidth "$work/icon.png" | awk '/pixelWidth/ {print $2}')" = 1024 ] || {
  echo "render is not 1024px wide" >&2; exit 1; }

for s in 16 32 128 256 512; do
  sips -z $s $s "$work/icon.png" --out "$work/icon.iconset/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2))
  sips -z $d $d "$work/icon.png" --out "$work/icon.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$work/icon.iconset" -o "$out"

# What the Dock and Finder show: judge the icon at these sizes, not at 1024.
cp "$work/icon.png" "$previews/1024.png"
for s in 32 64 128; do sips -z $s $s "$work/icon.png" --out "$previews/$s.png" >/dev/null; done
echo "icns: $out"
echo "previews: $previews"
