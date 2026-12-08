import subprocess
import unittest

from helpers import TreeMixin

import check_immutable

PUBLISHED = "sales/order/placed/v1.0.json"
TRIAL = "temporary/order/placed/v1.0.json"


class ImmutableTest(TreeMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.write(PUBLISHED)
        self.write(TRIAL)
        self.commit("publish")
        self.git("checkout", "-q", "-b", "feature")

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.workdir, check=True, capture_output=True, text=True
        ).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def errors(self, base="main"):
        return check_immutable.check(self.workdir, check_immutable.resolve_base(self.workdir, base))

    def test_unchanged_tree_passes(self):
        self.assertEqual(self.errors(), [])

    def test_new_files_are_allowed(self):
        self.write("sales/order/placed/v1.1.json")
        self.write("sales/order/shipped/v1.0.json")
        self.assertEqual(self.errors(), [])

    def test_modifying_published_schema_fails(self):
        path = self.root / PUBLISHED
        path.write_text(path.read_text().replace('"Test"', '"Changed"'))
        errors = self.errors()
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("public/" + PUBLISHED, errors[0])
        self.assertIn("modified", errors[0])

    def test_whitespace_only_change_fails(self):
        path = self.root / PUBLISHED
        path.write_text(path.read_text() + "\n")
        self.assertEqual(len(self.errors()), 1)

    def test_committed_modification_fails(self):
        path = self.root / PUBLISHED
        path.write_text("{}\n")
        self.commit("tamper")
        self.assertEqual(len(self.errors()), 1)

    def test_deleting_published_schema_fails(self):
        (self.root / PUBLISHED).unlink()
        errors = self.errors()
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("deleted", errors[0])

    def test_renaming_published_schema_fails(self):
        (self.root / PUBLISHED).rename(self.root / "sales/order/placed/v1.1.json")
        errors = self.errors()
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("deleted", errors[0])

    def test_temporary_schemas_may_change(self):
        (self.root / TRIAL).write_text("{}\n")
        self.assertEqual(self.errors(), [])

    def test_temporary_schemas_may_be_deleted(self):
        (self.root / TRIAL).unlink()
        self.assertEqual(self.errors(), [])

    def test_baseline_is_merge_base_with_main(self):
        # A schema published on main after this branch diverged is not
        # visible on the branch; that must not count as a deletion.
        self.git("checkout", "-q", "main")
        self.write("sales/order/shipped/v1.0.json")
        self.commit("publish shipped")
        self.git("checkout", "-q", "feature")
        self.assertEqual(self.errors(), [])

    def test_explicit_commit_sha_base(self):
        sha = self.git("rev-parse", "main")
        (self.root / PUBLISHED).write_text("{}\n")
        self.assertEqual(len(self.errors(base=sha)), 1)

    def test_all_zero_base_means_no_baseline(self):
        self.assertIsNone(check_immutable.resolve_base(self.workdir, "0" * 40))

    def test_unknown_base_raises(self):
        with self.assertRaises(check_immutable.BaseError):
            check_immutable.resolve_base(self.workdir, "does-not-exist")


if __name__ == "__main__":
    unittest.main()
