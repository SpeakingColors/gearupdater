Studio 87 Gear Updater 0.2.7. A free, open source window that lists every Studio 87 plugin and app, shows which have a newer version on GitHub, and updates them one by one, several at once or all together.

One zip: the Linux Flatpak, the Windows installer (.exe), the macOS package (.pkg), the PDF manual with an interface tour, INSTALL.txt and SHA256SUMS. If the zip holds NO-MACOS.txt instead of a macos folder, this release was built without the macOS package. A separate SHA256SUMS asset lists the zip itself.

New in 0.2.7
- Maximize, full screen and half screen fit the screen exactly. Before, the window grew past the bottom edge.
- A maximized window opens maximized again, and leaving that brings your own size back.
- A window almost as tall as the screen is no longer made smaller at the next start.

New in 0.2.6
- The window opens at the size you gave it last time, made to fit if the screen is smaller.
- Menus: File, Edit, View, Product and Help, in KDE's top bar (the Global Menu widget) and the Mac menu bar. Elsewhere one Menu button holds them. Tested with a stand-in for the KDE bar, not looked at on a real Mac.
- Keep installers (Settings): off, as before, each download is deleted right after it is installed. On, it goes to Studio87-installers in your Downloads folder.
- Linux before 7.4: installing UltraNova Controller also installs its USB helper. Your system asks for your password once.
- New keys: Ctrl+R checks for updates, Ctrl+A selects the list, Ctrl+plus, minus and 0 change the size.

New in 0.2.5
- Linux: a plugin with its own installer (first one: Purrrverb 0.4.1) now goes in every place at once: DAWs installed as a Flatpak, normal DAWs, and the app with its menu entry.

New in 0.2.4
- Linux: the install no longer stops with "requires the runtime org.kde.Platform 6.9 which was not found".
- Linux: Gear Updater updates itself with one click and opens again. From 0.2.3 or older you paste the command it shows one last time.

New in 0.2.3
- A release shows up the moment it is out. Before, it could take up to 3 hours and the app said "Up to date" meanwhile.
- If GitHub cannot confirm the newest releases, the app says so instead of claiming everything is up to date.
- Without internet it always says it shows the saved list.

New in 0.2.2
- Search looks through every product, whatever tab is open, with the best match first. The tab numbers show the matches in each tab, and clearing the search brings you back to where you were.
- It forgives spaces and small typos, and knows makers and kinds of sound: korg, yamaha, reverb, supersaw.
- Nothing found? It suggests the closest name.

New in 0.2.1
- Sign in with GitHub: the code can be selected and copied, and one button copies it and opens the GitHub page.
- Windows asks for administrator rights once per batch, never once per plugin, and the installers stay invisible.
- Browse all products works again when everything is up to date.
- The macOS folder holds only the one package you need.

New in 0.2.0
- A new window: glass panels over soft light, walnut wood sides and the new Studio 87 cat head in coloured glass. Text is now sharp at every size.
- The top says how many updates are ready and shows the progress. Every product says what it is and what is new.
- Safer: an independent review found and fixed weak spots in the administrator step, the downloads and the uninstaller (see CHANGELOG.md).
- The updater updates itself from its own row or with Update all. On Windows the old "Studio 87 Updater" entries are removed, so searching for "gear updater" or "studio 87" finds the right one.
- If you still have the very first version (0.1.0), run this installer once by hand. After that it updates itself.
- Large text in Settings, keyboard control, and Settings that explain themselves.
- SupurrSaw downloads the zip for your system. Before, every system got the Linux zip.
- MultiPaw Compressor, ClawShaper and Purrrstressor install by themselves on Linux instead of only opening the folder, and Hairball and JPurrr-8000 are no longer refused there.
- Meowcorder can be installed from the list.
- New products appear without updating this app: the list now comes with the catalog.
- 12 products added, 66 public products in total. Purrrverb replaces shimmerstuff.

The installers are not code-signed or notarised. Windows may say "unknown publisher" (More info, Run anyway); macOS may need Privacy and Security, Open Anyway. This is not a sign of harm: the code is open and the checksums are in the zip.

The author uses it on Windows to update his own plugins. Every Linux build is installed and opened on a clean test machine first. Nobody has reported from a Mac yet. See ROADMAP.md.
