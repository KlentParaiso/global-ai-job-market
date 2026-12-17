"""
Phase 1 - Step 1: Download the two raw datasets into data/raw/.

Sources
-------
1. NextGig "Multi-ATS Job Postings Snapshot (June 2026)" on Hugging Face
   https://huggingface.co/datasets/NextGig-Rocks/global-job-postings-multi-ats
   -> individual job postings (one row per posting)

2. Our World in Data grapher "Share of artificial intelligence jobs among all job postings"
   https://ourworldindata.org/grapher/share-artificial-intelligence-job-postings
   -> country-year statistics (one row per country per year)

The two datasets have different grains and are stored in separate folders on purpose.
Raw files are never edited after download. A manifest (data/raw/download_manifest.json)
records where each file came from, when, its size and its SHA-256 hash.

Run from the project root:
    python src/01_download_data.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW = PROJECT_ROOT / "data" / "raw"
NEXTGIG_DIR = RAW / "nextgig"
OWID_DIR = RAW / "owid"

# --- NextGig (Hugging Face) -------------------------------------------------
HF_REPO_ID = "NextGig-Rocks/global-job-postings-multi-ats"
# Pin the exact commit so the analysis is reproducible even if the repo is updated.
HF_REVISION = "fc9787e07b2a9b5f11a470c503c36e854abd6378"
HF_FILES = ["nextgig_jobs_2026-06.parquet", "README.md"]

# --- Our World in Data -------------------------------------------------------
OWID_SLUG = "share-artificial-intelligence-job-postings"
OWID_BASE = f"https://ourworldindata.org/grapher/{OWID_SLUG}"
OWID_FILES = {
    # Full CSV (all countries, all years) with long column names
    f"{OWID_SLUG}.csv": f"{OWID_BASE}.csv?v=1&csvType=full&useColumnShortNames=false",
    # Metadata: source, licence, definitions, citation
    f"{OWID_SLUG}.metadata.json": f"{OWID_BASE}.metadata.json?v=1&csvType=full&useColumnShortNames=false",
    # Full indicator metadata from the OWID API (licence, producer, processing notes).
    # The id 1227955 is the "owidVariableId" given in the grapher metadata above.
    "indicator_1227955.full_metadata.json": "https://api.ourworldindata.org/v1/indicators/1227955.metadata.json",
}

USER_AGENT = "portfolio-data-download/1.0 (python urllib)"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_url(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out)


def download_nextgig() -> list[dict]:
    """Try a direct HTTPS download first; fall back to huggingface_hub."""
    NEXTGIG_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    for fname in HF_FILES:
        dest = NEXTGIG_DIR / fname
        url = f"https://huggingface.co/datasets/{HF_REPO_ID}/resolve/{HF_REVISION}/{fname}"
        method = "direct_https"
        try:
            download_url(url, dest)
        except Exception as exc:  # network/redirect issues -> use the official client
            print(f"  direct download failed ({exc}); using huggingface_hub")
            from huggingface_hub import hf_hub_download

            tmp = hf_hub_download(
                repo_id=HF_REPO_ID, repo_type="dataset", filename=fname, revision=HF_REVISION
            )
            shutil.copyfile(tmp, dest)
            method = "huggingface_hub"
        records.append(
            {
                "dataset": "nextgig_job_postings",
                "file": str(dest.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "source_url": url,
                "repo_revision": HF_REVISION,
                "method": method,
            }
        )
    return records


def download_owid() -> list[dict]:
    OWID_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    for fname, url in OWID_FILES.items():
        dest = OWID_DIR / fname
        download_url(url, dest)
        records.append(
            {
                "dataset": "owid_ai_job_postings_share",
                "file": str(dest.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "source_url": url,
                "method": "direct_https",
            }
        )
    return records


def main() -> None:
    print("Downloading NextGig job postings ...")
    records = download_nextgig()
    print("Downloading OWID AI job postings share ...")
    records += download_owid()

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for r in records:
        p = PROJECT_ROOT / r["file"]
        r["downloaded_at_utc"] = now
        r["bytes"] = p.stat().st_size
        r["sha256"] = sha256(p)
        print(f"  {r['file']}: {r['bytes']:,} bytes")

    manifest = RAW / "download_manifest.json"
    manifest.write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"Manifest written to {manifest.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
