"""The file by which Android checks that our site and our app belong together."""

import json
import re

from elefonto.config import ROOT

FILE = ROOT / "web/public/.well-known/assetlinks.json"


def test_it_names_the_app_and_its_signature():
    [statement] = json.loads(FILE.read_text("utf-8"))
    assert statement["relation"] == ["delegate_permission/common.handle_all_urls"]
    target = statement["target"]
    assert target["namespace"] == "android_app"
    config = (ROOT / "mobile/app.config.ts").read_text("utf-8")
    assert "const id = process.env.APP_ID ?? `app.${slug}`;" in config
    assert "package: id," in config and "const slug = app.phoneId;" in config
    names = json.loads((ROOT / "app.config.json").read_text("utf-8"))
    assert target["package_name"] == f"app.{names['phoneId']}"
    [fingerprint] = target["sha256_cert_fingerprints"]
    assert re.fullmatch(r"[0-9A-F]{2}(:[0-9A-F]{2}){31}", fingerprint)


def test_no_rewrite_catches_it():
    """The website must serve it as it is, without a redirect: Android follows none."""
    vercel = json.loads((ROOT / "vercel.json").read_text("utf-8"))
    path = "/.well-known/assetlinks.json"
    first = next(r for r in vercel["rewrites"] if re.fullmatch(r["source"], path))
    assert first["destination"] == {"service": "web"}
    assert not {"redirects", "routes", "cleanUrls", "trailingSlash"} & set(vercel)
    config = (ROOT / "web/next.config.ts").read_text("utf-8")
    sources = re.findall(r'source(?::\s*|,\s*)"([^"]+)"', config)
    # None of them is a pattern that could catch it. The film's old address leads to YouTube.
    assert sorted(sources) == ["/", "/api/:path*", "/how-it-works.mp4"]
    assert '...["/features", "/testing", "/admin/testing"].map((source)' in config
    assert 'landing = process.env.LOCAL_OWNER === "1" ? [] : ["/", "/how-it-works"]' in config
    assert not (ROOT / "web/proxy.ts").exists() and not (ROOT / "web/middleware.ts").exists()
