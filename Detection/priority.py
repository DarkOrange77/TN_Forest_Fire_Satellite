"""Give each current hotspot a priority from fire history and today's weather."""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

URL = "https://api.open-meteo.com/v1/forecast"
CACHE = Path("data/weather_now.json")
CACHE_HOURS = 6  # keeps well inside the free daily limit
CELL, KEY = 0.01, 100000
NEIGHBOURS = [dy * KEY + dx for dy in (-1, 0, 1) for dx in (-1, 0, 1)]


def fetch(points):
    """Hourly weather for the last 31 days and today, for many points."""
    answers = {}
    for start in range(0, len(points), 50):
        group = points[start:start + 50]
        response = requests.get(URL, timeout=90, params={
            "latitude": ",".join(str(p[0]) for p in group),
            "longitude": ",".join(str(p[1]) for p in group),
            "hourly": "temperature_2m,dew_point_2m,wind_speed_10m,wind_direction_10m,precipitation",
            "wind_speed_unit": "ms", "past_days": 31, "forecast_days": 1, "timezone": "GMT"})
        response.raise_for_status()
        result = response.json()
        for point, item in zip(group, result if isinstance(result, list) else [result]):
            answers[f"{point[0]},{point[1]}"] = item["hourly"]
    return answers


def vapour(t):
    return np.exp(17.625 * t / (243.04 + t))


def daily(hourly):
    """Summarise hours into days, in the same way as the ERA5 training data."""
    h = pd.DataFrame(hourly).dropna()
    angle = np.radians(h["wind_direction_10m"])
    h["u"] = -h["wind_speed_10m"] * np.sin(angle)
    h["v"] = -h["wind_speed_10m"] * np.cos(angle)
    d = h.groupby(h["time"].str[:10]).agg(
        temp=("temperature_2m", "max"), dew=("dew_point_2m", "mean"),
        u=("u", "mean"), v=("v", "mean"), rain=("precipitation", "sum"))
    d["humidity"] = (100 * vapour(d["dew"]) / vapour(d["temp"])).clip(0, 100).round()
    d["wind_ms"] = np.hypot(d["u"], d["v"]).round(1)
    d["wind_dir"] = (np.degrees(np.arctan2(-d["u"], -d["v"])) % 360).round()
    wet = d["rain"] >= 1
    d["dry_days"] = (~wet).astype(int).groupby(wet.cumsum()).cumsum()
    return d


data = pd.read_csv("data/forest_detections.csv", dtype={"confidence": str})
iy = np.floor(data["latitude"] / CELL).astype("int64")
ix = np.floor(data["longitude"] / CELL).astype("int64")
data["cell"] = iy * KEY + ix

# 1. Fire history
cells = pd.read_csv("data/risk_cells.csv").set_index("cell")["risk"]
data["history_risk"] = data["cell"].map(cells).fillna("None")

# 2. Seen again: two or more different observations within about 1 km
once = data[["cell", "source", "time_utc"]].drop_duplicates()
spread = pd.concat([once.assign(cell=once["cell"] + n) for n in NEIGHBOURS])
seen = spread.drop_duplicates(["cell", "source", "time_utc"]).groupby("cell").size()
data["observations"] = data["cell"].map(seen).fillna(1).astype(int)

# 3. Weather at the centre of each 0.5 degree box
data["point"] = [f"{np.floor(a * 2) / 2 + 0.25},{np.floor(b * 2) / 2 + 0.25}"
                 for a, b in zip(data["latitude"], data["longitude"])]
cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
now = time.time()
needed = [p for p in data["point"].unique()
          if p not in cache or now - cache[p]["saved"] > CACHE_HOURS * 3600]
if needed:
    try:
        new = fetch([tuple(map(float, p.split(","))) for p in needed])
        cache.update({p: {"saved": now, "hourly": h} for p, h in new.items()})
        CACHE.write_text(json.dumps(cache))
    except (requests.RequestException, ValueError, KeyError) as error:
        print(f"WARNING: could not update the weather ({type(error).__name__})")

days = {p: daily(cache[p]["hourly"]) for p in data["point"].unique() if p in cache}
for column in ["temp", "humidity", "wind_ms", "wind_dir", "dry_days"]:
    data[column] = [
        days[p].at[t[:10], column] if p in days and t[:10] in days[p].index else np.nan
        for p, t in zip(data["point"], data["time_utc"])]

# 4. Weather score, based on the conditions that mattered in weather_check.py
weather_columns = ["humidity", "wind_ms", "temp", "dry_days"]
data["weather_data_complete"] = data[weather_columns].notna().all(axis=1)
score = (np.select([data["humidity"] < 20, data["humidity"] < 30], [2, 1], 0)
         + (data["wind_ms"] >= 3).astype(int)
         + (data["temp"] >= 35).astype(int)
         + (data["dry_days"] > 3).astype(int))
data["weather_score"] = score
severe = score >= 2

# 5. Priority
high_risk = data["history_risk"] == "High"
medium_risk = data["history_risk"] == "Medium"
repeated = data["observations"] >= 2
urgent = high_risk & severe & repeated
high = high_risk | repeated | (medium_risk & severe)
data["priority"] = np.select(
    [urgent, high],
    ["Urgent", "High"], "Check")
data["priority_reason"] = np.select(
    [urgent,
     high_risk & repeated,
     high_risk & severe,
     high_risk,
     repeated,
     medium_risk & severe],
    ["High historical risk, severe weather, and repeat observations",
     "High historical risk and repeat observations",
     "High historical risk and severe weather; repeat observation required for Urgent",
     "High historical risk",
     "Repeat observations",
     "Medium historical risk and severe weather"],
    default="No elevated priority rule triggered")
data.loc[~data["weather_data_complete"], "priority_reason"] += "; weather data incomplete"

data.drop(columns=["cell", "point"]).to_csv("data/priority_detections.csv", index=False)
print(data["priority"].value_counts().to_string())