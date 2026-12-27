# Changelog

## v0.2.7
- Maximize, full screen and half screen fit the screen exactly. Before, the window grew past the bottom edge.
- A maximized window opens maximized again, and leaving that brings your own size back.
- A window almost as tall as the screen is no longer made smaller at the next start.

## v0.2.6
- The window opens at the size you gave it last time, made to fit if the screen is smaller.
- Menus: File, Edit, View, Product and Help, in KDE's top bar (the Global Menu widget) and the Mac menu bar. Elsewhere one Menu button holds them. Tested with a stand-in for the KDE bar, not looked at on a real Mac.
- Keep installers (Settings): off, as before, each download is deleted right after it is installed. On, it goes to Studio87-installers in your Downloads folder.
- Linux before 7.4: installing UltraNova Controller also installs its USB helper. Your system asks for your password once.
- New keys: Ctrl+R checks for updates, Ctrl+A selects the list, Ctrl+plus, minus and 0 change the size.

## v0.2.5
- Linux: when a plugin comes with its own installer (NAME-Setup, first one: Purrrverb 0.4.1), Gear Updater runs that. The plugin goes everywhere it is needed in one go: DAWs installed as a Flatpak, normal DAWs, and the app with its menu entry.

## v0.2.4
- Linux: fixed "requires the runtime org.kde.Platform 6.9 which was not found". The file now says itself where its one shared package comes from, so Flatpak fetches it, also on a computer without Flathub.
- Linux: the app brings its own Qt and needs only the plain Freedesktop runtime, no longer a KDE runtime that has reached its end of life. An update of a shared Qt can no longer break it.
- Linux: Gear Updater updates itself. Click Update and it installs the new version, closes and opens again; no command to paste. If that fails it still shows the command.
- Linux: a Flatpak plugin whose exact build is already installed is no longer reported as a failure.
- Every Linux build is now installed on a clean machine, opened on X11 and Wayland, and made to update itself before it can be released.

## v0.2.3
- A release shows up the moment it is out. The product list is rebuilt every 3 hours, so a release from the last hours was missing and the app said "Up to date". Now every check also asks GitHub, with one small request, which products changed since the list was built, and looks those up directly.
- When GitHub cannot answer that (its hourly limit), the line under the headline says the newest releases could not be confirmed and how old the list is.
- Fixed: without internet the app could say "Checked at" with the current time while it showed the saved list. It now says it is offline.

## v0.2.2
- Search looks through every product, whatever tab is open: start typing and the All tab opens with every match. Before, it only searched the open tab, so an up to date product was "not found" on Updates.
- While you search, the number on each tab is the matches in it, and a click on a tab narrows the result. Clear the search (the cross or Escape) and you are back on the tab you started from.
- Best match first: names that start with what you typed, then other names, then makers and kinds of sound, then descriptions.
- Forgiving: spaces, doubled letters and small typos do not matter ("mini logue", "supersaw", "whisker wave", "purstressor").
- Makers and kinds of sound work: "yamaha", "korg", "novation", "reverb", "compressor".
- When nothing matches, it offers the closest name ("Did you mean MeowPoly?") and a button to clear the search. When the match is in another tab, it says so and shows it.

