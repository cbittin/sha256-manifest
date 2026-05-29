"""Build and verify SHA-256 manifests for directory transfers.

Each record is a single line of the form::

    <sha256>  <size>  <relative-posix-path>

Lines starting with ``#`` are comments and are ignored by the parser.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Sequence

CHUNK_SIZE = 1 << 20
MANIFEST_HEADER = "# sha256-manifest v1"
DIGEST_LEN = 64
HEX_DIGITS = set("0123456789abcdef")
SEPARATOR = "  "


class ManifestError(Exception):
    """Raised when a manifest cannot be parsed or a path is unsafe."""


@dataclass(frozen=True)
class Entry:
    """One file record stored inside a manifest."""

    path: str
    size: int
    digest: str

    def to_line(self) -> str:
        return f"{self.digest}{SEPARATOR}{self.size}{SEPARATOR}{self.path}"

    @classmethod
    def from_line(cls, line: str, lineno: int = 0) -> "Entry":
        parts = line.split(SEPARATOR)
        if len(parts) != 3:
            raise ManifestError(f"line {lineno}: expected 3 fields, got {len(parts)}")
        digest, raw_size, path = parts
        if len(digest) != DIGEST_LEN or not set(digest) <= HEX_DIGITS:
            raise ManifestError(f"line {lineno}: bad digest {digest!r}")
        try:
            size = int(raw_size)
        except ValueError as exc:
            raise ManifestError(f"line {lineno}: bad size {raw_size!r}") from exc
        if size < 0:
            raise ManifestError(f"line {lineno}: negative size")
        if not path or path.startswith("/") or ".." in Path(path).parts:
            raise ManifestError(f"line {lineno}: unsafe path {path!r}")
        return cls(path=path, size=size, digest=digest)


@dataclass
class Report:
    """Outcome of comparing a manifest against a directory tree."""

    checked: int = 0
    matched: int = 0
    missing: list = field(default_factory=list)
    mismatched: list = field(default_factory=list)
    extra: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.missing or self.mismatched or self.extra)

    def lines(self) -> list:
        out = [f"checked {self.checked} matched {self.matched}"]
        out.extend(f"missing    {path}" for path in self.missing)
        out.extend(f"mismatched {path}" for path in self.mismatched)
        out.extend(f"extra      {path}" for path in self.extra)
        return out


def hash_file(path: Path, chunk_size: int = CHUNK_SIZE) -> tuple:
    """Return the sha256 hex digest and byte size of ``path``."""

    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def iter_files(root: Path, include_hidden: bool = False) -> Iterator[Path]:
    """Yield regular files under ``root`` in a stable order."""

    if not root.is_dir():
        raise ManifestError(f"not a directory: {root}")
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root)
        if not include_hidden and any(part.startswith(".") for part in relative.parts):
            continue
        yield path


def build_entries(root: Path, include_hidden: bool = False) -> list:
    """Hash every selected file under ``root`` into manifest entries."""

    entries = []
    for path in iter_files(root, include_hidden):
        digest, size = hash_file(path)
        entries.append(
            Entry(path=path.relative_to(root).as_posix(), size=size, digest=digest)
        )
    entries.sort(key=lambda entry: entry.path)
    return entries


def render(entries: Sequence[Entry], root_name: str = "") -> str:
    """Serialise entries into manifest text with a trailing newline."""

    lines = [MANIFEST_HEADER]
    if root_name:
        lines.append(f"# root {root_name}")
    lines.extend(entry.to_line() for entry in entries)
    return "\n".join(lines) + "\n"


def parse(text: str) -> list:
    """Parse manifest text, skipping comments and blank lines."""

    entries = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip()
        if not line or line.startswith("#"):
            continue
        entries.append(Entry.from_line(line, lineno))
    return entries


def verify(root: Path, entries: Sequence[Entry], strict_extra: bool = False) -> Report:
    """Re-hash ``root`` and compare it against parsed ``entries``."""

    report = Report()
    for entry in entries:
        report.checked += 1
        target = root / entry.path
        if not target.is_file():
            report.missing.append(entry.path)
            continue
        digest, size = hash_file(target)
        if digest != entry.digest or size != entry.size:
            report.mismatched.append(entry.path)
        else:
            report.matched += 1
    if strict_extra:
        known = {entry.path for entry in entries}
        for path in iter_files(root):
            relative = path.relative_to(root).as_posix()
            if relative not in known:
                report.extra.append(relative)
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="manifest",
        description="Build and verify SHA-256 manifests for directory transfers.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    build = subparsers.add_parser("build", help="hash a directory into a manifest")
    build.add_argument("root", type=Path, help="directory to scan")
    build.add_argument("--out", type=Path, default=None, help="write here instead of stdout")
    build.add_argument("--include-hidden", action="store_true", help="also hash dotfiles")

    check = subparsers.add_parser("verify", help="re-hash a directory against a manifest")
    check.add_argument("manifest", type=Path, help="manifest file to read")
    check.add_argument("--root", type=Path, default=Path("."), help="tree to verify")
    check.add_argument("--strict-extra", action="store_true", help="fail on unlisted files")
    check.add_argument("--quiet", action="store_true", help="suppress the report")
    return parser


def cmd_build(args: argparse.Namespace) -> int:
    entries = build_entries(args.root, args.include_hidden)
    text = render(entries, root_name=args.root.name)
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {len(entries)} entries to {args.out}", file=sys.stderr)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    try:
        text = args.manifest.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"cannot read manifest: {exc}", file=sys.stderr)
        return 2
    entries = parse(text)
    report = verify(args.root, entries, args.strict_extra)
    if not args.quiet:
        for line in report.lines():
            print(line)
    return 0 if report.ok else 1


def main(argv: Sequence[str] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            return cmd_build(args)
        return cmd_verify(args)
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
