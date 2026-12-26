#!/bin/bash
# Installs the Flatpak on a computer without any Flatpak store set up, opens it, and lets it replace itself.
#   bash packaging/flatpak/check.sh FILE.flatpak OLDER.flatpak     (for a clean test machine, not for your own computer)
f=$(realpath "$1"); older=$(realpath "$2"); id=io.github.speakingcolors.Studio87GearUpdater
fail() { echo "::error::$*"; exit 1; }
if [ -z "$IN_BUS" ]; then
  sudo apt-get update -q; sudo apt-get install -yq flatpak xvfb x11-utils weston dbus-user-session dbus-x11 imagemagick >/dev/null || fail "tools"
  export IN_BUS=1 XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
  sudo mkdir -p "$XDG_RUNTIME_DIR"; sudo chown "$(id -u)" "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
  exec dbus-run-session -- bash "$0" "$f" "$older"
fi
Xvfb :77 -screen 0 1400x1300x24 & sleep 2; export DISPLAY=:77
dbus-update-activation-environment DISPLAY XDG_RUNTIME_DIR      # what every desktop does at login
[ -z "$(flatpak remotes --user --columns=name)" ] || fail "this computer already has a user store, the test would prove nothing"
flatpak install --user -y --noninteractive "$older" > i.log 2>&1 || { cat i.log; fail "install: $(tail -n 3 i.log | tr '\n' ' ')"; }
flatpak list --user --columns=application,branch,origin
miss=$(flatpak run --command=sh $id -c 'find /app/lib/qt -name "*.so*" -exec ldd {} \; 2>/dev/null | grep "not found" | sort -u' | tr -s '\t\n' ' ')
[ -z "$miss" ] || fail "missing libraries: $miss"
running() { flatpak ps --columns=application,pid | grep $id | awk '{print $2}'; }
flatpak run $id > x.log 2>&1 & sleep 15
xwininfo -root -tree | grep -i "gear updater" || { cat x.log; fail "no window on X11: $(tail -n 3 x.log | tr '\n' ' ')"; }
import -window root x11.png; c=$(identify -format %k x11.png); echo "colours on screen: $c"; [ "$c" -gt 3000 ] || fail "the window looks empty ($c colours)"
commit() { flatpak info --user --show-commit $id; }
was=$(commit); old=$(running); [ -n "$old" ] || fail "not running"
# self-update, as the app does it: from inside the sandbox, while it is open
d=$HOME/.var/app/$id/data/selftest; mkdir -p "$d"; cp "$f" "$d/new.flatpak"
flatpak run --command=python3 $id - "$d/new.flatpak" > s.log 2>&1 <<'P' || { cat s.log; fail "self-update: $(tail -n 3 s.log | tr '\n' ' ')"; }
import sys
from pathlib import Path
from studio87_updater import selfupdate as SU
print("scope", SU.scope())
plan = SU.install_flatpak(SU.SelfPlan("instruct", Path(sys.argv[1]), "9.9.9", "", "x"))
print(plan.action, plan.text)
assert plan.action == "restart", plan.text
assert SU.launch(plan, "linux")
P
cat s.log
[ "$(running | wc -l)" -ge 1 ] && kill -0 "$old" || fail "the open window died during the update"
[ "$(commit)" != "$was" ] || fail "still the old build after the update"
flatpak kill $id; sleep 15; new=$(running)
[ -n "$new" ] && [ "$new" != "$old" ] || fail "the new version did not open by itself (was $old, now '$new'); the computer says: $(flatpak run --command=flatpak-spawn $id --host sh -c 'echo "screen $DISPLAY"; timeout 10 flatpak run --command=true '$id 2>&1 | tail -n 4 | tr '\n' ' ')"
# a plugin's own installer (linux/NAME-Setup) must start on the computer itself, not inside the sandbox
printf '#!/bin/sh\n[ "$1" = --install ] && [ ! -e /.flatpak-info ] && touch "%s/ran"\n' "$HOME" > "$d/X-Setup"
flatpak run --command=python3 $id -c "from pathlib import Path; from studio87_updater import install as I; print(I.run_plan(I.Plan('linux-setup', Path('$d/X-Setup')), 'linux'))" || fail "could not run a plugin installer"
[ -e "$HOME/ran" ] || fail "the plugin installer did not run on the computer"
flatpak kill $id; sleep 1; unset DISPLAY
weston --backend=headless --width=1400 --height=1300 --socket=wl-test > w.log 2>&1 & sleep 3
WAYLAND_DISPLAY=wl-test XDG_SESSION_TYPE=wayland flatpak run --env=QT_QPA_PLATFORM=wayland $id > wl.log 2>&1 & sleep 12
[ -n "$(running)" ] || { cat wl.log w.log; fail "does not start on Wayland: $(tail -n 3 wl.log w.log | tr '\n' ' ')"; }
cat x.log wl.log; flatpak kill $id
echo "::notice::installed without a store, opened on X11 and Wayland, replaced itself while open and opened again"
exit 0
