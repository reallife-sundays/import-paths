import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).with_name("import_paths.py")


class ImportPaths(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def put(self, rel, source):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(source, encoding="utf-8")
        return p

    def audit(self, *args, status=0):
        proc = subprocess.run([sys.executable, str(CLI), str(self.root), "--json", *args],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, status, proc.stderr or proc.stdout)
        return json.loads(proc.stdout)

    def test_move_reports_missing_explicit_base_not_attribute(self):
        self.put("a/__init__.py", "from . import value\n")
        self.put("a/tasks.py", "from .old import calc as c\n")
        original = self.put("a/old.py", "calc = 1\n")
        before = self.audit()
        self.assertEqual(before["imports"][0]["candidates"], {"value": "symbol-or-dynamic"})
        original.rename(self.root / "a/new.py")
        after = self.audit(status=1)
        self.assertEqual(after["counts"]["missing"], 1)
        self.assertEqual(after["imports"][1]["base"], "a.old")
        self.assertEqual(after["imports"][1]["names"], ["calc"])

    def test_initializer_and_parent_resolution(self):
        self.put("cart/__init__.py", "from .tax import RATE\n")
        self.put("cart/tax.py", "RATE = 0\n")
        self.put("cart/tools/__init__.py", "from .. import tax\n")
        imports = self.audit()["imports"]
        self.assertEqual([x["base"] for x in imports], ["cart.tax", "cart"])
        self.assertEqual(imports[1]["candidates"], {"tax": "module-candidate"})

    def test_root_boundary_and_top_level_module(self):
        self.put("a.py", "from . import b\n")
        self.put("pkg/sub/module.py", "from ... import c\n")
        report = self.audit(status=1)
        self.assertEqual(report["counts"]["beyond_root"], 2)

    def test_parse_failure_distinct_from_missing(self):
        self.put("pkg/a.py", "def unfinished(\n")
        self.put("pkg/b.py", "from .gone import y\n")
        report = self.audit(status=2)
        self.assertEqual(report["errors"][0]["file"], "pkg/a.py")
        self.assertEqual(report["errors"][0]["line"], 1)
        self.assertEqual(report["counts"]["missing"], 1)

    def test_never_executes_module(self):
        self.put("app/__init__.py", "raise RuntimeError('not executed')\n")
        self.put("app/main.py", "import external\nfrom . import foo\n")
        self.assertEqual(self.audit()["counts"]["relative_imports"], 1)

    def test_namespace_and_collision_with_plain_module(self):
        self.put("pkg/inside.py", "from . import item\n")
        self.put("pkg/item.py", "")
        self.assertEqual(self.audit()["imports"][0]["candidates"], {"item": "module-candidate"})
        self.put("pkg.py", "")
        self.assertEqual(self.audit()["counts"]["relative_imports"], 0)

    def test_regular_package_shadows_plain_module(self):
        self.put("pkg/__init__.py", "from . import item\n")
        self.put("pkg/item.py", "")
        self.put("pkg.py", "from . import never\n")
        self.assertEqual(self.audit()["counts"]["relative_imports"], 1)

    def test_exclusion_is_not_missing(self):
        self.put("pkg/main.py", "from .generators.child import thing\n")
        self.put("pkg/generators/child.py", "")
        report = self.audit("--exclude", "generators")
        self.assertEqual(report["counts"]["not_checked"], 1)
        self.assertFalse(report["counts"]["missing"])

    def test_preserves_non_utf8_source_and_order(self):
        p = self.put("pkg/code.py", "")
        p.write_bytes(b"# coding: latin-1\n# caf\xe9\nfrom . import first\nfrom . import second\n")
        self.assertEqual([i["names"][0] for i in self.audit()["imports"]], ["first", "second"])

    def test_wildcard_not_a_module_candidate(self):
        self.put("pkg/main.py", "from . import *\n")
        self.assertEqual(self.audit()["imports"][0]["candidates"], {})


if __name__ == "__main__":
    unittest.main()
