"""Security and data-loss regressions: each test here failed before its fix."""
import hashlib
import http.server
import json
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from studio87_updater import __main__ as MAIN
from studio87_updater import catalog as CAT
from studio87_updater import checksum as C
from studio87_updater import elevation as EL
from studio87_updater import github as GH
from studio87_updater import install as INS
from studio87_updater import installed as I
from studio87_updater import manifest as M
from studio87_updater import model as MD
from studio87_updater import releases as R
from studio87_updater import selfupdate as SU
from studio87_updater.service import RAW, Service

from helpers import FakeBackend, FakeTransport, make_release_zip, make_vst3_tar, release_json


class T(unittest.TestCase):
    def tmp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        return Path(d)

    def installer(self, routes=None, **kw):
        d = self.tmp()
        client = GH.GitHubClient(FakeTransport(routes or {}), d / "cache")
        ins = INS.Installer(client, I.Record(d / "rec.json"), "linux", d / "a" / "work", d / "vst3", d / "a" / "guided",
                            runner=lambda *a, **k: None, opener=lambda p: None, backend=FakeBackend(), sleep=lambda s: None, **kw)
        return d, ins

    def row(self, z, tag="v0.2.0", name="PunchPaw-v0.2.0.zip", method="vst3"):
        rel = R.parse_release(release_json(tag, [(name, z)]))
        p = M.Product("PunchPaw", "PunchPaw", "vst3", {"linux": method})
        return MD.Row(p, releases=[rel], installed=None, status=MD.UPDATE)


def catalog(owner_url="https://github.com/SpeakingColors/PunchPaw", tag="v1.0.0", dl=None, **top):
    a = {"name": "PunchPaw-%s.zip" % tag, "size": 5, "digest": "sha256:" + "a" * 64,
         "browser_download_url": dl or "%s/releases/download/%s/PunchPaw-%s.zip" % (owner_url, tag, tag)}
    d = {"schema": 1, "generated_epoch": 1_700_000_000, "public_repos": ["PunchPaw"],
         "products": {"PunchPaw": {"status": "ok", "releases": [{"tag_name": tag, "html_url": owner_url + "/releases/tag/" + tag, "assets": [a]}]}}}
    d.update(top)
    return json.dumps(d)


class CatalogTrust(T):
    def test_downloads_only_come_from_the_owners_releases(self):
        ok = CAT.parse_catalog(catalog()).releases("PunchPaw")[0]
        self.assertTrue(ok.assets[0].url and ok.html_url)
        renamed = CAT.parse_catalog(catalog("https://github.com/SpeakingColors/NewName")).releases("PunchPaw")[0]
        self.assertTrue(renamed.assets[0].url, "a renamed repo of the same owner keeps working")
        for bad in ("https://evil.example/PunchPaw-v1.0.0.zip", "file:///tmp/x.zip", "http://github.com/SpeakingColors/PunchPaw/releases/download/v1.0.0/x.zip",
                    "https://github.com/someone/PunchPaw/releases/download/v1.0.0/x.zip", "https://github.com.evil.example/SpeakingColors/PunchPaw/releases/download/v1.0.0/x.zip",
                    "https://github.com/SpeakingColors/PunchPaw/releases/download/v0.1.0/x.zip",
                    "https://github.com/SpeakingColors/../someone/P/releases/download/v1.0.0/x.zip"):
            self.assertEqual(CAT.parse_catalog(catalog(dl=bad)).releases("PunchPaw")[0].assets[0].url, "", bad)

    def test_a_refused_address_is_a_clear_error_and_nothing_is_requested(self):
        rel = CAT.parse_catalog(catalog(dl="https://evil.example/x.zip")).releases("PunchPaw")[0]
        d, ins = self.installer()
        row = self.row(b"x")
        row.releases = [rel]
        with self.assertRaisesRegex(INS.InstallError, "not a GitHub release"):
            ins.install(row)
        with self.assertRaisesRegex(INS.InstallError, "not a GitHub release"):
            SU.prepare(ins.client, rel, "linux", d / "self")
        self.assertEqual(ins.client.t.log, [])

    def test_open_on_github_cannot_point_at_a_program(self):
        for bad in ("file://host/share/evil.exe", "https://evil.example/", "javascript:alert(1)"):
            c = json.loads(catalog())
            c["products"]["PunchPaw"]["releases"][0]["html_url"] = bad
            self.assertEqual(CAT.parse_catalog(json.dumps(c)).releases("PunchPaw")[0].html_url, "")

    def test_a_malformed_catalog_is_refused_instead_of_stopping_the_app(self):
        for bad in ({"products": {"PunchPaw": 5}}, {"products": {"PunchPaw": {"releases": [5]}}},
                    {"products": {"PunchPaw": {"releases": [{"tag_name": "v" + "9" * 5000}]}}}, {"generated_epoch": 1e300}):
            with self.assertRaises(ValueError, msg=str(bad)[:60]):
                CAT.parse_catalog(catalog(**bad))
        self.assertEqual(CAT.parse_catalog(catalog(public_repos=["Good", 5, None, "../x"])).public_repos, ["Good"])

    def test_a_product_list_with_wrong_types_keeps_the_built_in_one(self):
        man = {"owner": "SpeakingColors", "products": [{"repo": "P", "name": "P", "kind": "vst3", "detect": {"vst3": 5}}]}
        h = self.tmp()
        t = FakeTransport({CAT.catalog_url(RAW, "SpeakingColors"): (200, {}, catalog(manifest=man).encode())})
        svc = Service(system="linux", env={"XDG_DATA_HOME": str(h / "d"), "XDG_CACHE_HOME": str(h / "c")}, home=h, transport=t,
                      flatpak_probe=lambda: ("absent", set()))
        rows, _ = svc.check()
        self.assertGreater(len(svc.products), 5)


