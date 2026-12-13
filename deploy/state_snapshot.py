#!/usr/bin/env python3
"""Consistent copies of Rentron's /state for off-host backups.

snapshot SRC DEST  copy SRC to a new DEST while the bot keeps running.
                   SQLite databases go through SQLite's online backup API,
                   so each copy is consistent; other files are copied as-is.
                   Writes DEST/SNAPSHOT.json (sizes, SHA-256, integrity).
verify DIR         check a snapshot or a restored copy against its manifest
                   and run PRAGMA integrity_check on every database.

Runs on the host as root with only the standard library (Python 3.10+).
Never prints file contents.
"""

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

MANIFEST = "SNAPSHOT.json"
SQLITE_HEADER = b"SQLite format 3\x00"
# Folded into the database copy by the backup API; copying them raw would be
# both inconsistent and useless.
SQLITE_SIDECARS = ("-wal", "-shm", "-journal")


class SnapshotError(Exception):
    pass


def is_sqlite(path):
    try:
        with open(path, "rb") as handle:
            return handle.read(len(SQLITE_HEADER)) == SQLITE_HEADER
    except OSError:
        return False


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def integrity(path):
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute("PRAGMA integrity_check").fetchall()
    finally:
        conn.close()
    result = "; ".join(str(row[0]) for row in rows)
    return result


def _is_sidecar(name, names):
    for suffix in SQLITE_SIDECARS:
        if name.endswith(suffix) and name[: -len(suffix)] in names:
            return True
    return False


def _backup_sqlite(src, dst, attempts=5):
    for attempt in range(1, attempts + 1):
        try:
            source = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=30)
            target = sqlite3.connect(dst)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            return
        except sqlite3.OperationalError:
            if attempt == attempts:
                raise
            time.sleep(attempt)


def snapshot(src, dest):
    src, dest = Path(src), Path(dest)
    if not src.is_dir():
        raise SnapshotError(f"source {src} is not a directory")
    if dest.exists() and any(dest.iterdir()):
        raise SnapshotError(f"destination {dest} is not empty")
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)

    entries, problems = [], []
    for root, dirs, files in os.walk(src):
        dirs.sort()
        rel_root = Path(root).relative_to(src)
        (dest / rel_root).mkdir(parents=True, exist_ok=True)
        shutil.copystat(root, dest / rel_root)
        names = set(files)
        for name in sorted(files):
            source = Path(root) / name
            rel = rel_root / name
            target = dest / rel
            if source.is_symlink() or not source.is_file():
                continue
            if _is_sidecar(name, names):
                continue
            entry = {"path": rel.as_posix()}
            if is_sqlite(source):
                _backup_sqlite(source, target)
                shutil.copymode(source, target)
                entry["sqlite"] = integrity(target)
                if entry["sqlite"] != "ok":
                    problems.append(f"{rel}: integrity_check {entry['sqlite']}")
            else:
                shutil.copy2(source, target)
            entry["size"] = target.stat().st_size
            entry["sha256"] = sha256(target)
            entries.append(entry)

    manifest = {
        "source": str(src),
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "files": entries,
    }
    with open(dest / MANIFEST, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1)
    os.chmod(dest / MANIFEST, 0o600)
    if problems:
        raise SnapshotError("; ".join(problems))
    return manifest


def verify(directory):
    directory = Path(directory)
    try:
        manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SnapshotError(f"cannot read {MANIFEST}: {type(exc).__name__}") from None
    problems, databases = [], 0
    for entry in manifest["files"]:
        path = directory / entry["path"]
        if not path.is_file():
            problems.append(f"{entry['path']}: missing")
            continue
        if sha256(path) != entry["sha256"]:
            problems.append(f"{entry['path']}: checksum differs")
        if "sqlite" in entry:
            databases += 1
            result = integrity(path)
            if result != "ok":
                problems.append(f"{entry['path']}: integrity_check {result}")
    if problems:
        raise SnapshotError("; ".join(problems))
    return len(manifest["files"]), databases


def main(argv):
    try:
        if len(argv) == 3 and argv[0] == "snapshot":
            manifest = snapshot(argv[1], argv[2])
            databases = sum(1 for entry in manifest["files"] if "sqlite" in entry)
            print(f"snapshot: {len(manifest['files'])} files, {databases} SQLite databases, all integrity checks ok")
        elif len(argv) == 2 and argv[0] == "verify":
            files, databases = verify(argv[1])
            print(f"verify: {files} files match the manifest, {databases} SQLite databases pass integrity_check")
        else:
            raise SnapshotError("usage: state_snapshot.py snapshot SRC DEST | verify DIR")
    except (SnapshotError, OSError, sqlite3.Error) as exc:
        print(f"state_snapshot: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
