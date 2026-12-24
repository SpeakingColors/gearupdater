#!/bin/sh
# Copies the one walnut wood of the suite from a cat-ui checkout: sh tools/sync_wood.sh ../cat-ui
set -e
src="${1:?path to a cat-ui checkout}/assets/wood"
cp "$src/wood-left.jpg" "$src/wood-right.jpg" "$(dirname "$0")/../studio87_updater/assets/"