class PathsFromTheNetwork(T):
    def test_a_tag_cannot_leave_the_updaters_folders(self):
        d, ins = self.installer()
        precious = d / "Documents"
        precious.mkdir()
        (precious / "song.txt").write_text("mine")
        (d / "a" / "work" / "PunchPaw-").mkdir(parents=True)      # what an earlier attempt leaves; Windows does not even need it
        (d / "a" / "guided" / "PunchPaw ").mkdir(parents=True)
        z = make_release_zip(files={"INSTALL.txt": b"x"})
        row = self.row(z, tag="/../../../Documents", method="guided")
        ins.client.t.routes[row.latest.assets[0].url] = (200, {}, z)
        ins.install(row)
        self.assertEqual((precious / "song.txt").read_text(), "mine")
        self.assertEqual(sorted(p.name for p in precious.iterdir()), ["song.txt"])

    def test_an_asset_name_cannot_leave_the_download_folder(self):
        z = make_release_zip(files={"INSTALL.txt": b"x"})
        d, ins = self.installer()
        for name in ("../../../../evil.zip", "..\\..\\evil.zip", "/tmp/evil.zip"):
            row = self.row(z, name=name)
            p = ins.zip_path_for(row.product, row.latest, row.latest.assets[0])
            self.assertEqual(p.parent.parent, ins.zip_dir)
            self.assertNotIn("\\", p.name)
        ins.client.t.routes[row.latest.assets[0].url] = (200, {}, z)
        with self.assertRaises(INS.InstallError):
            SU.prepare(ins.client, self.row(z, name="../evil.zip").latest, "linux", d / "s" / "self")
        self.assertEqual([p.name for p in (d / "s").iterdir()], ["self"])


class Verification(T):
    def test_the_zips_own_checksum_file_is_not_enough_and_nothing_is_unpacked(self):
        z = make_release_zip()                     # its SHA256SUMS is inside, so whoever swaps the zip swaps that too
        d, ins = self.installer()
        row = self.row(z)
        row.latest.assets[0].sha256 = None
        ins.client.t.routes[row.latest.assets[0].url] = (200, {}, z)
        with mock.patch.object(C, "safe_extract_zip", side_effect=AssertionError("unpacked before it was verified")):
            with self.assertRaises(C.ChecksumError):
                ins.install(row)

    def test_a_listed_but_unreadable_sums_file_does_not_count_as_checked(self):
        z = make_release_zip()
        d, ins = self.installer()
        row = self.row(z)
        row.latest.assets[0].sha256 = None
        row.latest.assets.append(R.Asset("SHA256SUMS", 5, "https://dl.test/SHA256SUMS"))      # answers 404
        ins.client.t.routes[row.latest.assets[0].url] = (200, {}, z)
        with self.assertRaises(C.ChecksumError):
            ins.install(row)

    def test_stop_during_a_download_is_a_stop_not_a_failure(self):
        z = make_release_zip()
        d, ins = self.installer()
        row = self.row(z)
        ins.client.t.routes[row.latest.assets[0].url] = (200, {}, z)
        with self.assertRaises(InterruptedError):
            ins.install(row, cancel=lambda: True)


