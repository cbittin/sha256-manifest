# sha256-manifest

Hash a directory tree into a SHA-256 manifest, then re-hash it on the other side of a transfer to prove nothing moved. Plain text output, no database, no daemon.

## Quick start

```sh
python -m manifest build src/ --out manifest.txt
python -m manifest verify manifest.txt --root src/
```

`build` writes one record per file. `verify` re-hashes the tree and exits non-zero on any drift.

## Commands

| Command | Purpose |
| --- | --- |
| `build ROOT` | Walk `ROOT`, hash every regular file, emit a manifest |
| `verify MANIFEST` | Re-hash `--root` and compare against the manifest |

### build

| Flag | Default | Meaning |
| --- | --- | --- |
| `--out PATH` | stdout | Write the manifest to a file instead of stdout |
| `--include-hidden` | off | Also hash dotfiles and dot-directories |

### verify

| Flag | Default | Meaning |
| --- | --- | --- |
| `--root PATH` | `.` | Directory the manifest paths resolve against |
| `--strict-extra` | off | Also fail when the tree holds files the manifest does not list |
| `--quiet` | off | Suppress the report, keep the exit code |

## Output

```
$ python -m manifest verify manifest.txt --root src/
checked 3 matched 2
mismatched src/manifest.py
missing    src/gone.py
```

Record format is `<sha256>  <size>  <relative-path>`, two spaces between fields. Lines starting with `#` are comments. Details in `docs/manifest-format.md`.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Manifest matches the tree |
| 1 | Drift: missing, mismatched, or extra files |
| 2 | Bad arguments, unreadable manifest, or malformed record |

## Tests

```sh
python -m unittest discover -s tests -v
```

Symlinks are skipped on purpose: they make the manifest depend on where it was built.
