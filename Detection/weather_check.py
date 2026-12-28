"""Did hot, dry, windy days have more fire detections than normal?"""
from pathlib import Path

import numpy as np
import pandas as pd


def parse_dates(text):
    iso = str(text.iloc[0])[:4].isdigit()  # 2018-04-01 or 01-04-2018
    return pd.to_datetime(text, format="%Y-%m-%d" if iso else "%d-%m-%Y")


tables = []
for path in sorted(Path("data/weather").glob("*.csv")):
    table = pd.read_csv(path)
    table["date"] = parse_dates(table["date"])
    tables.append(table)
w = pd.concat(tables).drop_duplicates(["lat", "lon", "date"])
w = w.sort_values(["lat", "lon", "date"]).reset_index(drop=True)

# Convert units
w["temp_c"] = w["temperature_2m_max"] - 273.15
dew_c = w["dewpoint_temperature_2m"] - 273.15


def vapour(t):
    return np.exp(17.625 * t / (243.04 + t))


w["humidity"] = (100 * vapour(dew_c) / vapour(w["temp_c"])).clip(0, 100)
w["wind_ms"] = np.hypot(w["u_component_of_wind_10m"], w["v_component_of_wind_10m"])

# Days in a row with less than 1 mm of rain
wet = w["total_precipitation_sum"] * 1000 >= 1
spell = wet.astype(int).groupby([w["lat"], w["lon"]]).cumsum()
w["dry_days"] = (~wet).astype(int).groupby([w["lat"], w["lon"], spell]).cumsum()

w["lat_box"] = np.floor(w["lat"] * 2).astype(int)
w["lon_box"] = np.floor(w["lon"] * 2).astype(int)
fires = pd.read_csv("data/fire_days.csv", parse_dates=["date"])
d = w.merge(fires, how="left", on=["lat_box", "lon_box", "date"])
d["fires"] = d["fires"].fillna(0)

# Fire season only, in boxes that have had fires
d = d[d["date"].dt.month <= 6]
d = d[d.groupby(["lat_box", "lon_box"])["fires"].transform("sum") > 0]

# "Normal" = the average for the same place and month
d["normal"] = d.groupby(["lat_box", "lon_box", d["date"].dt.month])["fires"].transform("mean")

checks = {
    "temp_c": [-50, 25, 30, 35, 40, 60],
    "humidity": [-1, 20, 30, 45, 60, 100],
    "wind_ms": [-1, 1, 2, 3, 4, 50],
    "dry_days": [-1, 0, 3, 10, 30, 1000],
}
print("1.0 = normal for that place and month; 1.5 = 50% more detections")
for column, edges in checks.items():
    group = d.groupby(pd.cut(d[column], edges), observed=True)
    result = pd.DataFrame({
        "times_normal": (group["fires"].sum() / group["normal"].sum()).round(2),
        "days": group.size()})
    print(f"\n{column}\n{result.to_string()}")