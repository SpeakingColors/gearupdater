"""Administrator rights, asked for only when they are needed and only once per batch.

The updater itself ALWAYS starts as a normal user (no administrator manifest, no relaunch at start). Only when the
install mode is 'All users' and a batch holds installers that need administrator rights (a Windows Setup.exe, a macOS
.pkg) does it start ONE elevated helper for the whole batch:
  Windows: this same program again with `--elevated-run <job file> <its sha256>` through ShellExecute 'runas' (one UAC prompt).
  macOS:   one `osascript ... with administrator privileges` that runs every staged .pkg.
'Just for me' never prompts. When the app already runs as administrator nothing is prompted at all.

What the helper may do is deliberately tiny, because it runs with rights the app does not otherwise have:
  - the staging folder is writable by the user, so nothing in it is trusted: the job file must match the SHA256 given on
    the helper's own command line (on macOS the whole script is that command line), so it cannot be changed while the
    prompt is up;
  - every installer is first copied into a new folder only an administrator can write to; that copy is checked and run, so
    it cannot be swapped after the check and no file planted beside it is loaded;
  - the command line of each installer is built here from a fixed list, never taken from the job file (no command
    strings, no extra arguments, no paths outside the staging folder).
The logic is pure and tested with a fake backend (tests/helpers.py FakeBackend); the thin ctypes and osascript
launchers at the bottom cannot be exercised off their own operating system.
"""
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

DECLINED = "Administrator permission was not given, so nothing was installed. Nothing was changed."
KINDS = ("exe", "pkg")


# Inno Setup: no window, no questions, no restart, and never close a running DAW (a locked file is a clear failure instead).
QUIET = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/NOCLOSEAPPLICATIONS"]
BLOCKED = "The installer stopped (code %s). A program is probably using the plugin: close your DAW, then use Retry failed."


class ElevationError(Exception):
    pass


@dataclass
class Job:
    repo: str
    name: str
    kind: str            # 'exe' (Windows Setup.exe) or 'pkg' (macOS installer package)
    file: str
    sha256: str
    version: str = ""
    tag: str = ""


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def installer_command(kind, file):
    """The ONLY command lines the elevated side will run. Fixed here, never read from a file."""
    if kind == "exe":
        return [str(file)] + QUIET
    if kind == "pkg":
        return ["/usr/sbin/installer", "-pkg", str(file), "-target", "/"]
    raise ElevationError("unknown installer kind")


def write_job_file(jobs, stage_dir, name="elevated-job.json"):
    """-> (job file, result file, SHA256 of the job file)"""
    stage_dir = Path(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)
    job_path = stage_dir / name
    result_path = stage_dir / "elevated-result.json"
    try:
        result_path.unlink()
    except OSError:
        pass
    data = {"format": 1, "result": result_path.name,
            "jobs": [{"repo": j.repo, "kind": j.kind, "file": Path(j.file).name, "sha256": j.sha256} for j in jobs]}
    tmp = job_path.with_suffix(".tmp")
    raw = json.dumps(data).encode("utf-8")
    tmp.write_bytes(raw)
    os.replace(tmp, job_path)
    return job_path, result_path, hashlib.sha256(raw).hexdigest()


def read_job_file(job_path, digest):
    """Validate a job file for the elevated side. Returns (jobs, result_path). Raises ElevationError on anything odd."""
    job_path = Path(job_path).resolve()
    stage = job_path.parent
    try:
        raw = job_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest.lower():
            raise ElevationError("job file changed after it was written; refused")
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        raise ElevationError("job file unreadable")
    if not isinstance(data, dict) or data.get("format") != 1 or not isinstance(data.get("jobs"), list) or not data["jobs"]:
        raise ElevationError("job file has an unknown format")
    res = data.get("result")
    if not isinstance(res, str) or os.sep in res or "/" in res or res.startswith("."):
        raise ElevationError("bad result name")
    jobs = []
    for j in data["jobs"]:
        if not isinstance(j, dict):
            raise ElevationError("bad job")
        kind, fname, sha, repo = j.get("kind"), j.get("file"), j.get("sha256"), j.get("repo")
        if kind not in KINDS or not isinstance(fname, str) or not isinstance(sha, str) or not isinstance(repo, str):
            raise ElevationError("bad job")
        if fname != os.path.basename(fname) or fname in ("", ".", "..") or "/" in fname or "\\" in fname:
            raise ElevationError("installer must sit next to the job file")
        if len(sha) != 64 or any(c not in "0123456789abcdefABCDEF" for c in sha):
            raise ElevationError("bad checksum")
        jobs.append(Job(repo=repo, name=repo, kind=kind, file=str((stage / fname).resolve()), sha256=sha.lower()))
    return jobs, stage / res


