#!/usr/bin/env python3
"""Cache the selected pattern's pinned public reference mix. Python 3.9+, stdlib only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import ssl
import tempfile
import time
import urllib.error
import urllib.request


_ALLOWED = {
    "A10": {
        "id": "a10-reference-audio",
        "url": "https://seitai-reel-library.ryo60129109.chatgpt.site/assets/a10-reference-audio.m4a",
        "filename": "a10-reference-audio.m4a",
        "sha256": "ccdf81cd4ca4d27a67e9825eaa7b1d186e0214375233135a629de9980ce5d1db",
        "bytes": 1791537,
    },
    "A11": {
        "id": "a11-reference-audio",
        "url": "https://seitai-reel-library.ryo60129109.chatgpt.site/assets/a11-reference-audio.m4a",
        "filename": "a11-reference-audio.m4a",
        "sha256": "9d7f72941cd044f7a8dc49f87bb3d385c53552d2b53d0920172cf66b1a0720b4",
        "bytes": 1802243,
    },
    "A12": {
        "id": "a12-reference-audio",
        "url": "https://seitai-reel-library.ryo60129109.chatgpt.site/assets/a12-reference-audio.m4a",
        "filename": "a12-reference-audio.m4a",
        "sha256": "d3c1326204853e4316c9cf3afbe2daad38552937aa3be5472597dc57fe56a743",
        "bytes": 1370289,
    },
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect; update the registered source before fetching")


def load_assets():
    path = Path(__file__).resolve().parents[1] / "references" / "audio-assets.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schemaVersion") != 1 or not isinstance(data.get("assets"), list):
        raise ValueError("Unsupported audio manifest")
    assets = {}
    for item in data["assets"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid audio manifest entry")
        pattern = item.get("pattern")
        expected = _ALLOWED.get(pattern)
        if expected is None or pattern in assets:
            raise ValueError("Unregistered or duplicate audio entry")
        if any(item.get(key) != value for key, value in expected.items()):
            raise ValueError("Audio manifest does not match the pinned source allowlist")
        if item.get("role") != "reference_audio_mix" or item.get("independentMusic") is not False:
            raise ValueError("Reference audio mix must not be declared as isolated music")
        assets[pattern] = item
    if set(assets) != set(_ALLOWED):
        raise ValueError("Audio manifest is incomplete")
    return assets


def digest(path):
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 128), b""):
            h.update(block)
            size += len(block)
    return size, h.hexdigest()


def tls_context():
    context = ssl.create_default_context()
    # Python.org macOS builds can lack their optional CA bundle. Add existing
    # operating-system trust bundles while keeping hostname/certificate checks on.
    for name in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt",
                 "/etc/pki/tls/certs/ca-bundle.crt"):
        path = Path(name)
        if path.is_file():
            context.load_verify_locations(cafile=str(path))
    return context


def acquire(pattern, cache_dir, offline=False):
    asset = load_assets().get(pattern)
    if asset is None:
        return {"status": "not_registered", "pattern": pattern,
                "message": "No fixed public audio is registered for this pattern; follow its audio instructions.",
                "networkUsed": False, "newGeneration": False}
    destination = cache_dir / asset["filename"]
    if pattern == "A12":
        bundled = Path(__file__).resolve().parents[1] / "assets" / "audio" / "a12-reference-audio.m4a"
        if not bundled.is_symlink() and bundled.is_file() and digest(bundled) == (asset["bytes"], asset["sha256"]):
            return {"status": "bundled", "pattern": pattern, "assetId": asset["id"],
                    "path": str(bundled.resolve()), "url": asset["url"],
                    "sha256": asset["sha256"], "bytes": asset["bytes"],
                    "role": asset["role"], "independentMusic": False,
                    "networkUsed": False, "newGeneration": False}
    if destination.is_symlink():
        raise ValueError("Refusing to replace a symlink in the audio cache")
    if destination.is_file() and digest(destination) == (asset["bytes"], asset["sha256"]):
        status = "cache_hit"
    else:
        if offline:
            raise ValueError("No valid cached audio is available in offline mode")
        cache_dir.mkdir(parents=True, exist_ok=True)
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=tls_context()), NoRedirect())
        request = urllib.request.Request(asset["url"], headers={"User-Agent": "ReelEditorAudioCache/0.14.0"})
        temp_path = None
        start = time.monotonic()
        try:
            with opener.open(request, timeout=20) as response:
                if response.status != 200 or response.geturl() != asset["url"]:
                    raise ValueError("Unexpected audio response")
                if "html" in response.headers.get("Content-Type", "").lower():
                    raise ValueError("The registered source returned HTML, not an audio file")
                length = response.headers.get("Content-Length")
                if length is not None and int(length) != asset["bytes"]:
                    raise ValueError("Audio response size does not match the registered asset")
                fd, name = tempfile.mkstemp(prefix=".audio-download-", suffix=".tmp", dir=cache_dir)
                temp_path = Path(name)
                size = 0
                with os.fdopen(fd, "wb") as output:
                    while True:
                        if time.monotonic() - start > 60:
                            raise TimeoutError("Audio download exceeded the time limit")
                        block = response.read(1024 * 128)
                        if not block:
                            break
                        size += len(block)
                        if size > asset["bytes"]:
                            raise ValueError("Audio response exceeds the registered size")
                        output.write(block)
                    output.flush()
                    os.fsync(output.fileno())
            if digest(temp_path) != (asset["bytes"], asset["sha256"]):
                raise ValueError("Downloaded audio failed the size or SHA256 check")
            if destination.is_symlink():
                raise ValueError("Audio cache destination changed to a symlink")
            os.replace(temp_path, destination)
            status = "downloaded"
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()
    return {"status": status, "pattern": pattern, "assetId": asset["id"],
            "path": str(destination.resolve()), "url": asset["url"],
            "sha256": asset["sha256"], "bytes": asset["bytes"],
            "role": asset["role"], "independentMusic": False,
            "networkUsed": status == "downloaded", "newGeneration": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pattern", required=True, choices=["A%02d" % n for n in range(1, 13)])
    parser.add_argument("--cache-dir", type=Path, default=Path.cwd() / "media-cache" / "audio")
    parser.add_argument("--offline", action="store_true", help="Use only verified bundled or cached audio")
    args = parser.parse_args()
    try:
        result = acquire(args.pattern, args.cache_dir.expanduser().resolve(), args.offline)
    except (OSError, ValueError, TimeoutError, urllib.error.URLError) as error:
        print(json.dumps({"status": "error", "pattern": args.pattern,
                          "message": str(error), "newGeneration": False}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
