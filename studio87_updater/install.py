"""Download, verify and install one release the user chose. Nothing here runs without a click.

Order is fixed: download (retry with backoff, resume an interrupted download) -> verify SHA256 (refuse on any
mismatch, before anything installed is touched) -> pick the installer the product's INSTALL.txt describes -> run it
-> write the installed-versions record. A plugin bundle replaces the old one only after it was copied and checked;
the old one is kept as the one backup for Roll back, and restored automatically if the new copy fails.
Only ever writes to: the updater's own cache/data folders, the user's VST3 folder (one bundle
folder named in the verified tarball) and whatever the product's own installer does. It never
touches preset or data folders.
"""
import os
import platform
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import backup as B
from . import checksum as C
from . import elevation as EL
from . import installed as I
from . import paths as P
from .github import HttpError, Offline


class InstallError(Exception):
    pass


@dataclass
class Plan:
    method: str          # 'linux-setup' | 'vst3-tarball' | 'flatpak-ext' | 'flatpak-app' | 'exe' | 'pkg' | 'guided'
    file: Path = None
    folder: Path = None
    reason: str = ""


def _glob1(root, pattern):
    hits = sorted(Path(root).glob(pattern))
    return hits[0] if hits else None


def _os_dir(root, system):
    """The folder of the verified zip that holds this system's files: linux/ (or Linux/), else the top folder when
    the zip has no system folders at all (one zip per system). A missing folder means: nothing for this system."""
    root = Path(root)
    try:
        dirs = {p.name.lower(): p for p in root.iterdir() if p.is_dir()}
    except OSError:
        return root / system
    if system in dirs:
        return dirs[system]
    if {"linux", "windows", "macos"} & set(dirs) or (root / "NO-MACOS.txt").is_file():
        return root / system
    return root


def _find_bundle(root, system):
    """A Windows or macOS VST3 bundle shipped inside the verified zip: a .vst3 folder, or an archive holding one."""
    sub = _os_dir(root, system)
    d = _glob1(sub, "*.vst3")
    if d is not None and d.is_dir():
        return "dir", d
    for pat in ("*vst3*.zip", "*vst3*.tar.gz"):
        a = _glob1(sub, pat)
        if a is not None:
            return "archive", a
    return None, None


def choose_plan(product, system, root, linux_target="auto", ext_installed=False, mode="all-users"):
    """Decide how to install from what the verified zip really contains. Pure; no side effects.
    mode 'just-me' (Windows/macOS): the bundle from the zip goes into the per-user VST3 folder when the zip holds one,
    without administrator rights. On Windows a Setup.exe always needs them, so without a bundle it joins the one
    administrator step of the batch (started on its own, each Setup.exe would ask again)."""
    root = Path(root)
    here = _os_dir(root, system)
    m = product.method(system)
    if mode == "just-me" and system in ("windows", "macos") and m in ("exe", "pkg"):
        kind, f = _find_bundle(root, system)
        if f is not None:
            return Plan("vst3-zip", f, reason=kind)
        if system == "windows":
            e = _glob1(here, "*.exe")
            return Plan("exe", e) if e else Plan("guided", folder=root, reason="no Windows installer (.exe) in this release")
        k = _glob1(here, "*.pkg")
        return Plan("pkg-user", k) if k else Plan("guided", folder=root, reason="no macOS installer (.pkg) in this release")
    if m == "none":
        return Plan("guided", folder=root, reason="this product has no installer for this system")
    if m == "guided":
        return Plan("guided", folder=root, reason="follow INSTALL.txt in the opened folder")
    if system == "windows" and m == "exe":
        f = _glob1(here, "*.exe")
        return Plan("exe", f) if f else Plan("guided", folder=root, reason="no Windows installer (.exe) in this release")
    if system == "macos" and m == "pkg":
        f = _glob1(here, "*.pkg")
        return Plan("pkg", f) if f else Plan("guided", folder=root, reason="no macOS installer (.pkg) in this release")
    if system == "linux" and m == "flatpak-app":
        f = _glob1(here, "*.flatpak")
        return Plan("flatpak-app", f) if f else Plan("guided", folder=root, reason="no Flatpak in this release")
    if system == "linux" and m == "vst3":
        setup = _glob1(here, "*-Setup")
        if setup and linux_target == "auto":      # the product's own double click installer: every place at once, app and menu entry too
            return Plan("linux-setup", setup)
        tar = _glob1(here, "*-linux-vst3.tar.gz") or _glob1(here, "*.tar.gz")
        fp = _glob1(here, "*.flatpak")
        folders = [p for p in sorted(here.glob("*.vst3")) if p.is_dir()]
        folder = folders[0] if len(folders) == 1 else None
        want_flatpak = linux_target == "flatpak" or (linux_target == "auto" and ext_installed)
        if want_flatpak and fp:
            return Plan("flatpak-ext", fp)
        if tar and linux_target != "flatpak":
            return Plan("vst3-tarball", tar)
        if folder and linux_target != "flatpak":
            return Plan("vst3-zip", folder, reason="dir")
        if fp and linux_target == "auto":
            return Plan("flatpak-ext", fp)
        return Plan("guided", folder=root, reason="the release has no file for the chosen Linux target")
    return Plan("guided", folder=root, reason="no automatic installer for this combination")


