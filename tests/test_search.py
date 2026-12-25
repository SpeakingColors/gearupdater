"""The search box: what it finds, in what order, and that the mockup's JavaScript finds exactly the same."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from studio87_updater import installed as I, manifest as M, model as MD, search as SR

HERE = Path(__file__).resolve().parent.parent
UPDATES, CURRENT = ("KickKitten", "catcrusher-vst"), ("FatCat", "modxm-controller-vst")


def rows():
    out = []
    for p in M.load_manifest().products:
        st = MD.UPDATE if p.repo in UPDATES else MD.CURRENT if p.repo in CURRENT else MD.NOT_INSTALLED
        out.append(MD.Row(p, status=st, installed=I.InstalledInfo("not-installed") if st == MD.NOT_INSTALLED else I.InstalledInfo("installed", "0.1.0")))
    return out


ROWS = rows()


def names(q):
    return [r.product.name for r in SR.search(ROWS, q)]


class Search(unittest.TestCase):
    def test_a_name_is_found_from_its_start_and_comes_first(self):
        for q in ("modx", "MODX M", "modxm", "  modx  "):
            self.assertEqual(names(q), ["MODX M Controller"], q)
        got = names("cat")
        self.assertEqual(set(got[:4]), {"Cat Crusher", "Cat Spacer", "CATalog", "CatRack"})
        self.assertEqual(got[0], "Cat Crusher")                      # it has an update, so it leads its group
        self.assertLess(got.index("CatRack"), got.index("Fat Cat"))  # 'Cat...' before '... Cat'
        self.assertEqual(names("kick")[0], "Kick Kitten")            # the name before a description that mentions a kick
        self.assertIn("Cat Spacer", names("kick"))

    def test_spaces_do_not_matter(self):
        self.assertEqual(names("mini logue"), names("minilogue"))
        self.assertEqual(names("mini logue")[0], "minilogue xd Controller")
        self.assertEqual(names("whisker wave"), ["Whiskerwave", "WhiskerWave FM1 (firmware)"])
        self.assertEqual(names("fatcat"), ["Fat Cat"])
        self.assertEqual(names("jp8000"), ["JPurrr-8000"])

    def test_small_typos_and_the_usual_spelling_are_forgiven(self):
        self.assertEqual(names("supersaw")[0], "SupurrSaw")
        self.assertEqual(names("hypersaw")[0], "HyperSaw (drumlogue)")
        for q, name in (("purstressor", "Purrrstressor"), ("ultranva", "UltraNova Controller"), ("harbal", "Hairball"), ("wiskerwave", "Whiskerwave"),
                        ("mdox", "MODX M Controller"), ("compresor", "MultiPaw Compressor")):
            self.assertEqual(names(q)[0], name, q)
        self.assertEqual(names("eqx"), [])                           # a short word gets no guesses

    def test_makers_and_kinds_of_sound(self):
        self.assertEqual(names("yamaha"), ["MODX M Controller"])
        self.assertEqual(set(names("novation")), {"UltraNova Controller", "Peak Controller"})
        self.assertEqual({"drumlogue Controller", "minilogue xd Controller", "MegaSaw XD (minilogue xd)"} - set(names("korg")), set())
        self.assertEqual({"Purrrverb", "Meow Flipper", "Tail Chaser", "MX400 Controller"} - set(names("reverb")), set())
        self.assertTrue(all("(" in n for n in names("korg supersaw")))

    def test_status_words(self):
        self.assertEqual(names("update available"), ["Cat Crusher", "Kick Kitten"])
        self.assertEqual(set(names("installed")), {"Cat Crusher", "Kick Kitten", "Fat Cat", "MODX M Controller"})
        self.assertEqual(len(names("not installed")), len(ROWS) - 4)

    def test_every_word_must_match(self):
        self.assertEqual(names("hairball furchild"), [])
        self.assertEqual(names(""), [])
        self.assertEqual(names("???"), [])

    def test_did_you_mean(self):
        self.assertEqual(names("pawpoly"), [])
        self.assertEqual(SR.closest(ROWS, "pawpoly"), "MeowPoly")
        self.assertEqual(SR.closest(ROWS, "modz contoler"), "MODX M Controller")
        for q in ("zzzz", "x", ""):
            self.assertIsNone(SR.closest(ROWS, q), q)

    def test_every_product_can_be_found_by_its_own_name_and_has_search_words(self):
        for r in ROWS:
            self.assertEqual(SR.search(ROWS, r.product.name)[0].product.name, r.product.name)
            self.assertTrue(r.product.keywords, r.product.repo)

    def test_a_live_list_without_search_words_borrows_the_built_in_ones(self):
        import tempfile
        from types import SimpleNamespace
        from studio87_updater.service import Service
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        svc = Service(system="linux", env={"XDG_DATA_HOME": str(home / "d"), "XDG_CACHE_HOME": str(home / "c")}, home=home,
                      transport=object(), flatpak_probe=lambda: ("absent", set()))
        data = json.loads((HERE / "studio87_updater" / "products.json").read_text(encoding="utf-8"))
        for p in data["products"]:
            p.pop("keywords")
        data["products"][0]["keywords"] = "brand new words"
        svc.catalog = SimpleNamespace(manifest=data)
        svc._adopt_product_list()
        words = {p.repo: p.keywords for p in svc.products}
        self.assertIn("yamaha", words["modxm-controller-vst"])
        self.assertEqual(words[data["products"][0]["repo"]], "brand new words")

    @unittest.skipUnless(shutil.which("node"), "node is not here")
    def test_the_mockup_finds_the_same(self):
        src = (HERE / "docs/mockup/source/updater.src.html").read_text(encoding="utf-8")
        js = re.search(r"/\*SEARCH.*?/\*END SEARCH\*/", src, re.S).group(0)
        items = [dict(zip(("name", "keys", "text", "miss"), SR.fields(r)), upd=r.status == MD.UPDATE) for r in ROWS]
        queries = ["modx", "cat", "kick", "mini logue", "supersaw", "super saw", "whisker wave", "purstressor", "harbal", "yamaha", "korg", "reverb", "eq", "d",
                   "installed", "not installed", "update available", "korg supersaw", "pawpoly", "modz contoler", "zzzz", "caf\u00e9", "jp 8000", "compresor", "mdox"]
        js += "\nvar L=%s,Q=%s;console.log(JSON.stringify(Q.map(function(q){return[find(L,q).map(function(p){return p.name}),closest(L,q)]})))" % (json.dumps(items), json.dumps(queries))
        got = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, encoding="utf-8", check=True).stdout)
        for q, (found, near) in zip(queries, got):
            self.assertEqual((found, near), (names(q), SR.closest(ROWS, q)), q)


if __name__ == "__main__":
    unittest.main()