## v0.2.1
- Sign in with GitHub: the code can be selected and copied. New buttons: Copy code, and Copy and open GitHub. The browser no longer opens by itself on top of the code.
- Windows: one administrator prompt for the whole batch, also with "Just for me". Every plugin installer used to ask on its own there, because the installers always need administrator rights.
- Windows: plugin installers run without any window or question, and never close your DAW. If a plugin is in use, that one fails with a clear note and Retry failed does it later.
- A check on a real Windows machine (GitHub's) installs plugins through the administrator helper on every push.
- Fixed: Browse all products did nothing when everything was up to date (the empty list lay over the button). A test now checks that every button really gets the click.
- macOS: the zip holds only the finished package, not its two parts.

## v0.2.0 (test build)
- New look: translucent glass panels over soft light in all three looks, the suite's walnut wood sides, and the new Studio 87 cat head in the window and in the icon. Panels open over a blurred window.
- The cat head is drawn in coloured glass, and its colours follow the look you choose.
- The top of the window gives the answer first ("6 updates ready") and shows what is being updated, with a progress bar. One row of tabs instead of two; the list runs to the bottom; the bottom strip is gone and the zoom sits in the header.
- Every product has a real one-sentence description, and a "New" line when its release notes say what changed. Before, most rows repeated the same "test build, one zip" text.
- Bigger pictures: narrow ones sit on a blurred copy of themselves instead of black bars. Products without a release show their picture too.
- Settings redrawn: every choice has a line that says what it does. New: Large text.
- The updater updates itself like any other product: its row shows the version you have, Update works on it, and in Update all it goes last.
- Fixed (Windows): the first version was called "Studio 87 Updater", and its Start menu entries and program stayed behind, so a search for "gear updater" found nothing or the old one opened. The installer now removes them.
- Keyboard: Page Up, Page Down, Ctrl+Home, Ctrl+End, Ctrl+F, Escape; Tab scrolls the focused button into view.
- Fixed: the window was always drawn two pixels too small, so text was never quite sharp, even at 100%.
- Fixed: the result of an update vanished from its row when the list was sorted again.
- Safety, after an independent review of the whole app (each point has a test):
  - macOS, All users: the administrator step could not work and could have run a planted file; it is rewritten.
  - Windows, All users: each installer is copied to a protected folder, checked there and run from there, so nothing can be swapped after the check.
  - Downloads only come from this project's own GitHub releases, also after a redirect, and must match a checksum from outside the zip before it is unpacked.
  - A tampered product list can no longer reach folders outside the updater's own; a studio87:// link can no longer add program options; release notes never load pictures.
  - If putting a plugin back fails, the good copy is always kept and restored next time. Closing the window during an install waits for the running product.
  - The Windows uninstaller removes only what it installed, never other files in the same folder.
- Code: the window is split into small files (theme, widgets, row, panels, app) and unused parts are removed. The mockup is written clean from scratch (`updater-v14.html`, built from `docs/mockup/source`).
- Not released on its own: everything under v0.1.3 is part of this version.

## v0.1.3 (not released, part of v0.2.0)
- Fixed: a release with one zip per system (SupurrSaw) always downloaded the first one, the Linux zip, also on Windows and macOS. Each system now gets its own zip, and a zip for another system is never offered.
- Fixed: installers that sit at the top of the zip (SupurrSaw) or in folders named `Windows`, `macOS` and `Linux` (MultiPaw Compressor, ClawShaper, Purrrstressor) are now found. Before, the app only opened the folder.
- Fixed: a Linux archive with the plugin one folder down (JPurrr-8000) was refused. Now the one `.vst3` folder is taken and nothing else in the archive is unpacked.
- Fixed: Hairball holds two plugins (Hairball and Hairball FX) and was refused on Linux. Both are installed now; there is no Roll back for it.
- Fixed: Meowcorder can be installed from the list. WhiskerWave, Purrr Voice Channel and Purrrverb (was `shimmerstuff`) are found when installed.
- New: the product list comes with the catalog, so new products appear without updating this app. It is checked before use; if anything is odd the built-in list stays.
- 12 products added: MeowPoly, Meowdulator, Pawphet-800, Black Cat, Nine Lives, Streameowr, Tail Chaser, Softer Paws, Meow Flipper, Clipper Claw, PhasePaw, WhiskerWave FM1 (firmware, GitHub link only). 64 public products in total.
- Mockup is now `updater-v12.html`, with the same products and tabs as the app.

## v0.1.2 (test build)
- No administrator prompt at start any more: the manifest and installer no longer ask. The app asks once per batch, only for All users installs of a Setup.exe or .pkg, through one elevated helper that re-checks each installer's SHA256 and runs fixed command lines. Just for me never asks.
- Safe updates: the previous plugin folder is kept (last version, 600 MB cap, cleared in Settings), Roll back puts it back, a failed copy or check restores it by itself, the SHA256 is verified before installed files are touched. Downloads retry with backoff and resume with HTTP Range.
- Update all keeps going after a failure and shows a result list with Retry failed.
- Sign in keeps its token in the keychain, else an encrypted local file (casual protection only, said plainly), else this session only; Settings says which. An expired refresh token falls back to "please sign in again".
- Offline mode for the catalog, product info and screenshots (60 MB cap, Clear in Settings); Install and Update are off with a reason, unless the installer is already downloaded.
- Self update: "Update the updater first" when a newer release exists; the footer shows the version everywhere.
- Plugin link `studio87://open[?product=<repo>]`, registered by the Windows installer, the macOS app and the Linux `.desktop` file; see `docs/plugin-link.md`.
- Product list: `catpro1` is now `SynthCookBook` (Synth Cook Book; an install record under the old name still counts), `td3mo-vst` was removed (its book lives in Synth Cook Book); `purrrvoicechannel` (a design mockup, no release yet) is listed as Not installed with only a GitHub button. Rows with no release show no Install or Changelog button.
- Mockup is now `updater-v11.html` (v9 and v10 are kept in `docs/mockup/versions`).
- No macOS package in v0.1.2: the macOS build queue was stuck, so the release was built without it (the zip holds `NO-MACOS.txt` instead of a `macos` folder). It returns with the next release.
- Manual rebuilt as a visual tour of the real window (read from the app: numbered controls, every hover bubble with range and default, one section per bar and pop-up, an Under the hood page with what is stored where and how big). Every pop-up button now has a hover bubble. `docs/index.html` is the web page of the repo. README, INSTALL.txt, this file and the release notes agree (52 products; downloads retry up to four times).
- Same zip layout and a separate `SHA256SUMS` asset, so v0.1.1 can update to it. Not tested on real machines.

## v0.1.1 (test build)
- Renamed everywhere to Studio 87 Gear Updater. The release zip is now `Studio87-Gear-Updater-v0.1.1.zip` (v0.1.0 used `Studio87-Updater-v0.1.0.zip`); the zip still holds `windows`, `macos` and `linux` folders, a manual, `INSTALL.txt` and `SHA256SUMS`, and a separate `SHA256SUMS` asset lists the zip, so v0.1.0 can update to it.
- New window from the approved mockup: portrait 1047 x 1150, fitted to your screen; corners scale everything, sides change only width or height (960 to 1500 wide, 760 to 1500 high); 310 x 162 thumbnails, two-line descriptions, at most six lines per row, a scrolling list with search and category tabs, Installed and Not installed filters, opens on Updates with an "Everything is up to date" screen.
- All tab: products with an update first, then by name. Buttons say Update, Install, Update all, Install all (never Update all on the Not installed tab).
- Catalog: public Studio 87 repos only, from a `catalog.json` built every 3 hours by a GitHub Action (ETag requests), so the 60 per hour limit is not hit. Private or missing repos are never shown.
- Optional Sign in with GitHub (device flow, no permissions, token in the system keychain).
- Installed-version detection from VST3 `moduleinfo.json` or `Info.plist`, Inno uninstall registry, macOS pkg receipts and `flatpak info`.
- Screenshots from each repo's `docs/screenshot.png`, cached; tinted "no screenshot yet" tile otherwise.
- Install modes All users and Just for me; Windows build starts with an administrator manifest; macOS one prompt per batch; SHA256 checks of GitHub digest, `SHA256SUMS` asset and inner `SHA256SUMS`.

## v0.1.0 (test build)
First release: list, update, changelog, SHA256 verification, Flatpak, Windows installer and macOS package.
