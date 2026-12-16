#!/bin/sh
# gh cannot attach images to an issue. Copy the screenshot to a known path,
# show it in Finder and open the issue, so the user can drag it into a comment.
# Usage: stash-screenshot.sh <image> <issue number> [repo owner/name]
set -eu
img=$1 n=$2
repo=${3:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}
dir="$HOME/Desktop/issue-screenshots"
mkdir -p "$dir"
ext=${img##*.}
out="$dir/$(echo "$repo" | tr / -)-$n.$ext"
cp "$img" "$out"
open -R "$out"
gh issue view "$n" --repo "$repo" --web >/dev/null 2>&1 || true
echo "$out"
