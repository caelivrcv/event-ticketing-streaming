"""Inspect a source-only packaging manifest. Does not delete, zip, upload or publish."""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = {"app", "fixtures", "migrations", "requirements", "scripts", "tests"}
SOURCE_FILES = {
    ".gitignore",
    ".env.example",
    "README.md",
    "LICENSE",
    "pyproject.toml",
    "alembic.ini",
    "requirements.lock",
}
EXCLUDED = {"__pycache__", ".pytest_cache", ".ruff_cache", "node_modules", ".cache"}
BINARY = {".exe", ".dll", ".pyd", ".so", ".dylib", ".pem", ".key", ".pyc"}
KEY = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}")


def inspect():
    files, issues = [], []
    for folder in sorted(SOURCE_DIRS):
        if not (ROOT / folder).exists():
            issues.append(f"Missing source directory: {folder}")
            continue
        for path in (ROOT / folder).rglob("*"):
            rel = path.relative_to(ROOT)
            if set(rel.parts) & EXCLUDED:
                continue
            if path.is_symlink():
                issues.append(
                    f"Symlink requires review (broken or external target possible): {rel.as_posix()}"
                )
            elif path.is_file():
                files.append(path)
    files.extend(ROOT / name for name in SOURCE_FILES if (ROOT / name).is_file())
    manifest = []
    for path in sorted(files):
        rel = path.relative_to(ROOT).as_posix()
        if path.suffix.lower() in BINARY or (path.name.startswith(".env") and path.name != ".env.example"):
            issues.append(f"Excluded binary/credential material in source: {rel}")
            continue
        raw = path.read_bytes()
        if KEY.search(raw):
            issues.append(f"Possible secret material requires review: {rel}")
        manifest.append({"path": rel, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
    local = [p.name for p in ROOT.iterdir() if p.name not in SOURCE_FILES | SOURCE_DIRS | {".git"}]
    return {
        "git_metadata_present": (ROOT / ".git").exists(),
        "source_files": manifest,
        "source_bytes": sum(f["bytes"] for f in manifest),
        "source_files_over_10_mib": [f["path"] for f in manifest if f["bytes"] > 10 * 1024**2],
        "excluded_workspace_entries": sorted(local),
        "issues": issues,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = inspect()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: (len(v) if k == "source_files" else v) for k, v in report.items()}, indent=2))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
