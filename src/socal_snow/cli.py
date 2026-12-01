"""Command line: build the static tables and run the hourly model."""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

from . import config, hrrr, points, zones

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def zones_path(area):
    return os.path.join(ROOT, "data", "zones", area + ".npz")


def cmd_zones(args, cfg):
    z = zones.build_zones(config.area_peaks(cfg, args.area), args.cache, cfg)
    zones.save_zones(z, zones_path(args.area))
    for slug, cells in zip(z.slugs, z.cells):
        print(f"{slug}: {int((cells > 0).sum())} of {cells.size} zones have steep terrain")


def cells_path():
    return os.path.join(ROOT, "data", "hrrr_cells.json")


def cmd_cells(args, cfg):
    http = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries)
    newest = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for back in range(2, 8):
        try:
            found = points.locate_cells(config.area_peaks(cfg, args.area), newest - timedelta(hours=back), http, cfg)
        except hrrr.NotPublished:
            continue
        points.save_cells(cells_path(), args.area, found)
        for slug, c in found.items():
            print(f"{slug}: cell {c['cell']} at {c['lat']}, {c['lon']}, ground {c['ground_m']:.0f} m")
        return
    raise OSError("no HRRR cycle from the last 8 hours is published")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="socal-snow", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("zones", help="build an area's zone tables from terrain tiles")
    p.add_argument("--area", required=True)
    p.add_argument("--cache", default=os.path.join(ROOT, "data-local", "tiles"), help="where to keep downloaded tiles")
    p.set_defaults(run=cmd_zones)
    p = sub.add_parser("cells", help="find the HRRR grid cell nearest each of an area's peaks")
    p.add_argument("--area", required=True)
    p.set_defaults(run=cmd_cells)
    args = parser.parse_args(argv)
    try:
        args.run(args, config.load_config())
    except (ValueError, OSError) as e:
        print(f"socal-snow: {e}", file=sys.stderr)
        return 1
    return 0
