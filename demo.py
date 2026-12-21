"""Run an original move-regression demo without writing to your own project."""

from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    cli = Path(__file__).with_name("import_paths.py")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        pkg = root / "foodcart"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("from . import OPEN\nOPEN = True\n", encoding="utf-8")
        (pkg / "cart.py").write_text("from .prices import total\n", encoding="utf-8")
        old = pkg / "prices.py"
        old.write_text("def total():\n    return 3\n", encoding="utf-8")
        before = subprocess.run([sys.executable, str(cli), str(root), "--all"], check=False)
        old.rename(pkg / "billing.py")
        print("\nAfter moving prices.py to billing.py:", flush=True)
        after = subprocess.run([sys.executable, str(cli), str(root)], check=False)
        if (before.returncode, after.returncode) != (0, 1):
            raise SystemExit("Demo failed: expected exits 0 before the move and 1 after")
        print("Demo verified: missing explicit base reported; package attribute not flagged.")


if __name__ == "__main__":
    main()
