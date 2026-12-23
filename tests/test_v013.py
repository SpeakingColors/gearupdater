"""v0.1.3: zips per system, zips without system folders, capitalised folders, and the product list that comes with the catalog."""
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from studio87_updater import catalog as CAT
from studio87_updater import checksum as C
from studio87_updater import install as INS
from studio87_updater import installed as I
from studio87_updater import manifest as M
from studio87_updater import releases as R
from studio87_updater.service import RAW, Service
from tests.helpers import FakeTransport


def rel(*names, tag="v0.3.31"):
    return R.Release(tag, tag, "", "", True, "", [R.Asset(n, 1, "https://x/" + n) for n in names])


class ZipPerSystem(unittest.TestCase):
    def test_each_system_gets_its_own_zip(self):
        r = rel("SupurrSaw-v0.3.31-linux.zip", "SupurrSaw-v0.3.31-macos.zip", "SupurrSaw-v0.3.31-windows.zip")
        for s in ("linux", "macos", "windows"):
            self.assertEqual(r.zip_asset(s).name, "SupurrSaw-v0.3.31-%s.zip" % s)

    def test_a_zip_for_another_system_is_never_offered(self):
        self.assertIsNone(rel("P-v1-linux.zip", "P-v1-Windows.zip").zip_asset("macos"))

    def test_one_zip_for_all_systems(self):
        r = rel("Notes.zip", "P-v0.3.31.zip")
        for s in ("linux", "macos", "windows"):
            self.assertEqual(r.zip_asset(s).name, "P-v0.3.31.zip")

    def test_words_inside_a_product_name_do_not_count(self):
        self.assertEqual(R.zip_systems("Darwinia-Winner-Machine-v1.zip"), set())


class Layouts(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name)
        self.p = M.Product("P", "P", "vst3", {"linux": "vst3", "windows": "exe", "macos": "pkg"})

    def put(self, *paths):
        for x in paths:
            f = self.root / x
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"1")

    def plan(self, system, **kw):
        return INS.choose_plan(self.p, system, self.root, **kw)

    def test_installer_at_the_top_of_a_per_system_zip(self):
        self.put("SupurrSaw-Setup.exe", "INSTALL.txt", "SHA256SUMS")
        self.assertEqual(self.plan("windows").method, "exe")
        self.assertEqual(self.plan("windows", mode="just-me").method, "exe-user")

    def test_linux_tarball_at_the_top(self):
        self.put("SupurrSaw-linux-vst3.tar.gz", "supurrsaw.deb", "SupurrSaw-flatpak.flatpak")
        self.assertEqual(self.plan("linux").method, "vst3-tarball")

    def test_capitalised_folders(self):
        self.put("Windows/P-Setup.exe", "macOS/P.pkg", "Linux/P.vst3/Contents/x86_64-linux/P.so", "Linux/install.sh")
        self.assertEqual(self.plan("windows").method, "exe")
        self.assertEqual(self.plan("macos").method, "pkg")
        plan = self.plan("linux")
        self.assertEqual((plan.method, plan.file.name), ("vst3-zip", "P.vst3"))
        out = INS.install_vst3_zip(plan.file, self.root / "user")
        self.assertTrue((out / "Contents/x86_64-linux/P.so").is_file())

    def test_a_missing_system_folder_is_not_replaced_by_the_top_folder(self):
        self.put("windows/P-Setup.exe", "linux/P.flatpak", "stray.pkg", "NO-MACOS.txt")
        self.assertEqual(self.plan("macos").method, "guided")