def install_vst3_tarball(tarball, vst3_dir, keep=None, verify=None, only=None):
    """Replace <Name>.vst3 in vst3_dir with the tarball's bundle. Keeps the old one until the new one is in place and checked."""
    return _install_bundle(lambda tmp: C.safe_extract_tar(tarball, tmp, only=only), vst3_dir, keep, verify)


def install_vst3_zip(src, vst3_dir, keep=None, verify=None):
    """Per-user install: a .vst3 folder or an archive holding exactly one, from the verified zip."""
    src = Path(src)
    if src.is_dir():
        return _install_bundle(lambda tmp: Path(shutil.copytree(src, tmp / src.name)), vst3_dir, keep, verify)
    if src.name.endswith(".zip"):
        def get(tmp):
            root = Path(C.safe_extract_zip(src, tmp))
            hits = [p for p in root.rglob("*.vst3") if p.is_dir()]
            if len(hits) != 1:
                raise InstallError("the VST3 archive must hold exactly one .vst3 folder")
            return hits[0]
        return _install_bundle(get, vst3_dir, keep, verify)
    return _install_bundle(lambda tmp: C.safe_extract_tar(src, tmp), vst3_dir, keep, verify)


def bundle_files(target):
    """Every file of an installed bundle, for the install record (so exactly these can be removed or replaced)."""
    t = Path(target)
    return sorted(str(p) for p in t.rglob("*") if p.is_file()) if t.is_dir() else [str(t)]


def _install_bundle(extract, vst3_dir, keep=None, verify=None):
    """Swap one bundle folder in, safely:
       1. extract the verified archive next to the target (same disk), hash every file;
       2. move the old bundle aside, move the new one in, hash the installed copy and compare (and run `verify`);
       3. on ANY failure put the old bundle back (the installed plugin is never left half replaced);
       4. only then hand the old bundle to `keep` (the backup) and delete it.
    A '<name>.vst3.studio87-old' folder therefore always means: a swap that never finished, and this is the last good version."""
    vst3_dir = Path(vst3_dir)
    vst3_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".studio87-", dir=vst3_dir))
    try:
        new = extract(tmp)
        expected = B.tree_hashes(new)
        if not expected:
            raise InstallError("the new bundle is empty; nothing was changed")
        target = vst3_dir / new.name
        old = vst3_dir / (new.name + ".studio87-old")
        old_in_place = False
        try:
            if old.exists():                               # an earlier run was interrupted: put the last good version back first
                if target.exists():
                    os.replace(target, tmp / "unfinished")
                os.replace(old, target)
            if target.exists():
                os.replace(target, old)
                old_in_place = True
        except OSError as e:
            raise InstallError("could not replace the installed plugin (is your DAW still open?): %s" % e)
        try:
            os.replace(new, target)
            if B.tree_hashes(target) != expected:
                raise InstallError("the installed files do not match the verified download")
            if verify is not None:
                verify(target)
        except BaseException as e:
            try:
                if target.exists():
                    os.replace(target, tmp / "failed")     # one move, so nothing half deleted stays behind
            except OSError:
                shutil.rmtree(target, ignore_errors=True)
            if old_in_place:
                try:
                    os.replace(old, target)
                except OSError as e2:
                    raise InstallError("the new copy failed (%s) and the previous version could not be put back (%s). It is safe in %s; close your DAW and install again" % (e, e2, old))
            if isinstance(e, (InstallError, KeyboardInterrupt)):
                raise
            raise InstallError("the new copy failed its check and the previous version was restored: %s" % e)
        if old_in_place:
            if keep is not None:
                try:
                    keep(old)
                except Exception:
                    pass
            try:
                os.replace(old, tmp / "replaced")          # finished: from here on the new version is the good one
            except OSError:
                shutil.rmtree(old, ignore_errors=True)
        return target
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def in_flatpak_sandbox():
    return os.path.exists("/.flatpak-info")


