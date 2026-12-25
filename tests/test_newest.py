"""A release published after the catalog was built must show up at the next check (v0.2.3)."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from helpers import FakeTransport
from studio87_updater import catalog as CAT
from studio87_updater.github import API, RAW
from studio87_updater.service import Service

CATURL = CAT.catalog_url(RAW, "SpeakingColors")
REPOS = API + "/users/SpeakingColors/repos?per_page=100&type=owner&sort=pushed"


def rel(repo, tag):
    base = "https://github.com/SpeakingColors/%s/releases" % repo
    return {"tag_name": tag, "name": tag, "body": "x", "published_at": "2026-12-25T22:27:04Z", "prerelease": True, "html_url": base + "/tag/" + tag,
            "assets": [{"name": "P-%s.zip" % tag, "size": 5, "browser_download_url": "%s/download/%s/P-%s.zip" % (base, tag, tag), "digest": "sha256:" + "a" * 64}]}


def relurl(repo):
    return API + "/repos/SpeakingColors/%s/releases?per_page=6" % repo


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class Newest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.h = Path(d.name)
        self.gen = time.time() - 2 * 3600
        from studio87_updater.manifest import load_manifest
        self.repos = [p.repo for p in load_manifest().products]
        self.t = FakeTransport({CATURL: (200, {"etag": "c"}, self.cat(self.gen))})

    def cat(self, gen, tag="v0.8.3"):
        return json.dumps({"schema": 1, "generated_epoch": gen, "public_repos": self.repos,
                           "products": {r: {"status": "ok", "thumb": True, "releases": [rel(r, tag)]} for r in self.repos}}).encode()

    def pushed(self, **ago):
        """repo -> seconds after the catalog was built"""
        self.t.routes[REPOS] = (200, {}, json.dumps([{"name": r, "pushed_at": iso(self.gen + ago.get(r.replace("-", "_"), -99999))} for r in self.repos]).encode())

    def svc(self):
        return Service(system="linux", env={"XDG_DATA_HOME": str(self.h / "d"), "XDG_CACHE_HOME": str(self.h / "c")}, home=self.h, transport=self.t,
                       flatpak_probe=lambda: ("absent", set()))

    def tags(self, rows):
        return {r.product.repo: r.latest.tag for r in rows if r.latest}

    def api(self):
        return [u for u, _ in self.t.log if u.startswith(API)]

    def test_new_release_shows_with_two_requests(self):
        u = "linux-ultranova-controller"
        self.pushed(linux_ultranova_controller=1380)
        self.t.routes[relurl(u)] = (200, {}, json.dumps([rel(u, "v0.8.4")]).encode())
        svc = self.svc()
        rows, notice = svc.check()
        self.assertEqual(self.tags(rows)[u], "v0.8.4")
        self.assertEqual(self.tags(rows)["PunchPaw"], "v0.8.3")
        self.assertEqual((notice, svc.newest_text()), ("", ""))
        self.assertEqual(self.api(), [REPOS, relurl(u)])
        row = next(r for r in rows if r.product.repo == u)
        self.assertTrue(row.can_install and row.latest.assets[0].url)
        self.assertTrue(svc.catalog.has_thumb(u))
        self.assertEqual(self.tags(self.svc().cached_rows())[u], "v0.8.4", "still there when the app opens again, before any request")

    def test_a_newer_catalog_wins_over_an_old_direct_answer(self):
        u = "PunchPaw"
        self.pushed(PunchPaw=60)
        self.t.routes[relurl(u)] = (200, {}, json.dumps([rel(u, "v0.8.4")]).encode())
        self.svc().check()
        self.t.routes[CATURL] = (200, {}, self.cat(time.time() + 5, "v0.9.0"))
        self.pushed()
        self.assertEqual(self.tags(self.svc().check()[0])[u], "v0.9.0")

    def test_nothing_changed_costs_one_request(self):
        self.pushed()
        self.svc().check()
        self.assertEqual(self.api(), [REPOS])

    def test_pushed_shortly_before_the_catalog_is_asked_too(self):
        self.pushed(PunchPaw=-1800, Furchild=-7200)
        self.t.routes[relurl("PunchPaw")] = (200, {}, json.dumps([rel("PunchPaw", "v0.8.4")]).encode())
        self.assertEqual(self.tags(self.svc().check()[0])["PunchPaw"], "v0.8.4")
        self.assertEqual(self.api(), [REPOS, relurl("PunchPaw")])

    def test_rate_limit_keeps_the_list_and_says_so(self):
        self.t.routes[REPOS] = (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(int(time.time()) + 900)}, b"")
        svc = self.svc()
        rows, notice = svc.check()
        self.assertEqual(self.tags(rows)["PunchPaw"], "v0.8.3")
        self.assertIn("could not confirm", svc.newest_text())
        self.assertFalse(svc.offline)

    def test_malformed_answers_are_ignored(self):
        self.pushed(PunchPaw=60)
        for bad in (b'["x"]', b'{"message": "no"}', b'[{"tag_name": "v9", "assets": [5]}]'):
            self.t.routes[relurl("PunchPaw")] = (200, {}, bad)
            self.assertEqual(self.tags(self.svc().check()[0])["PunchPaw"], "v0.8.3", bad)
        self.t.routes[REPOS] = (200, {}, b'[{"name": "PunchPaw"}, 5, {"name": 7, "pushed_at": "2099-01-01T00:00:00Z"}]')
        self.assertEqual(self.tags(self.svc().check()[0])["PunchPaw"], "v0.8.3")

    def test_an_address_of_someone_else_is_blanked(self):
        self.pushed(PunchPaw=60)
        r = rel("PunchPaw", "v0.8.4")
        r["assets"][0]["browser_download_url"] = "https://github.com/other/PunchPaw/releases/download/v0.8.4/P.zip"
        self.t.routes[relurl("PunchPaw")] = (200, {}, json.dumps([r]).encode())
        rows, _ = self.svc().check()
        self.assertEqual(next(x for x in rows if x.product.repo == "PunchPaw").latest.assets[0].url, "")

    def test_never_more_than_the_cap_and_installed_first(self):
        self.pushed(**{r.replace("-", "_"): i + 1 for i, r in enumerate(self.repos)})
        last = self.repos[0]                                     # the oldest push, so it would come last
        b = self.h / ".vst3" / (last + ".vst3") / "Contents"
        b.mkdir(parents=True)
        (b / "moduleinfo.json").write_text('{"Version": "0.8.3"}')
        svc = self.svc()
        svc.check()
        self.assertEqual(len(self.api()), 1 + CAT.MAX_DIRECT)
        self.assertEqual(self.api()[1:3], [relurl("gearupdater"), relurl(last)], "this app and the installed plugin come first")
        self.assertIn("could not confirm", svc.newest_text())

    def test_offline_with_a_saved_catalog_says_offline(self):
        self.pushed()
        self.svc().check()
        self.t.offline = True
        svc = self.svc()
        rows, notice = svc.check()
        self.assertEqual((notice, svc.offline), ("offline", True))
        self.assertEqual(self.tags(rows)["PunchPaw"], "v0.8.3")


if __name__ == "__main__":
    unittest.main()
