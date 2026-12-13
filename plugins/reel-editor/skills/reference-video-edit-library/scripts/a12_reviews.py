"""Build A12 review overlays from an operator's verified, preference-ordered evidence.

Run: python3 scripts/a12_reviews.py reviews.json > plan.json
The editor verifies each Maps listing against the target branch and original post.
This offline helper never fetches, authenticates, rewrites or publishes reviews.
"""
import argparse
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit


PROFILE = Path(__file__).resolve().parents[1] / "references" / "a12-production-profile.json"
# Paired rows share the original y positions, avoiding the central caption.
LAYOUTS = ((), (1,), (1, 3), (1, 2, 3), (1, 2, 3, 5), (1, 2, 3, 4, 5), (1, 2, 3, 4, 5, 6))
DISPLAY_FIELDS = ("author", "date", "excerpt")


def source_supported(value):
    """Check the evidence format only. A valid URL alone never verifies a post."""
    if value.startswith("screenshot:"):
        return bool(value[len("screenshot:"):].strip())
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    if parsed.scheme != "https" or parsed.netloc.lower() != parsed.hostname or re.search(r"\s", value):
        return False
    host = parsed.hostname
    if host in ("maps.app.goo.gl", "share.google", "g.page"):
        return bool(parsed.path.strip("/"))
    if host in ("maps.google.com", "maps.google.co.jp"):
        return bool(parsed.path.strip("/") or parsed.query)
    return (host in ("google.com", "www.google.com", "google.co.jp", "www.google.co.jp",
                     "search.google.com", "goo.gl")
            and parsed.path.split("/")[1:2] in (["maps"], ["local"]))


def key(value):
    return "".join(unicodedata.normalize("NFKC", value).casefold().split())


def problem(post, branch):
    if not isinstance(post, dict) or post.get("verified") is not True:
        return "unverified"
    if post.get("branch") != branch:
        return "wrong_branch"
    if post.get("rating") != 5:
        return "not_five_stars"
    for field in ("source", "text", *DISPLAY_FIELDS):
        if not isinstance(post.get(field), str) or not post[field].strip():
            return "missing_" + field
    if not source_supported(post["source"]):
        return "invalid_source"
    if post["excerpt"] not in post["text"]:
        return "not_verbatim"
    for field in DISPLAY_FIELDS:
        if ("［確認済み" in post[field] or re.search(r"https?://|www\.|[\x00-\x1f]", post[field], re.I)):
            return "unsafe_" + field
    return None


def plan(data):
    """Return slots plus a separate source ledger with one-based input indices."""
    if not isinstance(data, dict) or not isinstance(data.get("branch"), str) or not data["branch"].strip():
        raise ValueError("branch must identify the target clinic and location")
    if not isinstance(data.get("reviews"), list):
        raise ValueError("reviews must be a list (use [] for no verified posts)")
    picked, skipped, seen = [], [], set()
    for index, post in enumerate(data["reviews"], 1):
        reason = problem(post, data["branch"])
        if not reason:
            keys = {("body", key(post["text"])), ("excerpt", key(post["excerpt"]))}
            if isinstance(post.get("reviewId"), str) and post["reviewId"].strip():
                keys.add(("id", post["reviewId"].strip()))
            if seen.intersection(keys):
                reason = "duplicate"
            elif len(picked) == 6:
                reason = "limit"
            else:
                picked.append((index, post))
                seen.update(keys)
        if reason:
            skipped.append({"index": index, "reason": reason})

    slots = {item["slot"]: item for item in json.loads(PROFILE.read_text(encoding="utf-8"))["reviewSlots"]}
    overlays, selected = [], []
    for number, (index, post) in zip(LAYOUTS[len(picked)], picked):
        slot = slots[number]
        slot["props"].update({field: post[field] for field in DISPLAY_FIELDS})
        overlays.append(slot)
        selected.append({"slot": number, "index": index, "source": post["source"],
                         "branch": data["branch"], "rating": post["rating"]})
    return {"reviewSlots": overlays, "selected": selected, "skipped": skipped}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        result = plan(json.loads(args.input.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
