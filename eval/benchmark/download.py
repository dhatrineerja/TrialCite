"""Download the TREC Clinical Trials 2021/2022 benchmark files: python -m eval.benchmark.download.

Corpus (ClinicalTrials.gov snapshot of 27 April 2021) and topics from trec-cds.org;
judgements from NIST. Files go to data/bench/ (never committed, ADR-0002). Downloads
resume if interrupted. Judgement files are checked against the checksums in
docs/DATA.md; every file's size and SHA-256 are written to data/bench/manifest.json.
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

DEST = Path("data/bench")
TREC = "https://www.trec-cds.org"
NIST = "https://trec.nist.gov/data/trials"
PART = "ClinicalTrials.2021-04-27.part{}.zip"
FILES = {
    **{PART.format(i): f"{TREC}/2021_data/{PART.format(i)}" for i in range(1, 6)},
    "topics2021.xml": f"{TREC}/topics2021.xml",
    "topics2022.xml": f"{TREC}/topics2022.xml",
    "qrels2021.txt": f"{NIST}/qrels2021.txt",
    "qrels2022.txt": f"{NIST}/qrels2022.txt",
}
KNOWN_SHA256 = {
    "qrels2021.txt": "ba7a2cddc90285e75cd76adcd483394a6c9bacf7017113222058ba6537e6d8ac",
    "qrels2022.txt": "e569a531489e03f7b1fab03fe169c8ea66f4a59e8180fa9858b1a6e4bdcb0c5c",
}
UA = {"User-Agent": "trialcite-benchmark-download"}


def remote_size(url: str) -> int | None:
    req = urllib.request.Request(url, method="HEAD", headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        n = r.headers.get("Content-Length")
        return int(n) if n else None


def fetch(url: str, path: Path) -> None:
    total = remote_size(url)
    have = path.stat().st_size if path.exists() else 0
    if total is not None and have == total:
        print(f"{path.name}: already complete")
        return
    if total is not None and have > total:
        path.unlink()
        have = 0
    headers = dict(UA)
    if have:
        headers["Range"] = f"bytes={have}-"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        if have and r.status != 206:  # server ignored the range: start again
            have = 0
        with path.open("ab" if have else "wb") as f:
            done = have
            next_report = done + 50 * 2**20
            while chunk := r.read(2**20):
                f.write(chunk)
                done += len(chunk)
                if done >= next_report:
                    print(f"{path.name}: {done / 2**20:.0f} / {(total or 0) / 2**20:.0f} MB")
                    next_report += 50 * 2**20
    if total is not None and path.stat().st_size != total:
        raise RuntimeError(f"{path.name}: got {path.stat().st_size} bytes, expected {total}")
    print(f"{path.name}: done")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(2**22):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {"downloaded": datetime.now(UTC).isoformat(timespec="seconds")}
    files = {}
    for name, url in FILES.items():
        path = DEST / name
        fetch(url, path)
        digest = sha256(path)
        if name in KNOWN_SHA256 and digest != KNOWN_SHA256[name]:
            print(f"{name}: checksum mismatch ({digest})", file=sys.stderr)
            return 1
        files[name] = {"url": url, "bytes": path.stat().st_size, "sha256": digest}
    manifest["files"] = files
    (DEST / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"all {len(files)} files present; manifest at {DEST / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
