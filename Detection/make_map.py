"""Show the satellite detections on an interactive map of India."""
import folium
import geopandas as gpd
import pandas as pd

COLORS = {
    "Urgent": "#d7191c",  # red
    "High": "#fd8d3c",    # orange
    "Check": "#2c7bb6",   # blue
}

data = pd.read_csv("data/priority_detections.csv", dtype={"confidence": str})
data["time_ist"] = data["time_ist"].astype(str).str[:16]

points = gpd.GeoDataFrame(
    data,
    geometry=gpd.points_from_xy(data["longitude"], data["latitude"]),
    crs="EPSG:4326",  # ordinary latitude/longitude
)

fmap = folium.Map(location=[22.5, 80], zoom_start=5, prefer_canvas=True,
                  tiles="Esri.WorldStreetMap")
folium.TileLayer(
    "Esri.WorldImagery", name="Satellite view", show=False
).add_to(fmap)

# INSAT has no confidence, frp or day/night columns; add any that are missing.
for column in ["confidence", "frp", "daynight"]:
    if column not in points:
        points[column] = None

fields = ["priority", "history_risk", "observations", "source", "time_ist",
          "latitude", "longitude", "confidence", "frp", "temp", "humidity",
          "wind_ms", "dry_days"]

# One layer per satellite; the dot colour shows the priority.
SOURCES = ["VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT", "MODIS_NRT", "INSAT3DS_FIR"]
order = {"Check": 0, "High": 1, "Urgent": 2}  # urgent dots are drawn last, on top

for source in SOURCES:
    subset = points[points["source"] == source]
    if subset.empty:
        folium.FeatureGroup(name=f"{source} (0)").add_to(fmap)
        continue
    subset = subset.sort_values("priority", key=lambda p: p.map(order))
    folium.GeoJson(
        subset[fields + ["geometry"]],
        name=f"{source} ({len(subset)})",
        marker=folium.CircleMarker(radius=4, weight=1, fill=True, fill_opacity=0.8),
        style_function=lambda f: {"color": COLORS[f["properties"]["priority"]],
                                  "fillColor": COLORS[f["properties"]["priority"]]},
        popup=folium.GeoJsonPopup(fields=fields),
    ).add_to(fmap)

insat = int((points["source"] == "INSAT3DS_FIR").sum())

title = (
    '<div style="position:fixed;bottom:25px;left:10px;z-index:9999;background:white;'
    'color:black;padding:8px;border:1px solid #777;font-size:13px">'
    "<b>Satellite thermal hotspots (not confirmed fires)</b><br>"
    f"{data['time_ist'].min()} to {data['time_ist'].max()} IST<br>Red: Urgent, orange: High, blue: Check<br>INSAT detections: {insat}</div>"
)
fmap.get_root().html.add_child(folium.Element(title))
folium.LayerControl(collapsed=False).add_to(fmap)

fmap.save("india_fire_map.html")
print(f"Saved {len(points)} detections to india_fire_map.html")