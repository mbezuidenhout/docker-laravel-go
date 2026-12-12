import unittest
from unittest.mock import patch
from release_plan import make_plan, compatible_skeleton, framework_versions


def frameworks(*versions):
    return {v: {"go_version": "1.26"} for v in versions}


def pairs(plan):
    return {(item["framework"], item["go"]) for item in plan["matrix"]["include"]}


class ReleasePlanTests(unittest.TestCase):
    def test_framework_discovery(self):
        responses = {
            "https://proxy.golang.org/go.laravel.com/@v/list": b"v0.3.0\nv0.4.0-rc.1\n",
            "https://proxy.golang.org/go.laravel.com/@v/v0.3.0.mod": b"module go.laravel.com\n\ngo 1.27.2\n",
        }
        with patch("release_plan.get", side_effect=responses.__getitem__):
            self.assertEqual(framework_versions(), {"0.3.0": {"go_version": "1.27.2"}})

    def test_minimum_go_version_is_enforced(self):
        with self.assertRaises(ValueError):
            make_plan({"0.3.0": {"go_version": "1.27.2"}}, {"1.27.1"}, ["v0.3.0"], {})

    def test_initial_build_preserves_legacy(self):
        plan = make_plan(frameworks("0.1.6", "0.3.0"), {"1.26.0", "1.27.1"},
                         ["v0.1.2", "v0.3.0"], {"latest": {"digest": "old"}})
        self.assertEqual(pairs(plan), {("0.3.0", "1.27.1")})
        self.assertTrue(plan["preserve_legacy"])
        self.assertTrue(plan["promote"])

    def test_no_change(self):
        existing = {"laravel-0.3.0-go-1.27.1": {"digest": "abc"},
                    "latest": {"digest": "abc"}}
        plan = make_plan(frameworks("0.3.0"), {"1.27.1"}, ["v0.3.0"], existing)
        self.assertFalse(plan["has_builds"])
        self.assertFalse(plan["promote"])

    def test_missed_releases_and_latest(self):
        existing = {"laravel-0.3.0-go-1.27.1": {"digest": "abc"}}
        plan = make_plan(frameworks("0.3.0", "0.3.1", "0.3.2"),
                         {"1.27.1", "1.28.0", "1.28.1"}, ["v0.3.0"], existing)
        self.assertEqual(pairs(plan), {("0.3.1", "1.28.1"),
                                      ("0.3.2", "1.28.0"), ("0.3.2", "1.28.1")})
        self.assertEqual(plan["latest_tag"], "laravel-0.3.2-go-1.28.1")

    def test_patch_reuses_skeleton(self):
        self.assertEqual(compatible_skeleton("0.3.2", ["v0.3.0", "v0.3.1", "v0.4.0"]), "v0.3.1")

    def test_missing_skeleton_fails_closed(self):
        with self.assertRaises(ValueError):
            make_plan(frameworks("0.4.0"), {"1.28.0"}, ["v0.3.0"], {})

    def test_repair_latest_after_interrupted_promotion(self):
        plan = make_plan(frameworks("0.3.0"), {"1.27.1"}, ["v0.3.0"],
                         {"laravel-0.3.0-go-1.27.1": {"digest": "abc"}, "latest": {"digest": "old"}})
        self.assertFalse(plan["has_builds"])
        self.assertTrue(plan["promote"])

    def test_new_go_only(self):
        plan = make_plan(frameworks("0.3.0"), {"1.27.0", "1.27.1"}, ["v0.3.0"],
                         {"laravel-0.3.0-go-1.27.0": {"digest": "abc"}})
        self.assertEqual(pairs(plan), {("0.3.0", "1.27.1")})

    def test_new_framework_only(self):
        plan = make_plan(frameworks("0.3.0", "0.3.1"), {"1.27.0"}, ["v0.3.0"],
                         {"laravel-0.3.0-go-1.27.0": {"digest": "abc"}})
        self.assertEqual(pairs(plan), {("0.3.1", "1.27.0")})


if __name__ == "__main__":
    unittest.main()
