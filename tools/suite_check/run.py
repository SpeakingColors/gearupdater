"""Suite check: install the public download of every product on this machine, open each plugin in SuiteHost, take a picture.
   run.py HOST OUT_FOLDER [repo ...]        For throwaway machines only: it runs the installers."""
import json, os, platform, re, shutil, subprocess, sys, tarfile, time, urllib.request, zipfile
from pathlib import Path
SYS = {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")
HERE = Path(__file__).resolve().parents[2]
host, out, only = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3:]
if os.environ.get("GITHUB_ACTIONS") != "true" and os.environ.get("SUITE_CHECK_THROWAWAY") != "yes":
    sys.exit("This empties the VST3 folder and runs installers: it only runs on GitHub's machines (or with SUITE_CHECK_THROWAWAY=yes on a machine you can wipe).")
out.mkdir(parents=True, exist_ok=True); work = out.parent / "suite-work"
VST3 = {"windows": Path(os.environ.get("CommonProgramFiles", "C:/Program Files/Common Files")) / "VST3", "macos": Path("/Library/Audio/Plug-Ins/VST3"), "linux": Path.home() / ".vst3"}[SYS]
products = json.loads((HERE / "studio87_updater/products.json").read_text(encoding="utf-8"))["products"]


def get(url):
    h = {"User-Agent": "studio87-suite-check"}
    if "api.github.com" in url and os.environ.get("GH_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=300)


def run(cmd, t=300):
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace", timeout=t)
        return r.returncode, (r.stdout + r.stderr)[-600:]
    except subprocess.TimeoutExpired:
        return 124, "took longer than %d seconds" % t


def picture(f):
    if SYS == "linux":
        return run(["import", "-window", "root", f], 30)
    if SYS == "macos":
        return run(["screencapture", "-x", f], 30)
    ps = "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $s=[System.Windows.Forms.SystemInformation]::VirtualScreen; $b=New-Object System.Drawing.Bitmap $s.Width,$s.Height; $g=[System.Drawing.Graphics]::FromImage($b); $g.CopyFromScreen($s.X,$s.Y,0,0,$b.Size); $b.Save('%s')" % f
    return run(["powershell", "-NoProfile", "-Command", ps], 60)


def installed():
    return {p for p in VST3.rglob("*.vst3") if p.is_dir() or p.stat().st_size > 300000} if VST3.is_dir() else set()


def one(p):
    r = {"repo": p["repo"], "name": p["name"], "problems": []}
    bad = r["problems"].append
    try:
        rels = json.load(get("https://api.github.com/repos/SpeakingColors/%s/releases?per_page=5" % p["repo"]))
    except Exception as e:
        bad("no answer from GitHub: %s" % e); return r
    rels = [x for x in rels if not x["draft"]]
    if not rels:
        r["skip"] = "no release"; return r
    r["tag"], r["test"] = rels[0]["tag_name"], rels[0]["prerelease"]
    zips = [a for a in rels[0]["assets"] if a["name"].endswith(".zip")]
    zips = [a for a in zips if SYS in a["name"].lower()] or [a for a in zips if not re.search("windows|macos|linux", a["name"].lower())]
    if not zips:
        bad("no zip for %s" % SYS); return r
    shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True); z = work / "d.zip"
    with get(zips[0]["browser_download_url"]) as i, open(z, "wb") as o:
        shutil.copyfileobj(i, o)
    if SYS == "macos":
        run(["ditto", "-xk", z, work / "x"])
    else:
        zipfile.ZipFile(z).extractall(work / "x")
    z.unlink(); files = [f for f in (work / "x").rglob("*") if f.is_file()]
    shutil.rmtree(VST3, ignore_errors=True) if SYS != "macos" else run(["sudo", "rm", "-rf", VST3])
    if SYS == "windows":
        s = [f for f in files if f.suffix.lower() == ".exe"]
        if not s:
            bad("no Windows installer"); return r
        code, t = run([s[0], "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"], 240)
    elif SYS == "macos":
        s = [f for f in files if f.name.endswith("macOS.pkg")]
        r["leftovers"] = [f.name for f in files if f.suffix == ".pkg" and not f.name.endswith("macOS.pkg")]
        if not s:
            bad("no Mac installer"); return r
        code, t = run(["sudo", "installer", "-pkg", s[0], "-target", "/"], 300)
    else:
        s = [f for f in files if f.name.endswith(".tar.gz") and "clap" not in f.name] or [f for f in files if f.suffix == ".so"]
        if not s:
            bad("no Linux plugin (.vst3)"); return r
        VST3.mkdir(parents=True, exist_ok=True); code, t = 0, ""
        if s[0].suffix == ".so":
            b = next(x for x in s[0].parents if x.suffix == ".vst3"); shutil.copytree(b, VST3 / b.name)
        else:
            tarfile.open(s[0]).extractall(work / "t")
            for b in [x for x in (work / "t").rglob("*.vst3") if x.is_dir()]:
                shutil.copytree(b, VST3 / b.name, dirs_exist_ok=True)
    r["installer"] = s[0].name
    if code:
        bad("installer code %s: %s" % (code, t[-200:]))
    got = [b for b in VST3.glob("**/*.vst3") if not any(q.suffix == ".vst3" for q in b.parents)]
    r["plugins"] = []
    if not got:
        bad("nothing in the VST3 folder after installing")
    for b in sorted(got):
        q = {"file": b.name}; r["plugins"].append(q)
        size = max([f.stat().st_size for f in b.rglob("*") if f.is_file()] or [0]) if b.is_dir() else b.stat().st_size
        if size < 300000:
            bad("%s is an empty folder without the plugin" % b.name); q["empty"] = True; continue
        res = work / "r.json"; res.unlink(missing_ok=True); log = open(work / "h.log", "w")
        h = subprocess.Popen([str(host), str(b), str(res)], stdout=log, stderr=log); png = out / ("%s_%s.png" % (p["repo"], re.sub(r"[^A-Za-z0-9]+", "", b.stem)))
        t0, shot = time.time(), False
        while h.poll() is None and time.time() - t0 < 75:
            time.sleep(0.5)
            try:
                d = json.loads(res.read_text(encoding="utf-8"))
            except Exception:
                d = {}
            if d.get("stage") == "open" and not shot:
                time.sleep(6); picture(png); shot = True
        hung = h.poll() is None
        if hung:
            h.kill(); h.wait()
        log.close()
        try:
            q.update(json.loads(res.read_text(encoding="utf-8")))
        except Exception:
            q["stage"] = "start"
        if q.get("error"):
            bad("%s: %s" % (b.name, q["error"]))
        elif hung:
            bad("%s: hangs at '%s'" % (b.name, q.get("stage")))
        elif q.get("stage") != "done":
            bad("%s: crashed at '%s' (code %s) %s" % (b.name, q.get("stage"), h.returncode, (work / "h.log").read_text(errors="replace")[-200:]))
        if q.get("nan"):
            bad("%s: the sound has broken numbers (NaN)" % b.name)
        if q.get("generic"):
            bad("%s: plain parameter list instead of its window" % b.name)
        if shot and png.exists() and q.get("w"):
            try:
                from PIL import Image
                im = Image.open(png).convert("RGB"); k = im.width / max(1, int(str(q.get("screen", "0 0 %d 0" % im.width)).split()[2])) if SYS == "macos" else 1
                im = im.crop((0, 0, min(im.width, int(q["w"] * k)), min(im.height, int(q["h"] * k)))); c = len(im.resize((400, 300)).getcolors(120000) or []); q["colours"] = c
                im.thumbnail((1500, 1100)); im.save(png)
                if c < 150:
                    bad("%s: the window looks empty (%d colours)" % (b.name, c))
            except Exception as e:
                q["picture"] = str(e)[:150]
    return r


results = []
for p in products:
    if p["kind"] in ("logue", "unknown") or p["repo"] in ("gearupdater", "SynthCookBook", "whiskermix", "Streameowr") or (only and p["repo"] not in only):
        continue
    try:
        r = one(p)
    except Exception as e:
        r = {"repo": p["repo"], "problems": ["check stopped: %r" % e]}
    results.append(r); print("%-4s %-28s %-9s %s" % ("-" if r.get("skip") else "BAD" if r["problems"] else "ok", r["repo"], r.get("tag", ""), r.get("skip") or "; ".join(r["problems"]).replace("\n", " ")[:400]), flush=True)
    (out / "result.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
print("%d checked, %d with problems" % (len(results), sum(1 for r in results if r["problems"])))