def private_folder():
    """A new folder that only this account can write to. In the elevated helper it must not sit in the user's own temp folder
    (whoever owns the parent can rename it away), so on Windows it goes into the system's one, asked from Windows itself."""
    base = None
    if os.name == "nt":
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if not ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf, 260):
            raise ElevationError("could not find the Windows folder")
        base = os.path.join(buf.value, "Temp")
    return Path(tempfile.mkdtemp(prefix="studio87-", dir=base))


def run_jobs(jobs, runner=subprocess.run, timeout=1800):
    """Run installers one after another; a failure never stops the rest. Returns [{'repo','ok','message'}]."""
    out = []
    for j in jobs:
        private = None
        try:
            if not os.path.isfile(j.file):
                raise ElevationError("installer file is missing")
            private = private_folder()
            copy = private / Path(j.file).name
            shutil.copyfile(j.file, copy)
            if sha256_of(copy) != j.sha256.lower():
                raise ElevationError("installer changed after it was verified; refused")
            r = runner(installer_command(j.kind, copy), capture_output=True, text=True, timeout=timeout)
            if r.returncode != 0:
                raise ElevationError(BLOCKED % r.returncode)
            out.append({"repo": j.repo, "ok": True, "message": "Installed."})
        except (ElevationError, OSError, subprocess.SubprocessError) as e:
            out.append({"repo": j.repo, "ok": False, "message": str(e)[:200]})
        finally:
            if private is not None:
                shutil.rmtree(private, ignore_errors=True)
    return out


def helper_main(argv, runner=subprocess.run):
    """Entry of the elevated helper: `--elevated-run <job file> <sha256 of it>`. Writes the result file. Returns an exit code."""
    try:
        i = argv.index("--elevated-run")
        jobs, result_path = read_job_file(argv[i + 1], argv[i + 2])
    except (ValueError, IndexError, ElevationError):
        return 2
    results = run_jobs(jobs, runner)
    tmp = Path("%s.%s.tmp" % (result_path, secrets.token_hex(8)))        # a new file with a name nobody could plant a link at
    with open(tmp, "x", encoding="utf-8") as f:
        json.dump(results, f)
    os.replace(tmp, result_path)
    return 0


def _collect(jobs, results):
    by = {r.get("repo"): r for r in (results or []) if isinstance(r, dict)}
    out = {}
    for j in jobs:
        r = by.get(j.repo)
        out[j.repo] = (bool(r and r.get("ok")), (r or {}).get("message") or "The administrator step did not report a result.")
    return out


class Backend:
    """What Installer needs: is the app already administrator, and run a batch with administrator rights."""

    def is_admin(self):
        return False

    def run_batch(self, jobs, stage_dir):
        """-> {repo: (ok, message)}. ONE prompt for the whole list."""
        raise NotImplementedError


