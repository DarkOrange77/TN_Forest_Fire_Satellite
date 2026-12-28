"""Run the whole pipeline again and again. Press Ctrl+C to stop."""
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

FETCH_EVERY = 600  # seconds between NASA downloads
PAGE_REFRESH = 600  # seconds between browser reloads
STEPS = ["download_firms.py", "read_insat.py", "forest_mask.py", "priority.py", "make_map.py"]
MAP = Path("india_fire_map.html")


def add_auto_refresh(status):
    """Make the page reload itself and remember where you zoomed."""
    script = f"""
<div style="position:fixed;top:10px;left:60px;z-index:9999;background:white;
color:black;padding:6px;font-size:13px">{status}</div>
<script>
window.addEventListener("load", function () {{
  var name = Object.keys(window).find(k => /^map_[0-9a-f]+$/.test(k));
  var map = window[name];
  var saved = sessionStorage.getItem("view");
  if (saved) {{ var v = JSON.parse(saved); map.setView(v[0], v[1], {{animate: false}}); }}
  setTimeout(function () {{
    sessionStorage.setItem("view", JSON.stringify([map.getCenter(), map.getZoom()]));
    location.reload();
  }}, {PAGE_REFRESH * 1000});
}});
</script>
"""
    with MAP.open("a", encoding="utf-8") as page:
        page.write(script)


def update():
    """Run each step, stopping at the first one that fails."""
    complete = True
    for step in STEPS:
        result = subprocess.run([sys.executable, step], capture_output=True, text=True)
        print(result.stdout, end="")
        if result.returncode != 0:
            print(f"{step} failed:\n{result.stderr}")
            return False
        if "WARNING" in result.stdout:
            complete = False  # one source is missing, but still draw the map
    return complete


refresh = subprocess.run(
    [sys.executable, "mdapi.py", "--yes"],
    capture_output=True,
    text=True,
)
print(refresh.stdout, end="")
if refresh.returncode != 0:
    print(f"mdapi.py failed:\n{refresh.stderr}")
    sys.exit(refresh.returncode)

opened = False
last_good = None
try:
    while True:
        ok = update()
        now = datetime.now().strftime("%d %b %H:%M")
        if ok:
            last_good = now
            add_auto_refresh(f"Last successful update: {now}")
        elif MAP.exists():
            add_auto_refresh(f"UPDATE PROBLEM at {now}. Last good: {last_good or 'unknown'}")
        if MAP.exists() and not opened:
            webbrowser.open(MAP.resolve().as_uri())
            opened = True
        time.sleep(FETCH_EVERY)
except KeyboardInterrupt:
    print("Stopped.")