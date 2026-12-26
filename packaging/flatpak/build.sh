#!/bin/bash
# Builds the Flatpak: bash packaging/flatpak/build.sh OUT.flatpak   (used by release.yml and flatpak-check.yml)
set -ex
out=$(realpath -m "$1"); cd "$(dirname "$0")/../.."
QT=6.12.1
hub=https://dl.flathub.org/repo/flathub.flatpakrepo
id=io.github.speakingcolors.Studio87GearUpdater
sudo apt-get update -q; sudo apt-get install -yq flatpak flatpak-builder
w=$(mktemp -d)
python3 -m pip download -q --only-binary=:all: --no-deps --python-version 3.13 --platform manylinux_2_34_x86_64 -d "$w" "PySide6-Essentials==$QT" "shiboken6==$QT"
mkdir "$w/x"; for f in "$w"/*.whl; do unzip -q "$f" -d "$w/x"; done
rm -rf packaging/flatpak/_qt; python3 packaging/flatpak/trim_qt.py "$w/x" packaging/flatpak/_qt
rm -rf "$w"
flatpak remote-add --user --if-not-exists flathub $hub
flatpak-builder --user --force-clean --install-deps-from=flathub --repo=repo build-dir packaging/flatpak/$id.yml
test -f build-dir/files/bin/studio87-gearupdater
mkdir -p "$(dirname "$out")"
# --runtime-repo: the file itself says where the shared package comes from, so a computer without Flathub can fetch it
flatpak build-bundle --runtime-repo=$hub repo "$out" $id
ls -la "$out"