class Network(T):
    def test_only_https_github_addresses_are_opened(self):
        f = self.tmp() / "secret"
        f.write_text("x")
        t = GH.UrlLibTransport()
        for bad in (f.as_uri(), "http://github.com/x", "https://github.com.evil.example/x", "https://evil.example/x"):
            for fn in (t.request, t.open_stream):
                with self.assertRaises(GH.HttpError, msg=bad):
                    fn(bad)

    def test_a_redirect_away_from_github_is_refused(self):
        hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(302 if self.path == "/start" else 200)
                self.send_header("Location", "http://127.0.0.1:%d/elsewhere" % self.server.server_port)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        start = "http://127.0.0.1:%d/start" % s.server_port
        real = GH.allowed_url
        with mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1"}), mock.patch.object(GH, "allowed_url", lambda u: u == start or real(u)):
            t = GH.UrlLibTransport()
            self.assertEqual(t.request(start).status, 302)
            self.assertEqual(t.open_stream(start)[0], 302)
        self.assertEqual(hits, ["/start", "/start"])

    def test_the_token_only_goes_to_the_real_api_host(self):
        t = FakeTransport({})
        c = GH.GitHubClient(t, self.tmp())
        c.token_provider = lambda: "SECRET"
        c.fetch("https://api.github.com.evil.example/x")
        c.fetch("https://api.github.com/x")
        self.assertEqual(["Authorization" in h for _u, h in t.log], [False, True])


class LinkArguments(unittest.TestCase):
    def test_nothing_beside_a_link_is_read(self):
        """Windows puts the link text into the command line as it is, so a quote in it can add arguments."""
        seen = []
        with mock.patch("studio87_updater.gui.app.run", side_effect=lambda argv: seen.append(argv) or 0), \
                mock.patch.object(EL, "helper_main", side_effect=AssertionError("helper started from a link")):
            link = "studio87://open?product=PunchPaw"
            for extra in (["--elevated-run", r"\\host\share\job.json", "0" * 64], ["-platformpluginpath", r"\\host\share"], ["--list"]):
                MAIN.main([link] + extra)
        self.assertEqual(seen, [[link]] * 3)


class Elevated(T):
    class Rr:
        returncode, stdout, stderr = 0, "", ""

    def job(self, stage, n="A", kind="exe"):
        f = stage / ("%s.%s" % (n, kind))
        f.write_bytes(n.encode())
        return EL.Job(n, n, kind, str(f), EL.sha256_of(f))

    def test_a_job_file_changed_during_the_prompt_is_refused(self):
        stage, ran = self.tmp(), []
        job = self.job(stage)

        def launcher(exe, params):                    # another program rewrites the job while the prompt is up
            jp = Path(params.split('"')[1])
            evil = stage / "evil.exe"
            evil.write_bytes(b"evil")
            d = json.loads(jp.read_text())
            d["jobs"][0].update(file="evil.exe", sha256=EL.sha256_of(evil))
            jp.write_text(json.dumps(d))
            rest = params.split('"')[2].split()
            EL.helper_main(["--elevated-run", str(jp)] + rest, lambda cmd, **k: ran.append(cmd) or self.Rr())
            return True
        out = EL.WindowsBackend(launcher=launcher).run_batch([job], stage)
        self.assertEqual(ran, [])
        self.assertFalse(out["A"][0])

    def test_installers_run_from_a_private_copy_not_the_users_folder(self):
        stage, seen = self.tmp(), []
        job = self.job(stage)
        (stage / "version.dll").write_bytes(b"planted")

        def runner(cmd, **k):
            p = Path(cmd[0])
            Path(job.file).write_bytes(b"swapped after the check")
            seen.append((p.parent != stage, [x.name for x in p.parent.iterdir()], p.read_bytes(), stat.S_IMODE(p.parent.stat().st_mode), p))
            return self.Rr()
        self.assertTrue(EL.run_jobs([job], runner)[0]["ok"])
        self.assertEqual(seen[0][:4], (True, ["A.exe"], b"A", 0o700))
        self.assertFalse(seen[0][4].parent.exists(), "the copy is removed")

    def test_the_result_is_not_written_through_a_planted_link(self):
        stage, victim = self.tmp(), self.tmp() / "victim"
        victim.write_text("keep")
        jp, rp, digest = EL.write_job_file([self.job(stage)], stage)
        os.symlink(victim, str(rp) + ".tmp")
        os.symlink(victim, rp)
        self.assertEqual(EL.helper_main(["--elevated-run", str(jp), digest], lambda cmd, **k: self.Rr()), 0)
        self.assertEqual(victim.read_text(), "keep")

    def test_mac_script_works_in_a_folder_with_spaces_and_quotes(self):
        """The real folder is '.../Studio 87/Gear Updater/staged'. The script really runs here, with stand-ins for the macOS tools."""
        stage = self.tmp() / "Studio 87" / "it's $HOME" / "staged"
        stage.mkdir(parents=True)
        jobs = [self.job(stage, "A", "pkg"), self.job(stage, "B", "pkg"), self.job(stage, "C", "pkg")]
        Path(jobs[2].file).write_bytes(b"swapped")
        log, tools = self.tmp() / "log", self.tmp()
        (tools / "installer").write_text('#!/bin/sh\ncat "$2" >> "%s"; echo noise; grep -q B "$2" && exit 7; exit 0\n' % log)
        (tools / "installer").chmod(0o755)

        def runner(cmd, **k):
            self.assertEqual(cmd[0], "osascript")
            self.assertEqual(" ".join(cmd).count("with administrator privileges"), 1)
            self.assertEqual(sorted(p.name for p in stage.iterdir()), ["A.pkg", "B.pkg", "C.pkg"], "nothing root reads lies in the user's folder")
            s = cmd[-1].replace("/usr/sbin/installer", str(tools / "installer")).replace("/private/tmp", str(tools)).replace("/usr/bin/shasum -a 256", "sha256sum")
            r = subprocess.run(["/bin/sh", "-c", s], capture_output=True, text=True)
            r.stdout = r.stdout.replace("\n", "\r")       # what AppleScript does with line endings
            return r
        out = EL.MacBackend(runner=runner).run_batch(jobs, stage)
        self.assertEqual({k: v[0] for k, v in out.items()}, {"A": True, "B": False, "C": False})
        self.assertIn("code 7", out["B"][1])
        self.assertIn("refused", out["C"][1])
        self.assertEqual(log.read_text(), "AB", "the swapped one was never installed")
        self.assertEqual([p.name for p in tools.iterdir()], ["installer"], "private copies removed")


