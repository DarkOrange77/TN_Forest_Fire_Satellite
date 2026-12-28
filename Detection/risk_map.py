"""Build a fire-history risk map (about 1 km cells) and test it on 2025-2026."""
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

CELL = 0.01      # degrees, about 1 km
KEY = 100000     # used to join row and column numbers into one cell ID
HIGH, MEDIUM = 6, 4  # years with fire nearby, out of the last 7
NEIGHBOURS = [dy * KEY + dx for dy in (-1, 0, 1) for dx in (-1, 0, 1)]


def cell_id(lat, lon):
    iy = np.floor(np.asarray(lat) / CELL).astype("int64")
    ix = np.floor(np.asarray(lon) / CELL).astype("int64")
    return iy * KEY + ix


def parse_dates(text):
    iso = str(text.iloc[0])[:4].isdigit()  # 2018-04-01 or 01-04-2018
    return pd.to_datetime(text, format="%Y-%m-%d" if iso else "%d-%m-%Y")


# 1. Forest mask, widened by one pixel
with rasterio.open("india_forest.tif") as tif:
    band, transform = tif.read(1), tif.transform
forest = band == 1 if band.max() <= 1 else np.isin(band, [1, 2, 3, 4, 5, 8])
near = forest.copy()
for dy in (-1, 0, 1):
    for dx in (-1, 0, 1):
        near |= np.roll(forest, (dy, dx), axis=(0, 1))


def in_forest(lat, lon):
    col = np.floor((lon - transform.c) / transform.a).astype(int)
    row = np.floor((lat - transform.f) / transform.e).astype(int)
    inside = (row >= 0) & (row < near.shape[0]) & (col >= 0) & (col < near.shape[1])
    result = np.zeros(len(lat), dtype=bool)
    result[inside] = near[row[inside], col[inside]]
    return result


# 2. Fire history (large files are read in pieces)
parts, static = [], set()
for path in Path("data/archive").glob("*.csv"):
    wanted = {"latitude", "longitude", "acq_date", "confidence", "type"}
    for chunk in pd.read_csv(path, usecols=lambda c: c in wanted, chunksize=500000):
        if "type" in chunk:  # type 2 = fixed heat source, such as a factory
            other = chunk[chunk["type"] == 2]
            static.update(cell_id(other["latitude"], other["longitude"]).tolist())
            chunk = chunk[chunk["type"] == 0]
        chunk = chunk[chunk["confidence"] != "l"]
        chunk = chunk[in_forest(chunk["latitude"].to_numpy(), chunk["longitude"].to_numpy())]
        if len(chunk):
            date = parse_dates(chunk["acq_date"])
            parts.append(pd.DataFrame({
                "cell": cell_id(chunk["latitude"], chunk["longitude"]),
                "year": date.dt.year.to_numpy(), "date": date.to_numpy(),
                "lat_box": np.floor(chunk["latitude"].to_numpy() * 2).astype(int),
                "lon_box": np.floor(chunk["longitude"].to_numpy() * 2).astype(int)}))
fires = pd.concat(parts, ignore_index=True)
fires = fires[~fires["cell"].isin(static)]
print(f"Forest detections used: {len(fires)}")
print(fires["year"].value_counts().sort_index().to_string())

# Daily counts per weather box, used by weather_check.py
fires.groupby(["lat_box", "lon_box", "date"]).size().rename("fires").reset_index().to_csv(
    "data/fire_days.csv", index=False)


# 3. Score cells: in how many years was there a fire here or next door?
def score(history):
    once = history[["cell", "year"]].drop_duplicates()
    spread = pd.concat([once.assign(cell=once["cell"] + n) for n in NEIGHBOURS])
    return spread.drop_duplicates().groupby("cell").size()


# 4. Test: learn from 2018-2024, check against 2025-2026
train = score(fires[fires["year"] <= 2024])
test = fires[fires["year"] >= 2025]

# Forest cells in India only (within reach of an India weather point)
weather = pd.read_csv(next(Path("data/weather").glob("*.csv")), usecols=["lat", "lon"])
# A weather point at 23.75 covers 23.5 to 24.0
india = set(zip(np.floor(weather["lat"] * 2).astype(int), np.floor(weather["lon"] * 2).astype(int)))
rows, cols = np.nonzero(forest)
lat = transform.f + (rows + 0.5) * transform.e
lon = transform.c + (cols + 0.5) * transform.a
boxes = pd.MultiIndex.from_arrays([np.floor(lat * 2).astype(int), np.floor(lon * 2).astype(int)])
keep = boxes.isin(india)
forest_cells = pd.Index(np.unique(cell_id(lat[keep], lon[keep])))

print("\nTEST ON 2025-2026")
for name, years in [("High", HIGH), ("High + Medium", MEDIUM), ("Any past fire", 1)]:
    chosen = train[train >= years].index
    caught = test["cell"].isin(chosen).mean() * 100
    area = forest_cells.isin(chosen).mean() * 100
    print(f"{name:14}: caught {caught:.1f}% of detections using {area:.1f}% of forest cells")

# 5. Final map from the last 7 years, the same length as the test
final = score(fires[fires["year"] >= 2020]).rename("years_with_fire").reset_index()
final["latitude"] = ((final["cell"] // KEY + 0.5) * CELL).round(3)
final["longitude"] = ((final["cell"] % KEY + 0.5) * CELL).round(3)
final["risk"] = np.select(
    [final["years_with_fire"] >= HIGH, final["years_with_fire"] >= MEDIUM],
    ["High", "Medium"], "Low")
final.to_csv("data/risk_cells.csv", index=False)
print("\nSaved data/risk_cells.csv")
print(final["risk"].value_counts().to_string())