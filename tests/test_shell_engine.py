"""Tests for the command parser and virtual filesystem."""

import tempfile
import unittest
import zipfile
from pathlib import Path

from shell_engine import ShellEngine


class ShellEngineTests(unittest.TestCase):
    """Verify supported shell behavior without starting a GUI."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.archive = Path(self.temp_dir.name) / "tree.zip"
        with zipfile.ZipFile(self.archive, "w") as bundle:
            bundle.writestr("docs/guide.txt", "first\nsecond\nthird\n")
            bundle.writestr("docs/nested/readme.txt", "nested\n")
            bundle.writestr("empty/", "")
        self.shell = ShellEngine(str(self.archive))

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_quoted_arguments_are_parsed(self) -> None:
        result = self.shell.execute('head -n 2 "/docs/guide.txt"')
        self.assertEqual(result.output, "first\nsecond")
        self.assertFalse(result.error)

    def test_ls_and_cd_use_virtual_tree(self) -> None:
        self.assertEqual(self.shell.execute("ls /").output, "docs  empty")
        self.shell.execute("cd /docs")
        self.assertEqual(self.shell.cwd, "/docs")
        self.assertEqual(self.shell.execute("ls").output, "guide.txt  nested")

    def test_find_matches_names_recursively(self) -> None:
        result = self.shell.execute('find / -name "*.txt"')
        self.assertIn("/docs/guide.txt", result.output)
        self.assertIn("/docs/nested/readme.txt", result.output)

    def test_move_and_owner_change_are_in_memory(self) -> None:
        moved = self.shell.execute("mv /docs/guide.txt /docs/manual.txt")
        self.assertFalse(moved.error)
        changed = self.shell.execute("chown student /docs/manual.txt")
        self.assertFalse(changed.error)
        node, _, _ = self.shell.resolve("/docs/manual.txt")
        self.assertEqual(node.owner, "student")
        self.assertIsNone(self.shell.resolve("/docs/guide.txt")[0])

    def test_invalid_commands_and_arguments_report_errors(self) -> None:
        self.assertTrue(self.shell.execute("unknown").error)
        self.assertTrue(self.shell.execute("ls a b").error)
        bad_count = self.shell.execute("head -n nope /docs/guide.txt")
        self.assertTrue(bad_count.error)
        self.assertTrue(self.shell.execute("cd /missing").error)

    def test_exit_and_empty_input(self) -> None:
        self.assertTrue(self.shell.execute("exit").should_exit)
        self.assertEqual(self.shell.execute("  ").output, "")

    def test_zip_is_not_extracted(self) -> None:
        files = set(Path(self.temp_dir.name).iterdir())
        self.assertEqual(files, {self.archive})


if __name__ == "__main__":
    unittest.main()