def _host(cmd):
    return ["flatpak-spawn", "--host"] + cmd if in_flatpak_sandbox() else cmd


def same_version_there(result):
    """Flatpak refuses to install a file whose exact build is already in place: nothing to do, not a failure."""
    last = ((result.stderr or result.stdout or "").strip().splitlines() or [""])[-1]
    return result.returncode != 0 and last.rstrip(" .").endswith("already installed")


def open_folder(path, system, runner=subprocess.run):
    if system == "windows":
        os.startfile(str(path))      # noqa: only reached on Windows
    elif system == "macos":
        runner(["open", str(path)])
    else:
        runner(_host(["xdg-open", str(path)]))


# Small programs a product needs beside the plugin. They sit in the product's own verified zip and are started with --install.
# UltraNova: Linux before 7.4 has no driver for the synth; the helper asks for the password once, by itself.
HELPERS = {"linux-ultranova-controller": {"system": "linux", "file": "UltraNova-USB-Helper", "name": "USB helper", "below": (7, 4)}}


def helper_for(repo, system, root, kernel=None):
    """The helper program of this product in the verified folder, or None when there is none or this computer does not need it."""
    h = HELPERS.get(repo)
    if h is None or h["system"] != system:
        return None
    m = re.match(r"(\d+)\.(\d+)", kernel if kernel is not None else platform.release())
    if m and (int(m.group(1)), int(m.group(2))) >= h["below"]:
        return None
    f = _os_dir(root, system) / h["file"]
    return (f, h["name"]) if f.is_file() else None


def run_helper(found, runner=subprocess.run):
    """Returns the sentence for the result line. A helper that fails never makes the finished plugin install a failure."""
    f, name = found
    try:
        os.chmod(f, 0o755)
        r = runner(_host([str(f), "--install"]), capture_output=True, text=True, timeout=600)
        if r.returncode == 0:
            return " The %s is installed too." % name
        why = ((r.stdout or r.stderr or "").strip().splitlines() or ["no message"])[-1].replace("failed: ", "")
    except (OSError, subprocess.SubprocessError) as e:
        why = str(e)
    return " The %s is not ready yet: %s" % (name, why[:200])


def run_plan(plan, system, runner=subprocess.run):
    """Run the chosen installer. Returns a short result text; raises InstallError on failure."""
    if plan.method == "flatpak-ext" or plan.method == "flatpak-app":
        cmd = _host(["flatpak", "install", "--user", "-y", "--noninteractive", "--reinstall", str(plan.file)])
    elif plan.method == "linux-setup":
        os.chmod(plan.file, 0o755)
        cmd = _host([str(plan.file), "--install"])
    elif plan.method == "exe":
        cmd = EL.installer_command("exe", plan.file)
    elif plan.method == "pkg-user":
        cmd = ["installer", "-pkg", str(plan.file), "-target", "CurrentUserHomeDirectory"]
    elif plan.method == "pkg":
        cmd = ["open", "-W", str(plan.file)]
    else:
        raise InstallError("nothing to run for %s" % plan.method)
    try:
        r = runner(cmd, capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.SubprocessError) as e:
        raise InstallError("could not start the installer: %s" % e)
    if r.returncode != 0 and plan.method == "exe":
        raise InstallError(EL.BLOCKED % r.returncode)
    if plan.method in ("flatpak-ext", "flatpak-app") and same_version_there(r):
        return "installer finished"
    if r.returncode != 0:
        tail = ((r.stderr or r.stdout or "").strip().splitlines() or ["no message"])[-1]
        raise InstallError("installer failed (code %s): %s" % (r.returncode, tail[:200]))
    return "installer finished"


def need_address(asset):
    if not asset.url:
        raise InstallError("the download address of this version is not a GitHub release of this product, so it was refused")


