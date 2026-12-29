"""Show the satellite detections on a dark, interactive map."""
import folium
import geopandas as gpd
import pandas as pd

FIELDS = ["priority", "history_risk", "observations", "source", "time_ist", "latitude",
          "longitude", "confidence", "frp", "daynight", "temp", "humidity", "wind_ms",
          "wind_dir", "dry_days", "priority_reason", "weather_data_complete"]

PAGE = r"""
<style>
:root{--bg:rgba(16,20,26,.90);--line:rgba(255,255,255,.14);--text:#F1F5F9;--dim:#94A3B8;--accent:#38BDF8}
.leaflet-popup-content-wrapper,.leaflet-popup-tip,.leaflet-control-layers,.fm-legend,.leaflet-bar,
#status,div[style*="top:10px;left:60px"]{background:var(--bg)!important;color:var(--text)!important;
 border:1px solid var(--line)!important;
 box-shadow:0 8px 24px rgba(0,0,0,.35)!important}
.leaflet-popup-content-wrapper{border-radius:12px!important;padding:0!important}
.leaflet-popup-content{margin:14px!important;width:auto!important;min-width:272px;overflow:hidden!important}
.leaflet-container a.leaflet-popup-close-button{color:var(--dim);top:4px;right:4px}
.leaflet-container a.leaflet-popup-close-button:hover{color:#fff}
.fm{font:12px/1.35 Inter,system-ui,sans-serif;font-variant-numeric:tabular-nums}
.fm-top{display:flex;justify-content:space-between;align-items:center;margin-right:16px}
.fm-badge{padding:2px 10px;border-radius:99px;font-weight:700;color:#0B0F14}
.fm-sat{font:11px ui-monospace,Menlo,Consolas,monospace;border:1px solid var(--line);border-radius:6px;padding:2px 6px}
.fm-dim{color:var(--dim);font-size:11px;margin-top:4px}
.fm-reason{margin-top:8px;padding:8px;border-left:2px solid var(--accent);
 background:rgba(255,255,255,.05);color:#CBD5E1}
.fm-grid{display:grid;gap:6px;margin-top:8px;text-align:center}
.fm-cell{background:rgba(255,255,255,.06);border-radius:8px;padding:6px 4px;min-width:0}
.fm-cell b{display:block;font-size:14px;white-space:nowrap}
.fm-line{display:flex;justify-content:space-between;gap:10px;padding:3px 0;margin-top:2px}
.fm-label{color:var(--dim);cursor:help;text-decoration:none;border-bottom:1px dashed rgba(148,163,184,.35);
 font-size:11px}
.fm-copy{background:none;border:0;color:var(--accent);cursor:pointer;padding:0 0 0 6px}
.fm-help{display:none;margin-top:8px;padding:6px 8px;border-left:2px solid var(--accent);color:#CBD5E1}
.leaflet-control-layers{border-radius:10px!important;padding:8px 12px!important;font:12px Inter,system-ui,sans-serif}
.leaflet-control-layers input{accent-color:var(--accent)}
.leaflet-control-layers-separator{border-color:var(--line)}
.leaflet-bar{border-radius:10px!important;overflow:hidden}
.leaflet-bar a{background:transparent!important;color:var(--text)!important;border-color:var(--line)!important}
.leaflet-control-attribution{background:var(--bg)!important;color:var(--dim)!important;font-size:9px!important}
#status,div[style*="top:10px;left:60px"]{border-radius:10px!important;max-width:55vw;font:12px system-ui}
.fm-legend{position:fixed;bottom:44px;left:10px;z-index:999;border-radius:10px;padding:10px 12px;
 max-width:240px;font:12px Inter,system-ui,sans-serif}
.fm-legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px}
</style>
<div class="fm-legend"><b>Satellite heat detections</b><div class="fm-dim">__PERIOD__</div>
<div title="High fire history and risky weather."><i style="background:#FF2A4B"></i>Urgent</div>
<div title="High history, seen more than once, or medium history with risky weather."><i style="background:#FF8A00"></i>High</div>
<div title="All other forest detections. It does not mean safe."><i style="background:#FFD60A"></i>Check</div></div>
<script>
window.addEventListener("load", function () {
  var map = window[Object.keys(window).find(k => /^map_[0-9a-f]+$/.test(k))];
  var colors = {Urgent: "#FF2A4B", High: "#FF8A00", Check: "#FFD60A"};
  var names = {VIIRS_NOAA20_NRT: "VIIRS N20", VIIRS_NOAA21_NRT: "VIIRS N21",
               MODIS_NRT: "MODIS Aqua", INSAT3DS_FIR: "INSAT-3DS"};
  function has(v) { return v !== null && v !== undefined && v !== ""; }
  function label(text, help) {
    return '<span class="fm-label" tabindex="0" title="' + help + '">' + text + '</span>';
  }
  function cell(text, help, value) {
    return '<div class="fm-cell"><b>' + value + '</b>' + label(text, help) + '</div>';
  }
  function line(text, help, value) {
    return '<div class="fm-line">' + label(text, help) + '<span>' + value + '</span></div>';
  }
  function num(v, unit) { return has(v) ? v + unit : "\u2013"; }
  function card(p) {
    var where = p.latitude.toFixed(4) + ", " + p.longitude.toFixed(4);
    var reason = has(p.priority_reason) ? p.priority_reason : "Not recorded; regenerate priority data.";
    var weatherStatus = p.weather_data_complete === true || p.weather_data_complete === "True"
      ? "Complete" : p.weather_data_complete === false || p.weather_data_complete === "False"
        ? "Incomplete" : "Not recorded";
    var missing = [], extra = "";
    var conf = {l: "Low", n: "Nominal", h: "High"}[p.confidence] ||
               (has(p.confidence) ? p.confidence + " / 100" : null);
    [["Confidence", "Certainty of the hotspot detection, not the chance of a forest fire.", conf],
     ["Heat output (FRP)", "Heat given off at that moment. It is not the burnt area.",
      has(p.frp) ? p.frp + " MW" : null],
     ["Day or night", "When it was observed.", {D: "Day", N: "Night"}[p.daynight]]].forEach(function (x) {
      if (has(x[2])) extra += line(x[0], x[1], x[2]); else missing.push(x[0].toLowerCase());
    });
    // The arrow points where the wind is blowing to
    var arrow = has(p.wind_dir) ? ' <span style="display:inline-block;transform:rotate(' +
      ((p.wind_dir + 180) % 360) + 'deg)">\u2191</span>' : "";
    return '<div class="fm"><div class="fm-top"><span class="fm-badge" style="background:' +
      colors[p.priority] + '">' + p.priority + '</span><span class="fm-sat">' + names[p.source] +
      '</span></div><div class="fm-dim">Heat detection, not a confirmed fire</div>' +
      '<div class="fm-reason"><b>Priority basis:</b> ' + reason + '</div>' +
      '<div class="fm-grid" style="grid-template-columns:1fr 1fr">' +
      cell("Fire history", "Past detections here or next door. None does not mean safe.", p.history_risk) +
      cell("Observations nearby", "Separate observations within about 1 km.", p.observations) + '</div>' +
      line("Weather inputs", "Whether all required weather values are present; this does not indicate cache freshness.",
           weatherStatus) +
      line("Seen at (IST)", "Time of the satellite observation.", p.time_ist) +
      line("Coordinates", "Centre of the satellite pixel. The fire may be elsewhere in it.",
           where + '<button class="fm-copy" data-copy="' + where + '" title="Copy">\u29c9</button>') +
      extra + '<div class="fm-grid" style="grid-template-columns:1fr 1fr 1fr">' +
      cell("Max temp", "Forecast-model value for the area.", num(p.temp, "\u00b0C")) +
      cell("Humidity", "Below 30%, leaves and grass burn more easily.", num(p.humidity, "%")) +
      cell("Wind", "Stronger wind can spread fire faster. Arrow: direction it blows to.",
           num(p.wind_ms, " m/s") + arrow) + '</div>' +
      (missing.length ? '<div class="fm-dim">Not reported: ' + missing.join(", ") + '</div>' : "") +
      '<div class="fm-help"></div></div>';
  }
  // One handler for explanations (tap) and copying
  document.addEventListener("click", function (e) {
    var t = e.target, box = t.closest && t.closest(".fm");
    if (!box) return;
    var help = box.querySelector(".fm-help");
    function say(text) { help.textContent = text; help.style.display = "block"; }
    if (t.classList.contains("fm-label")) say(t.title);
    if (t.classList.contains("fm-copy")) {
      if (!navigator.clipboard) return say("Copy this: " + t.dataset.copy);
      navigator.clipboard.writeText(t.dataset.copy).then(() => say("Coordinates copied"),
        () => say("Copy this: " + t.dataset.copy));
    }
  }, true);
  var dots = [];
  function attach(layer) {
    if (layer.eachLayer) { layer.eachLayer(attach); return; }
    if (layer.feature && layer.feature.properties.priority) {
      layer.bindPopup(() => card(layer.feature.properties), {maxWidth: 340, minWidth: 300});
      dots.push(layer);
    }
  }
  map.eachLayer(attach);
  function raise() {
    ["High", "Urgent"].forEach(level => dots.forEach(d => {
      if (d.feature.properties.priority === level && map.hasLayer(d)) d.bringToFront();
    }));
  }
  raise();
  map.on("overlayadd", raise);
});
</script>
"""

