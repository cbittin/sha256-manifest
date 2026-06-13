# Manifest format

One record per line, fields separated by two spaces:

```
<sha256-hex>  <size-bytes>  <relative-posix-path>
```

Rules:

- `sha256-hex` is 64 lowercase hex characters.
- `size-bytes` is a non-negative decimal integer.
- Paths are relative to the scanned root and always use `/`.
- Paths containing `..`, or starting with `/`, are rejected by the parser.
- Blank lines and lines starting with `#` are ignored.
- The first line written by `build` is `# sha256-manifest v1`.
- Records are sorted by path, so two builds of the same tree are byte-identical.
- Symlinks are never recorded; hash the target tree if you need them.
- A file name containing two consecutive spaces cannot be represented; rename it.

## Verifying across machines

Copy the manifest next to the tree, then run `verify` with `--root` pointed at the
received directory. A clean run exits 0. Drift exits 1 and prints `missing`,
`mismatched`, or `extra` lines. A malformed manifest exits 2 before any file is
hashed.
