"""Rebuild the optional state backgrounds from public elevation, road and water data.

Use python -m scripts.build_place_relief INPUT_FOLDER. This is an offline asset
build only. The website and the scheduled collectors use no GIS libraries.
"""
from argparse import ArgumentParser
from functools import lru_cache
from math import asinh, floor, pi, radians, tan
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import shapefile

from scripts.build_places_map import ROOT, STATES, boundaries, projection_frame

# Two pixels per map unit. Geographic extents match the existing 760 x 480 viewBox.
RES = 2
WIDTH, HEIGHT = 760, 480
PALETTE = [(163, 201, 180), (186, 211, 177), (216, 224, 188), (234, 228, 193),
           (223, 208, 178), (205, 188, 165), (232, 226, 214), (255, 254, 249)]
# Local color breaks (meters). Relief is relative to each state's elevation range.
BREAKS = {"CO": [960, 1450, 1950, 2390, 2730, 3080, 3500, 3990],
          "IL": [80, 135, 187, 234, 278, 350, 445, 530],
          "TX": [0, 130, 390, 700, 1150, 1520, 1960, 2400],
          "FL": [0, 12, 30, 53, 80, 112, 150, 190]}
RELIEF = {"CO": 2.4, "IL": 13, "TX": 7, "FL": 19}


def bounds(rings):
    xs, ys = zip(*(pt for line in rings for pt in line))
    return min(xs), min(ys), max(xs), max(ys)


def tile_range(state, rings):
    west, south, east, north = bounds(rings)
    z = 7 if state == "CO" else 6

    def tile(x, y):
        n = 2**z
        return floor(n * (x + 180) / 360), floor(n * (1 - asinh(tan(radians(y))) / pi) / 2)
    x0, y0 = tile(west - .04, north + .04)
    x1, y1 = tile(east + .04, south - .04)
    return z, range(x0, x1 + 1), range(y0, y1 + 1)


def inputs(states, outlines):
    """Print the public source URLs for a manual rebuild without making any requests."""
    for name in ("roads", "lakes", "lakes_north_america", "rivers_lake_centerlines", "rivers_north_america"):
        category = "cultural" if name == "roads" else "physical"
        print(f"{name}.zip  https://naturalearth.s3.amazonaws.com/10m_{category}/ne_10m_{name}.zip")
    for state in states:
        z, cols, rows = tile_range(state, outlines[state])
        for y in rows:
            for x in cols:
                print(f"{z}-{x}-{y}.tif  https://s3.amazonaws.com/elevation-tiles-prod/geotiff/{z}/{x}/{y}.tif")


def elevation(folder, state, rings, frame):
    z, cols, rows = tile_range(state, rings)
    grid = np.empty((512 * len(rows), 512 * len(cols)), dtype=np.float32)
    for j, row in enumerate(rows):
        for i, col in enumerate(cols):
            with Image.open(folder / f"{z}-{col}-{row}.tif") as dem:
                grid[j*512:j*512+512, i*512:i*512+512] = np.asarray(dem)

    # Invert the same Albers projection used for the flag locations, then
    # bilinearly sample the digital elevation model in Web Mercator.
    _, center, n, constant, scale, mid_x, mid_y = frame
    x = ((np.arange(WIDTH*RES) + .5) / RES - WIDTH/2) / scale + mid_x
    y = ((np.arange(HEIGHT*RES)[:, None] + .5) / RES - HEIGHT/2) / scale + mid_y
    lon = center + np.degrees(np.arctan2(x, y) / n)
    lat = np.arcsin((constant - (x*x + y*y) * n*n) / (2*n))
    u = ((lon + 180)/360 * 2**z - cols.start) * 512 - .5
    v = ((1 - np.arcsinh(np.tan(lat))/pi)/2 * 2**z - rows.start) * 512 - .5
    u = np.clip(u, 0, grid.shape[1]-1.01)
    v = np.clip(v, 0, grid.shape[0]-1.01)
    a, b = u.astype(int), v.astype(int)
    dx, dy = u-a, v-b
    return ((1-dy) * ((1-dx)*grid[b,a] + dx*grid[b,a+1]) +
            dy * ((1-dx)*grid[b+1,a] + dx*grid[b+1,a+1]))