data = pd.read_csv("data/priority_detections.csv", dtype={"confidence": str})
data["time_ist"] = data["time_ist"].astype(str).str[:16]
for column in FIELDS:  # INSAT lacks some columns
    if column not in data:
        data[column] = None
data["history_risk"] = data["history_risk"].fillna("None")  # pandas reads "None" as empty
points = gpd.GeoDataFrame(
    data, geometry=gpd.points_from_xy(data["longitude"], data["latitude"]), crs="EPSG:4326")

period = f"{data['time_ist'].min()} to {data['time_ist'].max()} IST" if len(data) else "No detections"
# Canvas drawing keeps panning smooth with many dots
fmap = folium.Map(location=[22.5, 80], zoom_start=5, prefer_canvas=True, tiles=None)
folium.TileLayer("Esri.WorldImagery", name="Satellite view").add_to(fmap)
folium.TileLayer("Esri.WorldStreetMap", name="Street map", show=False).add_to(fmap)

for source, label in [("VIIRS_NOAA20_NRT", "VIIRS NOAA-20"), ("VIIRS_NOAA21_NRT", "VIIRS NOAA-21"),
                      ("MODIS_NRT", "MODIS Aqua"), ("INSAT3DS_FIR", "INSAT-3DS")]:
    subset = points[points["source"] == source]
    if subset.empty:
        folium.FeatureGroup(name=f"{label} (0)").add_to(fmap)
        continue
    folium.GeoJson(
        subset[FIELDS + ["geometry"]], name=f"{label} ({len(subset)})",
        marker=folium.CircleMarker(radius=5, weight=1, fill=True, fill_opacity=0.95),
        style_function=lambda f: {"color": "#000000", "opacity": 0.65, "fillColor": {
            "Urgent": "#FF2A4B", "High": "#FF8A00"}.get(f["properties"]["priority"], "#FFD60A")},
    ).add_to(fmap)

folium.LayerControl(collapsed=False).add_to(fmap)
fmap.get_root().html.add_child(folium.Element(PAGE.replace("__PERIOD__", period)))
fmap.save("india_fire_map.html")
print(f"Saved {len(points)} detections to india_fire_map.html")