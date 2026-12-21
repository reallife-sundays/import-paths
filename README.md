# Import Paths

**Move a Python module without guessing which relative imports you broke.**

Import Paths reads Python files with the standard-library AST parser and checks relative imports against the files on one source root. It never imports or executes the project. It catches an explicit reference to a moved module without pretending that every imported name must be another file.

## Run it

Requires Python 3.10+ and no dependencies. Pass the directory that would be on Python's import path, not the package folder inside it. In a repository with `src/my_package/__init__.py`, pass `src`.

```sh
python3 import_paths.py src
python3 import_paths.py src --all
python3 import_paths.py src --json
python3 import_paths.py src --exclude generated
```

`--all` prints resolved edges too. JSON includes source file, line, importing module, written relative reference, resolved base, imported names, and possible submodules. Results are ordered by directory, filename and line.

```sh
python3 demo.py
python3 -m unittest -v
```

The demo creates a temporary package, moves `prices.py`, and verifies that `cart.py` is reported:

```text
foodcart/cart.py:1: missing: from .prices import total -> foodcart.prices
2 relative import(s); 1 missing base(s), 0 beyond root, 0 not checked, 0 scan error(s).
```

It also leaves `from . import OPEN` alone. `OPEN` could be a package attribute, so the absence of `OPEN.py` is not an error.

## What the statuses mean

| Status | Meaning |
| --- | --- |
| `found` | The explicit base is a Python source module, package or local namespace candidate. |
| `missing` | There is no explicit base under the specified source root, or a plain module blocks the path to one of its supposed children. |
| `beyond-root` | Relative dots climb above the starting package. Check that you passed the import root first. |
| `not-checked` | The base crosses an excluded or symlinked path. |
| `scan-error` | A source or directory could not be read or parsed. The report is incomplete. |

For a found package, a name to the right of `import` is a `module-candidate` if a matching module/package exists, otherwise `symbol-or-dynamic`. Neither is a verdict about the actual symbol. The text default only lists non-found results. Exit status: **0** no missing or beyond-root bases, **1** one or more missing or beyond-root bases, **2** input or scan error. `not-checked` does not fail the scan.

## Codex skill

Copy this checkout to `.agents/skills/import-paths/` inside a project you control. Start a new Codex session and ask it to use `$import-paths` to audit a package move. See [SKILL.md](SKILL.md).

## Limits

Only relative `from` imports and one filesystem root are modeled. Absolute imports, dynamic imports, compiled extensions, namespace packages contributed by another root, runtime import hooks, and verification of exported symbols are out of scope. An edge in a conditional block is still listed. Hidden entries, common environment/build directories, and symlinks are not traversed; an explicit base under a skipped directory is marked `not-checked`. Large source files (over 4 MiB) are reported as scan errors. Check your package's packaging metadata and run normal import tests when permitted before treating an audit as complete.

MIT licensed.
