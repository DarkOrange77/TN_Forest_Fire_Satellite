"""Log new detections and turn the map into a website with a status banner."""
import os
import time
from pathlib import Path

import pandas as pd

# 1. Keep one file per day of detections, as first seen
new = pd.read_csv("data/priority_detections.csv", dtype={"confidence": str})
folder = Path("data/log")
folder.mkdir(parents=True, exist_ok=True)
keys = ["source", "latitude", "longitude", "time_utc"]
for day, rows in new.groupby(new["time_utc"].astype(str).str[:10]):
    path = folder / f"{day}.csv"
    old = pd.read_csv(path, dtype={"confidence": str}) if path.exists() else rows.iloc[0:0]
    both = pd.concat([old, rows]) if len(old) else rows
    both = both.drop_duplicates(subset=keys, keep="first")
    if len(both) > len(old):
        both.to_csv(path, index=False)

# 2. Note anything that did not update
log = Path("run.log").read_text() if Path("run.log").exists() else ""
problems = []
if "WARNING" in log or "FAILED" in log:
    problems.append("some data could not be updated")
if os.getenv("INSAT_OK") != "success":
    problems.append("INSAT download failed")

# 3. Add the banner. The browser checks the age, so a stopped schedule shows too.
banner = """
<div id="status" style="position:fixed;top:10px;left:60px;z-index:9999;
background:white;color:black;padding:6px;font-size:13px"></div>
<script>
(function () {
  var built = BUILT, note = "NOTE";
  function show() {
    var minutes = Math.round((Date.now() - built) / 60000);
    var box = document.getElementById("status");
    box.textContent = (minutes > 90 ? "DATA MAY BE OUT OF DATE. " : "") +
      "Map built " + new Date(built).toLocaleString() + (note ? ". Warning: " + note : "");
    if (minutes > 90 || note) { box.style.background = "#ffd6d6"; }
  }
  show();
  setTimeout(function () { location.reload(); }, 600000);
})();
</script>
"""
banner = banner.replace("BUILT", str(int(time.time() * 1000))).replace("NOTE", "; ".join(problems))
Path("site").mkdir(exist_ok=True)
page = Path("india_fire_map.html").read_text(encoding="utf-8")
Path("site/index.html").write_text(page + banner, encoding="utf-8")
print("Website ready.", "; ".join(problems))
