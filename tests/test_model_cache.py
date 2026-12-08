import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "maintenance"))
import model_cache as mc


def _blob(hub, relative, size, shared=True):
    base = hub / "blobs" if shared else hub
    path = base / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    old = 1_000_000_000
    os.utime(path, (old, old))
    return path


def _repo(hub, directory, links):
    """links: {file name in the snapshot: blob path}"""
    snap = hub / directory / "snapshots" / "rev1"
    snap.mkdir(parents=True, exist_ok=True)
    for name, target in links.items():
        os.symlink(target, snap / name)


class ModelCacheTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.hub = Path(self._tmp.name) / "hub"
        self.hub.mkdir()
        self.shared = _blob(self.hub, "ab/shared", 300)
        self.only_a = _blob(self.hub, "cd/only_a", 1000)
        self.only_b = _blob(self.hub, "ef/only_b", 2000)
        _repo(self.hub, "models--org--alpha", {"w1": self.only_a, "common": self.shared})
        _repo(self.hub, "models--org--beta", {"w1": self.only_b, "common": self.shared})
        self.leftover = _blob(self.hub, "12/leftover", 5000)

    def run_main(self, args, answer="y", current=None):
        out = io.StringIO()
        code = mc.main(["--hub", str(self.hub)] + args, out=out, ask=lambda _p: answer, current=current or "")
        return code, out.getvalue()

    def test_sizes_and_unused_files(self):
        repos, unused = mc.scan(self.hub, min_age=0)
        sizes = {r.name: r.size for r in repos}
        self.assertEqual(sizes, {"org/alpha": 1300, "org/beta": 2300})
        self.assertEqual([(Path(p).name, s) for p, s in unused], [("leftover", 5000)])

    def test_dotfiles_and_recent_files_are_not_unused(self):
        (self.hub / "blobs" / ".huggingface-sha").write_text("x")
        recent = self.hub / "blobs" / "99" / "just_downloaded"
        recent.parent.mkdir()
        recent.write_bytes(b"y" * 10)
        _, unused = mc.scan(self.hub)
        self.assertEqual([Path(p).name for p, _ in unused], ["leftover"])

    def test_list_marks_the_model_in_use_and_reports_leftovers(self):
        code, text = self.run_main([], current="org/beta")
        self.assertEqual(code, 0)
        self.assertIn("org/beta   <- the model the app uses", text)
        self.assertIn("org/alpha", text)
        self.assertIn("Unused files: 1 file(s)", text)
        self.assertNotIn("<- the model the app uses", text.split("org/alpha")[1].split("\n")[0])

    def test_remove_refuses_the_model_in_use(self):
        code, text = self.run_main(["rm", "org/alpha", "--yes"], current="org/alpha")
        self.assertEqual(code, 1)
        self.assertIn("model the app uses", text)
        self.assertTrue((self.hub / "models--org--alpha").exists())

    def test_force_allows_removing_the_model_in_use(self):
        code, _ = self.run_main(["rm", "org/alpha", "--yes", "--force"], current="org/alpha")
        self.assertEqual(code, 0)
        self.assertFalse((self.hub / "models--org--alpha").exists())

    def test_remove_keeps_files_another_model_still_uses(self):
        code, text = self.run_main(["rm", "org/alpha", "--yes"])
        self.assertEqual(code, 0)
        self.assertFalse((self.hub / "models--org--alpha").exists())
        self.assertFalse(self.only_a.exists())
        self.assertTrue(self.shared.exists())
        self.assertTrue(self.only_b.exists())
        self.assertTrue((self.hub / "models--org--beta").exists())
        self.assertIn("Removed org/alpha", text)

    def test_remove_asks_first_and_cancels_on_no(self):
        code, text = self.run_main(["rm", "org/alpha"], answer="n")
        self.assertEqual(code, 1)
        self.assertIn("Cancelled", text)
        self.assertTrue(self.only_a.exists())

    def test_remove_unknown_name_changes_nothing(self):
        code, text = self.run_main(["rm", "org/missing", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("No downloaded model named", text)
        self.assertTrue(self.only_a.exists())

    def test_remove_accepts_the_folder_name_and_any_letter_case(self):
        code, _ = self.run_main(["rm", "Models--Org--Alpha", "--yes"])
        self.assertEqual(code, 0)
        self.assertFalse((self.hub / "models--org--alpha").exists())

    def test_clean_removes_only_unused_files(self):
        # The leftover is old enough here, so clean (default 10 minute rule) takes it.
        code, text = self.run_main(["clean", "--yes"])
        self.assertEqual(code, 0)
        self.assertFalse(self.leftover.exists())
        self.assertFalse(self.leftover.parent.exists())
        self.assertTrue(self.shared.exists() and self.only_a.exists() and self.only_b.exists())
        self.assertIn("Removed 1 file(s)", text)

    def test_clean_cancels_on_no_and_reports_nothing_to_do_when_clean(self):
        code, text = self.run_main(["clean"], answer="n")
        self.assertEqual(code, 1)
        self.assertTrue(self.leftover.exists())
        self.run_main(["clean", "--yes"])
        code, text = self.run_main(["clean"])
        self.assertEqual(code, 0)
        self.assertIn("Nothing to clean", text)

    def test_standard_layout_with_blobs_inside_each_model_folder(self):
        hub = Path(self._tmp.name) / "hub2"
        blob = _blob(hub / "models--org--solo" / "blobs", "hash1", 700, shared=False)
        _repo(hub, "models--org--solo", {"w": blob})
        repos, unused = mc.scan(hub, min_age=0)
        self.assertEqual([(r.name, r.size) for r in repos], [("org/solo", 700)])
        self.assertEqual(unused, [])
        out = io.StringIO()
        code = mc.remove_model(hub, "org/solo", "", out, lambda _p: "y", yes=True)
        self.assertEqual(code, 0)
        self.assertFalse((hub / "models--org--solo").exists())

    def test_missing_cache_folder_lists_nothing(self):
        out = io.StringIO()
        code = mc.list_models(Path(self._tmp.name) / "nope", "", out)
        self.assertEqual(code, 0)
        self.assertIn("(none)", out.getvalue())

    def test_format_size(self):
        self.assertEqual(mc.format_size(0), "0 B")
        self.assertEqual(mc.format_size(23_600_000_000), "23.6 GB")
        self.assertEqual(mc.format_size(5_900_000), "5.9 MB")


if __name__ == "__main__":
    unittest.main()
