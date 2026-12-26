# Studio 87 Gear Updater

<p align="center"><a href="https://ko-fi.com/studio87"><img src="https://raw.githubusercontent.com/SpeakingColors/.github/main/assets/kofi-banner.svg" alt="Support Studio 87 on Ko-fi" width="440"></a></p>

One window that lists every Studio 87 plugin, VST, FX and app, shows which ones have a newer version on GitHub, and updates them one by one, several at once, or all together. Free and open source, made mainly for the author, so it is built to be quick.

![Studio 87 Gear Updater](docs/screenshot.png)

*The screenshot is the real window rendered offscreen with the real GitHub data of the day; the "installed" versions are staged on purpose so every state shows (see Honest status).*

**TLDR**
- **Product list:** 66 public products. The list comes with the catalog, so a new plugin shows up without updating this app. Old repo names (`catpro1`, `shimmerstuff`) still count as Synth Cook Book and Purrrverb. Products with no release yet have only a GitHub button.
- The top says how many updates are ready. Each row has a big screenshot, what the product is in one sentence, the version you have and the new one, what is new, the date, the size and how it gets installed. Buttons: Update or Install, Changelog, GitHub, and Roll back when there is a previous version.
- The full public Studio 87 catalog in one scrolling list (mouse wheel, touchpad or keys; no scrollbars). It opens on Updates, with an "Everything is up to date" screen when there is nothing to do. Search filters as you type. Tabs: Updates, All (updates first, then by name), VST and FX, Synths, Controllers, Apps and logue, Installed, Not installed. Private and unavailable repos are never shown.
- Buttons say what they will do: Update all / Update selected only count real updates; on the Not installed tab it says Install all, and a row says Install; a mixed selection says Apply selected (N updates, M installs).
- It checks GitHub **only when you open it or click "Check for updates"**. No timers, no background polling, no auto-start.
- The only network use is read-only requests for public GitHub data and the download of a release zip you chose. The User-Agent is the generic `Studio87-GearUpdater`.
- Nothing is installed without a click. Every download is checked against `SHA256SUMS` first and **refused on a mismatch**, before any installed file is touched.
- Your presets and data folders are never touched.
- **New in 0.2.0:** a new window: glass panels on soft light, the walnut wood and the new cat head of the suite, a summary on top, one row of tabs, a real description and a "what is new" line for every product, a Large text setting, keyboard control, and sharp text at every size (the old window was always drawn two pixels too small). Settings, About, Changelog, Results and the others are redrawn to match.
- **Fixed since 0.1.2:** each system gets its own zip when a release has one per system (SupurrSaw used to download the Linux zip everywhere); MultiPaw Compressor, ClawShaper, Purrrstressor, Hairball and JPurrr-8000 install by themselves on Linux; 12 newer products are listed.
- **Since 0.1.2:** the app always starts as a normal user (no administrator prompt at start; it asks once per batch, only for "All users" installs); the version before an update is kept and Roll back puts it back; a failed copy restores the old version by itself; downloads retry (up to four times) and resume; one failed product never stops Update all (a result list with Retry failed); sign in falls back from the keychain to a local file to this session only; offline mode shows the saved list; the updater tells you when a newer updater exists; plugins can open it with a `studio87://` link.
- The installers are **not code-signed**; the app says so where it matters.