def draw_relief(elev, state, scale):
    rgb = np.stack([np.interp(elev, BREAKS[state], channel) for channel in zip(*PALETTE)], axis=-1)
    south, east = np.gradient(elev, 6371000/(scale*RES))
    # Northwest light, softened on shallow slopes.
    gain = RELIEF[state]
    light = (.8 + .42*gain*(east + south)) / np.sqrt(1 + gain**2*(east**2 + south**2))
    shade = np.clip((light-.8)*.70, -.34, .16)
    rgb += shade[:, :, None] * np.array([255, 221, 162])
    return Image.fromarray(np.clip(rgb, 0, 255).astype("uint8"))


@lru_cache(None)
def source(folder, name):
    return shapefile.Reader(str(folder / (name + ".zip")), encodingErrors="replace")


def water_and_roads(chart, folder, state, rings, frame):
    draw = ImageDraw.Draw(chart)
    project, _, _, _, scale, mid_x, mid_y = frame

    def project_point(pt):
        x, y = project(*pt)
        return (round((WIDTH/2 + scale*(x-mid_x))*RES), round((HEIGHT/2 + scale*(y-mid_y))*RES))

    def features(name):
        for item in source(folder, name).iterShapeRecords(bbox=bounds(rings)):
            shape, attrs = item.shape, item.record
            for i, j in zip(shape.parts, [*shape.parts[1:], len(shape.points)]):
                yield attrs, [project_point(pt) for pt in shape.points[i:j]]

    for stream, weight in [("rivers_north_america", 2), ("rivers_lake_centerlines", 4)]:
        for f, pts in features(stream):
            if "Intermittent" not in f.featurecla and f.name:
                draw.line(pts, fill="#5da8bf" if weight == 2 else "#438eaf", width=weight, joint="curve")
    for lake in ["lakes", "lakes_north_america"]:
        for f, pts in features(lake):
            draw.polygon(pts, fill="#6db7d1", outline="#498eac", width=1)
    highways = []
    for f, pts in features("roads"):
        if f.sov_a3 != "USA":
            continue
        if f.type == "Major Highway":
            highways.append(pts)
        elif f.type == "Secondary Highway" and (f.scalerank <= 6 or
                (state == "CO" and f.name in {"24", "50", "160", "285", "550", "40", "287"})):
            draw.line(pts, fill="#fff6e2", width=3, joint="curve")
    for color, weight in [("#fff9e7", 8), ("#cc7b38", 4)]:
        for pts in highways:
            draw.line(pts, fill=color, width=weight, joint="curve")


def render(folder, state, rings, output):
    frame = projection_frame(rings, False)
    chart = draw_relief(elevation(folder, state, rings, frame), state, frame[4])
    water_and_roads(chart, folder, state, rings, frame)
    # Keep the state shape transparent around the edges. If the layer fails to
    # load the existing vector map and all interactive controls still work.
    mask = Image.new("L", chart.size, 0)
    project, _, _, _, scale, mx, my = frame
    for ring in rings:
        coords = [(round(RES*(WIDTH/2 + (x-mx)*scale)), round(RES*(HEIGHT/2 + (y-my)*scale)))
                  for x,y in (project(*p) for p in ring)]
        ImageDraw.Draw(mask).polygon(coords, fill=255)
    # Include the neighboring shoreline as orientation for Highland Park.
    if state == "IL":
        for lake in source(folder, "lakes").iterShapeRecords(bbox=bounds(rings)):
            if lake.record.name == "Lake Michigan":
                ring = lake.shape.points[:lake.shape.parts[1] if len(lake.shape.parts)>1 else None]
                points = [(round(RES*(WIDTH/2+(x-mx)*scale)), round(RES*(HEIGHT/2+(y-my)*scale)))
                          for x,y in (project(*p) for p in ring)]
                ImageDraw.Draw(mask).polygon(points, fill=255)
                ImageDraw.Draw(chart).polygon(points, fill="#91c8dc", outline="#5da4bb", width=2)
    chart.putalpha(mask)
    chart.save(output / f"{state}.webp", quality=88, method=6)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("state", choices=STATES.values(), nargs="?")
    parser.add_argument("--list-inputs", action="store_true", help="List filenames and source URLs only")
    args = parser.parse_args()
    states = [args.state] if args.state else STATES.values()
    outlines = dict(boundaries(args.folder))
    if args.list_inputs:
        inputs(states, outlines)
    else:
        output = ROOT / "research" / "terrain"
        output.mkdir(exist_ok=True)
        for key in states:
            render(args.folder, key, outlines[key], output)