def verify_download(zip_path, release, asset, extract_to):
    """Check the zip and everything in it. Returns the extracted root. Raises ChecksumError / UnsafeArchive.
    The zip must match a checksum from OUTSIDE it before it is unpacked: the SHA256SUMS inside only proves it is complete."""
    checked = []
    if asset.sha256:
        C.check_digest(zip_path, asset.sha256, "the download (GitHub's own digest)")
        checked.append("github-digest")
    sums_asset = release.sums_asset()
    if sums_asset is not None:
        # fetched by the caller and passed in via release.sums_text
        text = getattr(release, "sums_text", None)
        if text:
            outer = C.parse_sums(text)
            want = outer.get(asset.name)
            if want is None:
                raise C.ChecksumError("the release's SHA256SUMS does not list %s" % asset.name)
            C.check_digest(zip_path, want, "the download (release SHA256SUMS)")
            checked.append("release-sums")
    if not checked:
        raise C.ChecksumError("this release has no checksum on GitHub to check the download with, so it is not installed")
    root = C.safe_extract_zip(zip_path, extract_to)
    inner = Path(root) / "SHA256SUMS"
    if inner.is_file():
        sums = C.parse_sums(inner.read_text(encoding="utf-8", errors="replace"))
        C.verify_tree(root, sums)
        checked.append("zip-sums")
    return Path(root), checked




@dataclass
class Staged:
    """A verified installer that waits for the ONE elevated helper of the batch."""
    repo: str
    name: str
    file: Path
    version: str
    tag: str
    kind: str                 # 'exe' | 'pkg'
    sha256: str
    zip_path: Path = None


