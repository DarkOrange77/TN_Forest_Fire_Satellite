"""Read INSAT-3DS fire KML files from insat_data and save them as one table."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

KEEP_DAYS = 1
NS = {"k": "http://www.opengis.net/kml/2.2"}
COLUMNS = ["latitude", "longitude", "source", "time_utc", "time_ist", "details", "file"]

rows, files = [], 0
cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=KEEP_DAYS)

for path in Path("insat_data").rglob("*_L2P_FIR_*.kml"):
    # The file name holds the date and time (UTC), e.g. 23DEC2026_0030
    match = re.search(r"_(\d{2}[A-Z]{3}\d{4}_\d{4})_", path.name)
    if not match:
        continue
    time_utc = pd.to_datetime(match.group(1), format="%d%b%Y_%H%M", utc=True)
    if time_utc < cutoff:
        continue
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        print(f"Skipped unreadable file: {path.name}")
        continue
    files += 1

    for mark in root.findall(".//k:Placemark", NS):
        name = mark.findtext("k:name", "", NS).strip()
        coords = mark.findtext(".//k:Point/k:coordinates", "", NS).strip()
        if "NO FIRE" in name.upper() or not coords:
            continue  # placeholder, not a detection
        lon, lat = (float(x) for x in coords.split(",")[:2])
        rows.append({
            "latitude": lat, "longitude": lon, "source": "INSAT3DS_FIR",
            "time_utc": time_utc, "time_ist": time_utc.tz_convert("Asia/Kolkata"),
            "details": " ".join(t.strip() for t in mark.itertext() if t.strip()),
            "file": path.name,
        })

Path("data").mkdir(exist_ok=True)
pd.DataFrame(rows, columns=COLUMNS).to_csv("data/insat_detections.csv", index=False)
print(f"INSAT: {files} recent files read, {len(rows)} detections")