## Install (double click, no terminal)
Get `Studio87-Gear-Updater-vX.Y.Z.zip` from the [Releases page](https://github.com/SpeakingColors/gearupdater/releases) (v0.1.0 was called `Studio87-Updater-v0.1.0.zip`; the layout of the zip is the same since then, so the updater can update itself) and follow `INSTALL.txt` inside it. The PDF manual is inside too, and [here](https://github.com/SpeakingColors/gearupdater/blob/main/docs/Studio87-GearUpdater-manual.pdf) (an interface tour of the real window, every hover bubble, and an Under the hood page):
- **Linux (Bazzite KDE and others):** double click `linux/Studio87-GearUpdater.flatpak`, then Install in the software centre, for this user only. If the software centre says the file or a runtime was not found, use a terminal: type "flatpak install --user " (with the space), drag the .flatpak file into the terminal window, press Enter.
- **Windows:** run `windows/Studio87-GearUpdater-Setup.exe` (unknown-publisher warning: More info, Run anyway).
- **macOS:** open `macos/Studio87-GearUpdater-macOS.pkg` (Privacy and Security, Open Anyway if blocked). If the zip holds `NO-MACOS.txt` instead of a `macos` folder, that release was built without a macOS package (v0.1.2 was).

Each installer comes with an uninstaller that removes everything it installed; the updater's own settings stay unless you choose to delete them.

## How it works
1. On open it shows the list saved last time at once, then asks GitHub for the releases of every product in `studio87_updater/products.json` (one small read-only request per product, using ETags so unchanged answers cost nothing).
2. **Installed version** is read from what is really on the computer, never guessed: the VST3 bundle's own metadata (`moduleinfo.json`, or `Info.plist` on macOS), the Flatpak list, and the `installed-versions.json` this updater writes after it installs something (trusted only while the thing it installed is still there). Otherwise the row says *Not installed* or *Installed version unknown*.
3. **Update** downloads the release zip, verifies it, then follows the product's own `INSTALL.txt` route:
   - Linux: the VST3 tarball into `~/.vst3`, or the Flatpak extension if that product's extension is already installed (Settings can force either). Standalone apps: their Flatpak.
   - Windows: runs the release's `Setup.exe` silently. macOS: opens the `.pkg` in Installer.
   - Anything without a known installer (logue units, apps that ship an `install.sh`, a zip without the expected files): **guided**. It downloads and verifies, opens the folder, and shows you `INSTALL.txt`. It never runs scripts it does not know.
4. Verification (at least one source is required, all that exist must match): GitHub's own SHA-256 digest of the zip, a `SHA256SUMS` release asset that lists the zip, and the `SHA256SUMS` inside the zip for every file. The zip is unpacked safely (no path tricks, no symlinks, a plugin tarball must hold exactly one `.vst3` folder). These checks prove the download is intact and is what the release published; they are not a signature and do not prove who made it.

## Decisions (kept simple on purpose)
- **GUI toolkit: Qt 6 through PySide6 (Python).** Native on KDE, ships as a Flatpak on the plain Freedesktop runtime with its own trimmed Qt (an update of a shared Qt can never break it), as a PyInstaller build for Windows and macOS, and renders offscreen in CI for the screenshot and tests.
- **Layout:** ported from the approved mockup (`docs/mockup/updater-v16.html`, open `docs/mockup/index.html` to try it; its source is in `docs/mockup/source`, older versions in `docs/mockup/versions`). Default design size 1047 x 1150 (portrait), scaled down to fit your screen, never larger than it. Dragging a corner scales everything; a side changes only the width (960 to 1500) and the layout adapts; top or bottom changes only the height (760 to 1500) and shows more rows, text re-wraps and thumbnails keep their size. Double click on a wood side, or a click on the zoom percent, resets the size. The suite's walnut wood sides (copied from cat-ui with `tools/sync_wood.sh`), hover bubbles after one second, three looks in Settings (Neon Navy, Purple Soda Pop, PurrOne; PurrOne is the default).
- **Light:** no animation timers; the only timer is the one-second hover bubble. Network work runs on a thread pool; thumbnails are decoded as rows are shown.
- **Manifest:** `studio87_updater/products.json` maps repo to display name, kind (`vst3`, `controller`, `logue`, `app`, `unknown`), install method per OS, and where to look for the installed copy. Kinds and display names come from the repo names; `detect` hints (bundle and Flatpak names) were read from each product's own `release.yml` and are only filled in where that was done. Repos found on GitHub that are not in the file are listed as **view on GitHub**.
- **Catalog:** a scheduled workflow (`.github/workflows/catalog.yml`, every 3 hours) builds one `catalog.json` plus small thumbnails, together with the current product list, from the public API and publishes them on the `catalog` branch. The app fetches that single file by default (with ETag conditional requests), so it does not need an API request per product. Because that file can be 3 hours old, each check also makes one API request for the list of repos with their last push time, and asks directly only for the products that changed since the file was built (installed ones first, at most 30); a published release always counts as a change. If GitHub cannot answer, the catalog is used and the window says that the newest releases could not be confirmed. If the catalog cannot be read it falls back to the API, one request per product, and stops asking when the limit is reached.
- **Optional sign in:** Settings, Sign in with GitHub (OAuth device flow, no permissions requested) raises the API limit to 5000 per hour. The token is kept in your system keychain when there is one; if not, in an encrypted file in the app's own folder (permissions 0600, key from a random secret stored next to it); if that is not possible, only for this session. Settings says which. **Honest limit:** the file route is casual protection only. The key sits beside the file, so it keeps the token out of plain sight and from other accounts, but not from a program running as you. The token is never logged. An expired refresh token falls back to "please sign in again"; the catalog keeps working without sign in.
- **Install modes:** All users (default on Windows and macOS) or Just for me (Windows `%LOCALAPPDATA%\Programs\Common\VST3`, macOS `~/Library/Audio/Plug-Ins/VST3`, Linux `~/.vst3`). **The app itself never needs administrator rights and starts without a prompt (v0.1.2; v0.1.1 asked at start).** Only "All users" installs of a Windows Setup.exe or a macOS .pkg need them: the app then starts one elevated helper for the whole batch (one UAC prompt on Windows, one password prompt on macOS). The helper reads a job file from the app's staging folder, re-checks each installer's SHA256, and runs fixed command lines; it takes no commands or paths from the file. "Just for me" prompts only for releases that hold nothing but an installer, also once per batch.
- **Safe updates:** for plugin folders the app copies itself (Linux tarball and "Just for me" zip route) the previous version is kept under `Studio 87/Gear Updater/backups` (last version per product, 600 MB cap, Settings clears it) and Roll back puts it back in one click. If the new copy fails its check, the old one is restored automatically. A Setup.exe, .pkg or Flatpak is run as it is and cannot be taken back by the updater, so those rows have no Roll back. Downloads retry up to four times with backoff (1.5, 3, 6 and 12 seconds) and resume with an HTTP Range request.
- **Offline mode:** only the catalog, product info and screenshots are cached (60 MB cap, Settings clears it); never plugin files. Offline shows "Offline, showing saved list from <date>", Install and Update are off with a tooltip unless the installer zip was already downloaded.
- **Self update:** on open it compares its version with the newest gearupdater release; if newer, "A newer Gear Updater is ready" appears at the top. Windows runs the new Setup and exits; macOS opens the .pkg; the Linux Flatpak installs the new version over itself, closes and opens again (it shows the command if that fails). About shows the version.
- **Plugin link:** `studio87://open[?product=<repo>]` (see `docs/plugin-link.md`). Only `open` and `product` are read, the product must exist in the catalog, nothing is executed, only one window exists.
- **Screenshots:** each repo's `docs/screenshot.png`, cached locally. Products without one show a tinted "no screenshot yet" tile; nothing is faked.

## Develop
```
python3 -m unittest discover tests          # pure core + firmware checker + GUI smoke tests (GUI ones skip without PySide6)
python3 tools/mutation_check.py             # applies deliberate bugs one at a time; the tests must catch every one
python3 -m studio87_updater --list          # same checks in the terminal, no GUI
python3 -m studio87_updater                 # the window (needs PySide6)
git clone -b catalog https://github.com/SpeakingColors/gearupdater ../catalog-branch      # today's products and pictures
CATALOG_DIR=../catalog-branch python3 tools/make_screenshot.py   # renders the real window
CATALOG_DIR=../catalog-branch python3 tools/make_tour.py         # re-shoots docs/tour (controls, badges, hover bubbles read from the real window)
python3 tools/make_mockup.py ../catalog-branch                   # rebuilds the interactive mockup from docs/mockup/source
python3 tools/make_manual.py Studio87-GearUpdater-manual.pdf  # builds the PDF manual from docs/manual.txt and docs/tour
```
Releases: run the `release` workflow by hand with a tag (`inputs[tag]=v0.2.5`). It builds the Flatpak, the Windows installer, the macOS package and the PDF manual, and publishes one zip plus a separate `SHA256SUMS` asset as a release.

## Honest status
Verified: the unit and GUI smoke tests, the deliberate-bug check, CI runs, and the offscreen render of the real window. For this version the install route of every real release was checked against its real zip for Windows, macOS and Linux, and every plugin with a Linux build was downloaded, verified and installed for real into a VST3 folder on a Linux test machine (not opened in a DAW).
**The author uses it on Windows to update his own plugins. On Linux he installed the Flatpak on Bazzite; every release is also installed, opened (X11 and Wayland) and made to update itself on a clean Linux test machine. Nobody has reported from a Mac yet.** The new administrator helper, roll back, the `studio87://` registrations (registry, Info.plist, `.desktop`), self update and the file token store are covered by unit tests with fake backends only.
**Not verified:** plugin installers run by this version on Windows, anything on macOS, Windows and macOS builds and installers, the macOS `.pkg` and uninstaller, and the Linux "Flatpak DAW" route. The `docs/screenshot.png` shows staged installed versions (a temporary fake VST3 folder with older version numbers) because the build machine has no real plugins installed. See `ROADMAP.md`.

## Also in this repo: firmware file checker (early)
`gear_updater/` is the earlier tool that checks firmware files and lists MIDI ports. It does not flash anything; each device's update protocol must first be captured and verified (see `docs/DESIGN.md`).
```
python3 gear_updater/gear_updater.py ports            # list ALSA MIDI ports (needs amidi)
python3 gear_updater/gear_updater.py dry-run FW.syx   # check a file and print what a flash would involve
```

## Fonts and licence
Fonts: Barlow Condensed and JetBrains Mono (SIL OFL, see `studio87_updater/assets`). Licence: AGPL-3.0-or-later, except the cat head logo (see `LOGO.txt`). Support is optional: ko-fi.com/studio87.
