"""Step 1: check that your FIRMS key works and see which data is available."""
import io
import os

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()  # reads the .env file in this folder
KEY = os.getenv("FIRMS_MAP_KEY")

BASE = "https://firms.modaps.eosdis.nasa.gov/api"
INDIA_BOX = "68,6,98,37.5"  # west,south,east,north (includes some neighbours)
SOURCES = ["VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT", "MODIS_NRT"]


def get_csv(url):
    """Download a CSV and turn it into a table."""
    try:
        response = requests.get(url, timeout=60)
    except requests.RequestException as error:
        # Do not print the error itself: it can contain your secret key.
        raise RuntimeError(f"Network problem ({type(error).__name__})") from None
    text = response.text.strip()
    header = text.splitlines()[0] if text else ""
    if response.status_code != 200 or "," not in header:
        raise RuntimeError(f"HTTP {response.status_code}: {text[:200]}")
    return pd.read_csv(io.StringIO(text))


def main():
    if not KEY:
        raise SystemExit("FIRMS_MAP_KEY is missing. Add it to your .env file.")

    print("Available date ranges:")
    table = get_csv(f"{BASE}/data_availability/csv/{KEY}/all")
    print(table[table["data_id"].isin(SOURCES)].to_string(index=False))

    print("\nDetections over the India box, last 3 days:")
    for source in SOURCES:
        try:
            data = get_csv(f"{BASE}/area/csv/{KEY}/{source}/{INDIA_BOX}/3")
        except RuntimeError as error:
            print(f"  {source}: FAILED - {error}")
            continue
        print(f"  {source}: {len(data)} rows")
        if "satellite" in data.columns and len(data):
            print(f"     satellite codes: {data['satellite'].unique().tolist()}")


if __name__ == "__main__":
    main()