class NestedTarball(unittest.TestCase):
    def make(self, d, *names):
        p = Path(d) / "a.tar.gz"
        with tarfile.open(p, "w:gz") as t:
            for n in names:
                i = tarfile.TarInfo(n)
                i.size = 1
                t.addfile(i, io.BytesIO(b"1"))
        return p

    def test_bundle_one_folder_down_is_taken_alone(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.make(d, "J-1.0-Linux/README.txt", "J-1.0-Linux/install.sh", "J-1.0-Linux/J.vst3/Contents/x86_64-linux/J.so")
            C.safe_extract_tar(p, Path(d) / "o")
            self.assertEqual([x.name for x in (Path(d) / "o" / "J-1.0-Linux").iterdir()], ["J.vst3"])
            out = INS.install_vst3_tarball(p, Path(d) / "vst3")
            self.assertEqual(out, Path(d) / "vst3" / "J.vst3")
            self.assertEqual([x.name for x in (Path(d) / "vst3").iterdir()], ["J.vst3"])

    def test_two_plugins_in_one_archive(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.make(d, "Hairball.vst3/a", "Hairball FX.vst3/b")
            names = C.tar_bundles(p)
            self.assertEqual(names, ["Hairball FX.vst3", "Hairball.vst3"])
            for n in names:
                INS.install_vst3_tarball(p, Path(d) / "v", only=n)
            self.assertEqual(sorted(x.name for x in (Path(d) / "v").iterdir()), names)

    def test_two_bundles_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(C.UnsafeArchive):
                C.safe_extract_tar(self.make(d, "x/A.vst3/a", "x/B.vst3/b"), Path(d) / "o")


class ListFromCatalog(unittest.TestCase):
    def service(self, manifest, products=None):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        home = Path(t.name)
        body = {"schema": 1, "generated_epoch": 1, "public_repos": [], "products": products or {}, "manifest": manifest}
        tr = FakeTransport({CAT.catalog_url(RAW, "SpeakingColors"): (200, {}, json.dumps(body).encode())})
        return Service(system="linux", env={}, home=home, transport=tr, vst3_dirs=[home / "vst3"], flatpak_probe=lambda: ("absent", set()))

    def names(self, svc):
        rows, _ = svc.check()
        return [r.product.repo for r in rows]

    def test_a_new_product_appears_without_an_app_update(self):
        man = {"owner": "SpeakingColors", "defaults": {"vst3": {"linux": "vst3"}}, "renamed": {"Old": "BrandNew"},
               "products": [{"repo": "BrandNew", "name": "Brand New", "kind": "vst3"}]}
        svc = self.service(man, {"BrandNew": {"status": "ok", "releases": []}})
        svc.record.set("Old", "1.0", "v1.0", "exe")
        self.assertEqual(self.names(svc), ["BrandNew"])
        self.assertEqual(svc.record.get("BrandNew")["version"], "1.0")

    def test_a_bad_list_is_ignored(self):
        ok = {"repo": "A", "name": "A", "kind": "vst3"}
        built_in = len(M.load_manifest().products)
        for bad in ({"owner": "Someone", "products": [ok]}, {"owner": "SpeakingColors", "products": []},
                    {"owner": "SpeakingColors", "products": [dict(ok, repo="../../x")]},
                    {"owner": "SpeakingColors", "products": [dict(ok, name="../x")]},
                    {"owner": "SpeakingColors", "products": [dict(ok, kind="future-kind")]},
                    {"owner": "SpeakingColors", "products": ["text"]}):
            svc = self.service(bad)
            svc.check()
            self.assertEqual(len(svc.manifest.products), built_in, bad)


class ProductList(unittest.TestCase):
    def test_new_products_and_renames(self):
        m = M.load_manifest()
        p = {x.repo: x for x in m.products}
        for r in ("Meowpoly", "Meowdulator", "Pawphet-800", "BlackCat", "NineLives", "Streameowr", "TailChaser", "SofterPaws",
                  "MeowFlipper", "ClipperClaw", "phasepaw", "Purrrverb"):
            self.assertTrue(p[r].checks_releases, r)
        self.assertNotIn("shimmerstuff", p)
        self.assertEqual(m.renamed["shimmerstuff"], "Purrrverb")
        self.assertTrue(p["Meowcorder"].checks_releases)

    def test_an_app_is_found_by_its_full_flatpak_id(self):
        p = {x.repo: x for x in M.load_manifest().products}["Streameowr"]
        got = I.detect(p, "linux", None, [], ("ok", {"io.github.SpeakingColors.Streameowr"}), flatpak_version=lambda i: "0.10.6")
        self.assertEqual((got.state, got.version), ("installed", "0.10.6"))


if __name__ == "__main__":
    unittest.main()
