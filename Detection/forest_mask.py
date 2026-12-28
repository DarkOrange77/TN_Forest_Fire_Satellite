"""Keep only the hotspots that fall on or next to forest in india_forest.tif."""
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window

# MODIS MCD12Q1 LC_Type1 codes: 1-5 are forests, 8 is woody savanna.
FOREST_CLASSES = [1, 2, 3, 4, 5, 8]
# How many pixels around each hotspot to search. INSAT pixels are much bigger.
NEIGHBOURS = 1
INSAT_NEIGHBOURS = 4  # about 2 km with a 500 m forest file

data = pd.read_csv("data/firms_detections.csv", dtype={"confidence": str})
insat = pd.read_csv("data/insat_detections.csv")
if len(insat):
    data = pd.concat([data, insat], ignore_index=True)

with rasterio.open("india_forest.tif") as tif:
    band = tif.read(1)
    values = set(np.unique(band).tolist())
    print("Bands:", tif.count, "| CRS:", tif.crs, "| pixel size:", tif.res)
    print("Values in band 1:", sorted(values)[:30])

    if values <= {0, 1}:
        forest = band == 1  # the file is already a forest / not-forest mask
    elif tif.count != 3 and values <= set(range(18)) | {255}:
        forest = np.isin(band, FOREST_CLASSES)  # land cover class codes
    else:
        raise SystemExit("Unexpected values. Send me the two lines printed above.")

    points = gpd.GeoSeries(
        gpd.points_from_xy(data["longitude"], data["latitude"]), crs="EPSG:4326"
    ).to_crs(tif.crs)

    flags, inside = [], 0
    for point, source in zip(points, data["source"]):
        reach = INSAT_NEIGHBOURS if source == "INSAT3DS_FIR" else NEIGHBOURS
        size = 2 * reach + 1
        row, col = tif.index(point.x, point.y)
        if 0 <= row < tif.height and 0 <= col < tif.width:
            inside += 1
            window = Window(col - reach, row - reach, size, size)
            window = window.intersection(Window(0, 0, tif.width, tif.height))
            flags.append(bool(forest[window.toslices()].any()))
        else:
            flags.append(False)

data["near_forest"] = flags
data[data["near_forest"]].to_csv("data/forest_detections.csv", index=False)
print(f"{len(data)} hotspots, {inside} inside the raster area, {sum(flags)} near forest")