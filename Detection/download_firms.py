"""Step 2: download VIIRS and MODIS detections and save them as one table."""
import argparse
import io
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

BASE = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
INDIA_BOX = "68,6,98,37.5"  # west,south,east,north (includes some neighbours)
SOURCES = ["VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT", "MODIS_NRT"]


def download(key, source, days):
    """Return the CSV text for one source."""
    url = f"{BASE}/{key}/{source}/{INDIA_BOX}/{days}"
    try:
        response = requests.get(url, timeout=60)
    except requests.RequestException as error:
        # The full error can contain your key, so show only its type.
        raise RuntimeError(f"Network problem ({type(error).__name__})") from None
    text = response.text.strip()
    if response.status_code != 200 or not text.startswith("latitude,"):
        raise RuntimeError(f"HTTP {response.status_code}: {text[:200]}")
    return text + "\n"


def prepare(text, source):
    """Turn CSV text into a clean table."""
    # Read time and confidence as text, so "0042" stays "0042".
    data = pd.read_csv(io.StringIO(text), dtype={"acq_time": str, "confidence": str})
    data["source"] = source
    stamp = data["acq_date"].astype(str) + " " + data["acq_time"].str.zfill(4)
    data["time_utc"] = pd.to_datetime(stamp, format="%Y-%m-%d %H%M", utc=True)
    data["time_ist"] = data["time_utc"].dt.tz_convert("Asia/Kolkata")
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=3, choices=range(1, 6))
    days = parser.parse_args().days

    load_dotenv()
    key = os.getenv("FIRMS_MAP_KEY")
    if not key:
        raise SystemExit("FIRMS_MAP_KEY is missing. Add it to your .env file.")

    run = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw_folder = Path("data/raw")
    raw_folder.mkdir(parents=True, exist_ok=True)

    tables, failed = [], []
    for source in SOURCES:
        try:
            text = download(key, source, days)
        except RuntimeError as error:
            print(f"{source}: FAILED - {error}")
            failed.append(source)
            continue
        (raw_folder / f"{run}_{source}.csv").write_text(text, encoding="utf-8")
        table = prepare(text, source)
        print(f"{source}: {len(table)} rows")
        if len(table):
            tables.append(table)

    if not tables:
        raise SystemExit("Nothing to save.")

    combined = pd.concat(tables, ignore_index=True).sort_values("time_utc")
        # Add new detections to a permanent history file, without duplicates.
    history = Path("data/history.csv")
    everything = combined
    if history.exists():
        old = pd.read_csv(history, dtype={"acq_date": str, "acq_time": str, "confidence": str})
        everything = pd.concat([old, combined], ignore_index=True)
    everything = everything.drop_duplicates(
        subset=["source", "latitude", "longitude", "acq_date", "acq_time"], keep="last"
    )
    everything.to_csv(history, index=False)

    # Delete raw downloads older than 7 days.
    limit = datetime.now(timezone.utc).timestamp() - 7 * 24 * 3600
    for file in raw_folder.glob("*.csv"):
        if file.stat().st_mtime < limit:
            file.unlink()
    combined.to_csv("data/firms_detections.csv", index=False)
    print(f"\nSaved {len(combined)} rows to data/firms_detections.csv")
    if failed:
        print(f"WARNING: the file is incomplete. Missing: {', '.join(failed)}")


if __name__ == "__main__":
    main()