"""Command line: build the static tables and run the hourly model."""
import argparse
import os
import sys

from . import config, zones

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def zones_path(area):
    return os.path.join(ROOT, "data", "zones", area + ".npz")


def cmd_zones(args, cfg):
    z = zones.build_zones(config.area_peaks(cfg, args.area), args.cache, cfg)
    zones.save_zones(z, zones_path(args.area))
    for slug, cells in zip(z.slugs, z.cells):
        print(f"{slug}: {int((cells > 0).sum())} of {cells.size} zones have steep terrain")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="socal-snow", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("zones", help="build an area's zone tables from terrain tiles")
    p.add_argument("--area", required=True)
    p.add_argument("--cache", default=os.path.join(ROOT, "data-local", "tiles"), help="where to keep downloaded tiles")
    p.set_defaults(run=cmd_zones)
    args = parser.parse_args(argv)
    try:
        args.run(args, config.load_config())
    except (ValueError, OSError) as e:
        print(f"socal-snow: {e}", file=sys.stderr)
        return 1
    return 0