class Installer:
    """Everything the GUI needs for one product. Collaborators are injected so tests need no network."""

    def __init__(self, client, record, system, work_dir, vst3_dir, guided_dir, runner=subprocess.run,
                 linux_target="auto", opener=None, mode="all-users", stage_dir=None, backend=None, backups=None,
                 zip_dir=None, sleep=None, keep_dir=None):
        self.keep_dir = Path(keep_dir) if keep_dir else None        # finished downloads go here instead of being deleted
        self.mode = mode
        self.stage_dir = Path(stage_dir) if stage_dir else Path(guided_dir).parent / "staged"
        self.staged = []        # [Staged] waiting for the one elevated helper (Windows and macOS, 'All users')
        self.client, self.record, self.system = client, record, system
        self.work_dir, self.vst3_dir, self.guided_dir = Path(work_dir), Path(vst3_dir), Path(guided_dir)
        self.runner, self.linux_target = runner, linux_target
        self.opener = opener or (lambda p: open_folder(p, system, runner))
        self.backend = backend if backend is not None else EL.default_backend(system, runner)
        self.backups = backups
        self.zip_dir = Path(zip_dir) if zip_dir else self.work_dir.parent / "zips"
        self.sleep = sleep

    # -- downloads that survive a bad connection ------------------------------
    def zip_path_for(self, product, release, asset):
        return self.zip_dir / ("%s-%s" % (product.repo, P.safe_part(release.tag))) / P.safe_part(asset.name)

    def zip_ready(self, product, release):
        """True when this release's zip is already completely on disk (used offline: install without the network)."""
        a = release.zip_asset(self.system) if release else None
        if a is None:
            return False
        z = self.zip_path_for(product, release, a)
        try:
            return z.is_file() and (not a.size or z.stat().st_size == a.size)
        except OSError:
            return False

    def _fetch_zip(self, product, release, asset, say, cancel):
        need_address(asset)
        z = self.zip_path_for(product, release, asset)
        z.parent.mkdir(parents=True, exist_ok=True)
        if self.zip_ready(product, release):
            say("download", asset.size, asset.size)
            return z
        say("download", 0, asset.size)
        kw = {"sleep": self.sleep} if self.sleep else {}
        try:
            self.client.download(asset.url, z, progress=lambda d, t: say("download", d, t or asset.size), cancel=cancel, **kw)
        except Offline:
            raise InstallError("could not reach GitHub to download this. The part that was downloaded is kept; use Retry failed when the connection is back")
        except HttpError as e:
            raise InstallError("the download failed (HTTP %s)" % e.status)
        except InterruptedError:                 # Stop was clicked (this is an OSError too)
            raise
        except OSError as e:
            raise InstallError("the download was interrupted: %s. The part that was downloaded is kept; use Retry failed" % e)
        return z

    def _prev_version(self, repo, old_bundle):
        v = I.read_bundle_version(old_bundle)
        if v:
            return v
        rec = self.record.get(repo)
        return rec.get("version") if rec else None

    def _keeper(self, p, plan_method, target_dir):
        """Callback that stores the replaced bundle as the one backup. Failure to back up never fails the update."""
        if self.backups is None:
            return None
        rec = self.record.get(p.repo) or {}

        def keep(old):
            real = Path(old).name.replace(".studio87-old", "")
            self.backups.put(p.repo, old, self._prev_version(p.repo, old), rec.get("tag"), plan_method, Path(target_dir) / real, name=real)
        return keep

    def _keep_current(self, p, plan_method):
        """Keep a copy of the plugin that is about to be replaced by the product's own installer, for Roll back."""
        keep = self._keeper(p, plan_method, self.vst3_dir)
        now = Path(self.vst3_dir) / ((p.detect or {}).get("vst3", p.name) + ".vst3")
        if keep is None or not now.is_dir():
            return
        try:
            keep(now)
        except Exception:
            pass

    def install(self, row, ext_installed=False, progress=None, cancel=lambda: False):
        """Returns a result dict {ok, message, method, version}. Raises on refusal (ChecksumError etc.)."""
        p, rel = row.product, row.latest
        if rel is None or rel.zip_asset(self.system) is None:
            raise InstallError("this release has no zip for this system")
        asset = rel.zip_asset(self.system)
        say = progress or (lambda *a: None)
        tag = P.safe_part(rel.tag)
        work = self.work_dir / ("%s-%s" % (p.repo, tag))
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        zip_path = None
        try:
            free = shutil.disk_usage(work).free
            if asset.size and free < asset.size * 3:
                raise InstallError("not enough free disk space for this download")
            zip_path = self._fetch_zip(p, rel, asset, say, cancel)
            sums = rel.sums_asset()
            if sums is not None:
                try:
                    body, _ = self.client.fetch(sums.url)
                except Offline:
                    raise InstallError("could not reach GitHub to read SHA256SUMS; use Retry failed when the connection is back")
                rel.sums_text = (body or b"").decode("utf-8", "replace")
            say("verify", 0, 0)
            try:
                root, checked = verify_download(zip_path, rel, asset, work / "x")
            except (C.ChecksumError, C.UnsafeArchive):
                try:
                    zip_path.unlink()        # a damaged or tampered copy is never reused
                except OSError:
                    pass
                raise
            plan = choose_plan(p, self.system, root, self.linux_target, ext_installed, self.mode)
            say("install", 0, 0)
            ver = rel.version
            if plan.method == "guided":
                dest = self.guided_dir / ("%s %s" % (p.name, tag))
                shutil.rmtree(dest, ignore_errors=True)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(root, dest)
                self.opener(dest)
                self._drop_zip(zip_path)
                return {"ok": True, "method": "guided", "version": ver, "checked": checked,
                        "message": "Downloaded and verified. Opened the folder; follow INSTALL.txt (%s)." % plan.reason}
            if plan.method in ("vst3-tarball", "vst3-zip"):
                names = C.tar_bundles(plan.file) if plan.method == "vst3-tarball" else []
                if len(names) > 1:            # several plugins in one archive: put them all in; Roll back covers single plugins only
                    if self.backups is not None:
                        self.backups.drop(p.repo)
                    paths = [f for n in names for f in bundle_files(install_vst3_tarball(plan.file, self.vst3_dir, only=n))]
                else:
                    fn = install_vst3_tarball if plan.method == "vst3-tarball" else install_vst3_zip
                    paths = bundle_files(fn(plan.file, self.vst3_dir, keep=self._keeper(p, plan.method, self.vst3_dir)))
                self.record.set(p.repo, ver, rel.tag, plan.method, paths)
                self._drop_zip(zip_path)
                kept = self.backups is not None and self.backups.has(p.repo)
                msg = "Installed %s %s. Checksums verified." % (p.name, ver)
                found = helper_for(p.repo, self.system, root)
                if found:
                    msg += run_helper(found, self.runner)
                if kept:
                    msg += " The previous version is kept; Roll back puts it back."
                return {"ok": True, "method": plan.method, "version": ver, "checked": checked, "message": msg, "backup": kept}
            if plan.method == "pkg" or (plan.method == "exe" and not self.backend.is_admin()):
                # All users: stage the verified installer; ONE elevated helper installs the whole batch afterwards.
                self.stage_dir.mkdir(parents=True, exist_ok=True)
                kind = "pkg" if plan.method == "pkg" else "exe"
                keepf = self.stage_dir / ("%s-%s.%s" % (p.repo, tag, kind))
                shutil.copy2(plan.file, keepf)
                self.staged.append(Staged(p.repo, p.name, keepf, ver, rel.tag, kind, EL.sha256_of(keepf), zip_path))
                return {"ok": True, "method": plan.method, "version": ver, "checked": checked, "staged": True,
                        "message": "Verified. Waiting for the one administrator prompt."}
            if plan.method == "linux-setup":
                self._keep_current(p, plan.method)
            run_plan(plan, self.system, self.runner)
            self.record.set(p.repo, ver, rel.tag, plan.method, [])
            self._drop_zip(zip_path)
            found = helper_for(p.repo, self.system, root)
            return {"ok": True, "method": plan.method, "version": ver, "checked": checked,
                    "message": "Installed %s %s. Checksums verified.%s" % (p.name, ver, run_helper(found, self.runner) if found else "")}
        finally:
            shutil.rmtree(work, ignore_errors=True)       # a finished zip stays in the zip folder until the install worked (Retry, offline)

    def finish_batch(self):
        """Run every staged installer through ONE elevated helper. Returns {repo: (ok, message)}."""
        out = {}
        if not self.staged:
            return out
        staged, self.staged = self.staged, []
        jobs = [EL.Job(s.repo, s.name, s.kind, str(s.file), s.sha256, s.version, s.tag) for s in staged]
        try:
            results = self.backend.run_batch(jobs, self.stage_dir)
        except Exception as e:
            results = {s.repo: (False, "could not start the administrator helper: %s" % e) for s in staged}
        for s in staged:
            ok, msg = results.get(s.repo, (False, "no result from the administrator step"))
            if ok:
                self.record.set(s.repo, s.version, s.tag, s.kind if s.kind == "pkg" else "exe", [])
                self._drop_zip(s.zip_path)
            out[s.repo] = (ok, msg)
            try:
                Path(s.file).unlink()
            except OSError:
                pass
        return out

    def _drop_zip(self, z):
        """The install worked: the download is deleted, or moved to the kept installers when the user wants that."""
        if z is None:
            return
        if self.keep_dir is not None:
            try:
                self.keep_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(z), str(self.keep_dir / Path(z).name))
            except OSError:
                pass                                 # no room there: it is deleted below like any other
        try:
            Path(z).unlink(missing_ok=True)
            Path(z).parent.rmdir()
        except OSError:
            pass

    def can_rollback(self, repo):
        return self.backups is not None and self.backups.has(repo)

    def rollback(self, repo):
        """Put the saved previous version of a plugin bundle back. Returns a message; raises InstallError when it cannot."""
        if self.backups is None:
            raise InstallError("no backups are kept here")
        bundle, meta = self.backups.take(repo)
        if bundle is None:
            raise InstallError("there is no saved previous version of this product")
        name = meta.get("name") or Path(bundle).name
        if not str(name).endswith(".vst3") or "/" in str(name) or "\\" in str(name):
            raise InstallError("the saved backup is not usable")
        src = Path(bundle)
        if src.name != name:                       # the backup folder is called 'bundle': give it its real name for the swap
            stage = Path(tempfile.mkdtemp(prefix=".studio87-rb-", dir=self.vst3_dir if self.vst3_dir.is_dir() else None))
            try:
                shutil.copytree(src, stage / name)
                target = install_vst3_zip(stage / name, self.vst3_dir)
            finally:
                shutil.rmtree(stage, ignore_errors=True)
        else:
            target = install_vst3_zip(src, self.vst3_dir)
        ver, tag = meta.get("version"), meta.get("tag")
        if ver:
            self.record.set(repo, ver, tag or ("v" + ver), meta.get("method") or "vst3-zip", bundle_files(target))
        else:
            self.record.forget(repo)
        self.backups.drop(repo)
        return "Rolled back to %s." % (("version " + ver) if ver else "the previous version")

    def uninstall_recorded(self, repo):
        """Remove exactly the files this updater recorded for a per-user install, then forget the record."""
        rec = self.record.get(repo)
        if not rec or rec.get("method") not in ("vst3-tarball", "vst3-zip"):
            return 0
        n = 0
        for f in rec.get("paths", []):
            fp = Path(f)
            try:
                if fp.is_file() or fp.is_symlink():
                    fp.unlink()
                    n += 1
            except OSError:
                continue
        roots = set()
        for f in rec.get("paths", []):
            for anc in Path(f).parents:
                if anc.suffix.lower() == ".vst3":
                    roots.add(anc)
                    break
        for r in roots:                      # only empty folders inside the recorded bundle go; anything else stays
            for dirpath, _dirs, _files in os.walk(r, topdown=False):
                try:
                    os.rmdir(dirpath)
                except OSError:
                    pass
        self.record.forget(repo)
        return n
