---
name: import-paths
description: Audit Python relative import paths after moving or renaming packages or modules. Use when looking for broken internal relative references without importing the project. Not for external dependencies or deciding whether a package exports a symbol.
---

# Import Paths

1. Identify the import root from the project layout. For `repo/src/pkga/__init__.py`, the root is `repo/src`; for a flat package layout it is `repo`. If there are multiple roots, check them separately and mention that cross-root namespace resolution is out of scope.
2. Run `python3 <skill-directory>/import_paths.py <source-root> --json`. Point it at source, not a virtual environment. Pass `--exclude <directory-basename>` only for intentional omissions.
3. For each missing explicit base, cite file and line, then verify the proposed replacement exists and is the intended module. For beyond-root results, verify the import root before changing the dots. Read the actual usages before making changes.
4. Don't rewrite a name marked `symbol-or-dynamic` merely because no matching file exists. It could be defined in `__init__.py`, re-exported, or supplied at runtime.
5. Call out unreadable or excluded sources. If editing is in scope, rerun the audit after the move and run the project's authorized import tests as a separate check. This audit never executes source and cannot prove imports work at runtime.