class WindowsBackend(Backend):
    """launcher(exe, params) starts the elevated helper and waits; returns True when it ran, False when the user declined."""

    def __init__(self, launcher=None, admin=None, runner=subprocess.run):
        self.launcher, self._admin, self.runner = launcher or windows_runas_and_wait, admin, runner

    def is_admin(self):
        if self._admin is not None:
            return self._admin()
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def run_batch(self, jobs, stage_dir):
        job_path, result_path, digest = write_job_file(jobs, stage_dir)
        if getattr(sys, "frozen", False):
            exe, params = sys.executable, '--elevated-run "%s" %s' % (job_path, digest)
        else:
            exe, params = sys.executable, '-m studio87_updater --elevated-run "%s" %s' % (job_path, digest)
        try:
            ran = self.launcher(exe, params)
        except OSError as e:
            return {j.repo: (False, "could not start the administrator helper: %s" % e) for j in jobs}
        if not ran:
            return {j.repo: (False, DECLINED) for j in jobs}
        try:
            results = json.loads(Path(result_path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            results = []
        for p in (job_path, result_path):
            try:
                Path(p).unlink()
            except OSError:
                pass
        return _collect(jobs, results)


class MacBackend(Backend):
    """One osascript prompt runs a small shell script that installs every staged .pkg and prints each result."""

    def __init__(self, runner=subprocess.run):
        self.runner = runner

    def run_batch(self, jobs, stage_dir):
        try:
            r = self.runner(osascript_command(pkg_script(jobs)), capture_output=True, text=True, timeout=3600)
            ran, tail = r.returncode == 0, ((r.stderr or r.stdout or "").strip().splitlines() or ["no message"])[-1][:160]
        except (OSError, subprocess.SubprocessError) as e:
            ran, tail = False, str(e)[:160]
        if not ran:
            return {j.repo: (False, "The administrator step failed or was cancelled: %s" % tail) for j in jobs}
        rc = dict(ln.split(None, 1) for ln in r.stdout.splitlines() if len(ln.split()) == 2)
        out = {}
        for i, j in enumerate(jobs):
            v = rc.get(str(i), "unknown").strip()
            out[j.repo] = (True, "Installed (one administrator prompt for the batch).") if v == "0" else \
                          (False, "installer changed after it was verified; refused" if v == "changed" else "installer failed (code %s)" % v)
        return out


def _q(p):
    return "'" + str(p).replace("'", "'\\''") + "'"


def pkg_script(jobs):
    """Shell script (one line) for ONE elevated run. For each .pkg: copy it into a folder only root can write to, check the
    copy, install the copy, print '<index> <exit code>'. It reads no script and writes no file in the user's folders."""
    parts = ["d=$(/usr/bin/mktemp -d /private/tmp/studio87.XXXXXXXX) || exit 1"]
    for i, j in enumerate(jobs):
        parts.append('p="$d/%d.pkg"; /bin/cp %s "$p"; if [ "$(/usr/bin/shasum -a 256 "$p" | /usr/bin/cut -d" " -f1)" = "%s" ]; '
                     'then /usr/sbin/installer -pkg "$p" -target / >/dev/null 2>&1; rc=$?; else rc=changed; fi; /bin/rm -f "$p"; echo "%d $rc"'
                     % (i, _q(j.file), j.sha256.lower(), i))
    parts.append('/bin/rm -rf "$d"; exit 0')
    return "; ".join(parts)


def osascript_command(script):
    """The script goes in as an argument, so AppleScript quoting never touches it."""
    return ["osascript", "-e", "on run argv", "-e", "do shell script (item 1 of argv) with administrator privileges", "-e", "end run", script]


def windows_runas_and_wait(exe, params):
    """ShellExecuteExW 'runas' and wait for the process. False when the user declines the UAC prompt. Windows only."""
    import ctypes
    from ctypes import wintypes

    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]
    SEE_MASK_NOCLOSEPROCESS = 0x40
    info = SEI()
    info.cbSize = ctypes.sizeof(SEI)
    info.fMask = SEE_MASK_NOCLOSEPROCESS
    info.lpVerb, info.lpFile, info.lpParameters, info.nShow = "runas", exe, params, 0
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
        return False          # 1223: the user clicked No on the UAC prompt
    if info.hProcess:
        ctypes.windll.kernel32.WaitForSingleObject(info.hProcess, 3600 * 1000)
        ctypes.windll.kernel32.CloseHandle(info.hProcess)
    return True


def default_backend(system, runner=subprocess.run):
    if system == "windows":
        return WindowsBackend(runner=runner)
    if system == "macos":
        return MacBackend(runner=runner)
    return Backend()
