"""Offline invariants for synthetic A12 review candidates."""
import json
import unittest

from a12_reviews import PROFILE, plan


def post(i, **changes):
    record = dict(branch="test-branch", verified=True, rating=5, date="test-date",
                  source="https://maps.app.goo.gl/test", author=f"test-{i}",
                  text=f"テスト本文{i}件目。", excerpt=f"本文{i}件目")
    return {**record, **changes}


def run(*posts):
    return plan({"branch": "test-branch", "reviews": list(posts)})


class ReviewPlanTests(unittest.TestCase):
    def test_every_count_preserves_reference(self):
        templates = json.loads(PROFILE.read_text(encoding="utf-8"))["reviewSlots"]
        for n, numbers in enumerate([[], [1], [1, 3], [1, 2, 3], [1, 2, 3, 5],
                                     [1, 2, 3, 4, 5], [1, 2, 3, 4, 5, 6]]):
            posts = [post(i) for i in range(n)]
            output = run(*posts)
            self.assertEqual([s["slot"] for s in output["reviewSlots"]], numbers)
            self.assertEqual(len(output["selected"]), n)
            self.assertEqual(output["skipped"], [])
            for original, slot, proof in zip(posts, output["reviewSlots"], output["selected"]):
                self.assertEqual(proof["source"], original["source"])
                self.assertEqual(proof["slot"], slot["slot"])
                self.assertNotIn("https://", json.dumps(slot))
                expected = templates[slot["slot"] - 1]
                for field in ("author", "date", "excerpt"):
                    expected["props"][field] = original[field]
                self.assertEqual(slot, expected)
                self.assertEqual(slot["startFrame"] + slot["durationFrames"], 1335)

    def test_skip_unsupported_and_unverified(self):
        for change in [dict(verified=False), dict(verified="true"), dict(branch="other"),
                       dict(rating=4), dict(rating="5"), dict(source="https://google.com.example/maps/a"),
                       dict(source="https://example@maps.google.com/abc"), dict(source="screenshot:"),
                       dict(author="［確認済み投稿者］"), dict(author="https://example.com/"),
                       dict(date=" "), dict(text=""), dict(excerpt="テスト件目")]:
            with self.subTest(change=change):
                output = run(post(1, **change))
                self.assertFalse(output["reviewSlots"])
                self.assertEqual(len(output["skipped"]), 1)

    def test_deduplicate_fill_and_limit(self):
        output = run(post(1, reviewId="same"), post(2, reviewId="same"), post(1, excerpt="テスト"),
                     post(3, text="本文1件目", excerpt="本文1件目"), post(4, rating=3),
                     *(post(i) for i in range(5, 11)))
        self.assertEqual([s["index"] for s in output["selected"]], [1, 6, 7, 8, 9, 10])
        self.assertEqual([s["reason"] for s in output["skipped"]],
                         ["duplicate"] * 3 + ["not_five_stars", "limit"])

    def test_shared_link_and_screenshot(self):
        for source in ["https://www.google.co.jp/maps/place/test", "https://maps.google.com/?cid=1",
                       "https://share.google/test", "screenshot:TEST.png#1"]:
            self.assertEqual(run(post(1, source=source))["selected"][0]["source"], source)

    def test_bad_document(self):
        for data in [None, {}, {"branch": "", "reviews": []}, {"branch": "test", "reviews": {}}]:
            with self.assertRaises(ValueError):
                plan(data)


if __name__ == "__main__":
    unittest.main()
