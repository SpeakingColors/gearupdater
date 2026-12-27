#!/usr/bin/python3
"""A stand-in for Plasma's top bar, for tests: waits for the app to register its window, prints
the menus and clicks items. Usage: menu_host.py ["View/All" "View/Large Text" ...]   Needs python3-gi."""
import sys, threading, time
from gi.repository import Gio, GLib
X = """<node><interface name='com.canonical.AppMenu.Registrar'><method name='RegisterWindow'><arg type='u' direction='in'/><arg type='o' direction='in'/></method><method name='UnregisterWindow'><arg type='u' direction='in'/></method></interface></node>"""
bus = Gio.bus_get_sync(Gio.BusType.SESSION); loop = GLib.MainLoop(); found = []
def called(c, sender, path, iface, method, args, inv):
    if method == 'RegisterWindow': found.append((sender,) + args.unpack())
    inv.return_value(None)
bus.register_object('/com/canonical/AppMenu/Registrar', Gio.DBusNodeInfo.new_for_xml(X).interfaces[0], called, None, None)
Gio.bus_own_name_on_connection(bus, 'com.canonical.AppMenu.Registrar', 0, None, None)
threading.Thread(target=loop.run, daemon=True).start()       # goes on answering: Qt registers, takes back and registers again
for _ in range(30):
    time.sleep(1)
    if found: break
time.sleep(3)
if not found: sys.exit('no window registered a menu')
who, win, path = found[-1]
def ask(method, sig, args): return bus.call_sync(who, path, 'com.canonical.dbusmenu', method, GLib.Variant(sig, args), None, 0, 4000).unpack()
def tree(): return ask('GetLayout', '(iias)', (0, -1, []))[1]
def label(n): return n[1].get('label', '---' if n[1].get('type') else '')
def show(n, d=0):
    for k in n[2]:
        p = k[1]; print('  ' * d + ('[x] ' if p.get('toggle-state') else '') + label(k) + ('  ' + '+'.join(p['shortcut'][0]) if 'shortcut' in p else '') + ('' if p.get('enabled', True) else '  (off)')); show(k, d + 1)
show(tree())
for want in sys.argv[1:]:
    n = tree()
    for part in want.split('/'): n = next(k for k in n[2] if label(k) == part)
    ask('Event', '(isvu)', (n[0], 'clicked', GLib.Variant('s', ''), 0)); time.sleep(1.2)
    n2 = tree()
    try:
        for part in want.split('/'): n2 = next(k for k in n2[2] if label(k) == part)
        print('clicked', want, 'state', n2[1].get('toggle-state'))
    except StopIteration: print('clicked', want)
