#!/usr/bin/env python3
"""One real check against GitHub without an account, as on a user's computer: how many requests, and what is newest."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio87_updater.service import Service  # noqa: E402

with tempfile.TemporaryDirectory() as h:
    log = []
    svc = Service(system="linux", env={"XDG_DATA_HOME": h + "/d", "XDG_CACHE_HOME": h + "/c"}, home=Path(h), flatpak_probe=lambda: ("absent", set()))
    send = svc.client.t.request
    svc.client.t.request = lambda url, headers=None: (log.append(url), send(url, headers))[1]
    rows, notice = svc.check()
    api = [u.split("/SpeakingColors/", 1)[1].split("?")[0] for u in log if "api.github.com" in u]
    newest = sorted((r for r in rows if r.latest), key=lambda r: r.latest.published, reverse=True)[:4]
    print("::notice::%s; %d products; notice '%s'; warning '%s'; %d API requests (%s); newest: %s" % (
        svc.catalog_text()[0], len(rows), notice, svc.newest_text(), len(api), ", ".join(api),
        ", ".join("%s %s %s" % (r.product.repo, r.latest.tag, r.latest.published) for r in newest)))