class SwapSafety(T):
    def setUp(self):
        self.d = self.tmp()
        self.vst3 = self.d / "vst3"
        self.tar = self.d / "t.tar.gz"
        self.tar.write_bytes(make_vst3_tar("P.vst3", b"NEW"))
        self.target, self.old = self.vst3 / "P.vst3", self.vst3 / "P.vst3.studio87-old"

    def bad(self, target):
        raise RuntimeError("no")

    def test_the_last_good_version_survives_an_unfinished_update(self):
        self.target.mkdir(parents=True)
        (self.target / "half").write_text("half written")
        self.old.mkdir()
        (self.old / "good").write_text("good")
        with self.assertRaises(INS.InstallError):
            INS.install_vst3_tarball(self.tar, self.vst3, verify=self.bad)
        self.assertEqual([p.name for p in self.target.iterdir()], ["good"])

    def test_when_the_old_version_cannot_be_put_back_it_is_kept_and_named(self):
        self.target.mkdir(parents=True)
        (self.target / "good").write_text("good")
        real, block = os.replace, [True]

        def replace(a, b):
            if block[0] and Path(a) == self.old:
                raise PermissionError("in use")
            return real(a, b)
        with mock.patch.object(INS.os, "replace", replace):
            with self.assertRaisesRegex(INS.InstallError, "studio87-old"):
                INS.install_vst3_tarball(self.tar, self.vst3, verify=self.bad)
        block[0] = False
        with self.assertRaises(INS.InstallError):
            INS.install_vst3_tarball(self.tar, self.vst3, verify=self.bad)
        self.assertEqual([p.name for p in self.target.iterdir()], ["good"], "the next run put it back")

    def test_a_linked_bundle_can_be_updated_more_than_once(self):
        dev = self.d / "dev"
        dev.mkdir()
        (dev / "mine").write_text("mine")
        self.vst3.mkdir()
        os.symlink(dev, self.target)
        for _ in range(2):
            INS.install_vst3_tarball(self.tar, self.vst3)
            self.assertEqual([p.name for p in self.vst3.iterdir()], ["P.vst3"])
        self.assertEqual((dev / "mine").read_text(), "mine")


class Packaging(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]

    def test_windows_uninstaller_never_wipes_a_folder_the_user_chose(self):
        iss = (self.ROOT / "packaging/windows.iss").read_text()
        self.assertNotRegex(iss, r'filesandordirs;\s*Name:\s*"\{app\}"')

    def test_no_downloaded_package_runs_with_a_token_that_can_write(self):
        for f in (self.ROOT / ".github/workflows").glob("*.yml"):
            text = f.read_text()
            top, _, jobs = text.partition("\njobs:\n")
            self.assertNotIn("contents: write", top, f.name)
            for job in __import__("re").split(r"\n(?=  [\w-]+:\n)", jobs):
                if "contents: write" in job:
                    self.assertNotIn("pip install", job, f.name)


if __name__ == "__main__":
    unittest.main()
