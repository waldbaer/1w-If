"""Generate the JLCPCB production files with the kicad-jlcpcb-tools (Bouni) plugin, headless.

Runs the plugin's own code (Store, Library, Fabrication) with its settings.json, in the
same order as its "Generate fabrication data" button: fill zones, Gerber, Excellon, ZIP,
CPL (with rotation corrections), BOM.
The board is only loaded, never saved; zones are filled in memory as the plugin does.

Rotation corrections come from the project file <corrections.csv> (tracked in git): it is
written into the plugin's board-local correction table, so the plugin uses exactly these
entries and ignores its global corrections.db. Parts for which the global database would
give a different correction are reported, so new packages do not slip through unnoticed.

Output into <outdir> (must be named "jlcpcb", created if missing) instead of the plugin's
fixed <board dir>/jlcpcb/:
  <outdir>/GERBER-<board>.zip, BOM-<board>.csv, CPL-<board>.csv
  <outdir>/gerber/<board>-*.gbr|drl|pdf   (the files zipped into GERBER-<board>.zip)
  <outdir>/project.db                     (plugin parts database and the correction table)

Usage: python3 jlcpcb_production.py <board.kicad_pcb> <plugin_dir> <outdir> <corrections.csv> [--force]
  --force  continue although parts share an LCSC number with different values
"""

import contextlib
import csv
import json
import logging
import os
import sqlite3
import sys
import types
from pathlib import Path

import pcbnew


def read_corrections(path):
    """Read regex,rotation,offset_x,offset_y rows; '#' lines are comments."""
    with open(path, encoding="utf-8") as f:
        lines = [line for line in f if line.strip() and not line.lstrip().startswith("#")]
    rows = []
    for row in csv.DictReader(lines):
        rows.append((row["regex"], int(row["rotation"]), (float(row["offset_x"]), float(row["offset_y"]))))
    return rows


def write_local_corrections(dbfile, rows):
    """(Re)create the plugin's board-local correction table with exactly these rows."""
    with contextlib.closing(sqlite3.connect(dbfile)) as con, con:
        con.execute("DROP TABLE IF EXISTS correction")
        con.execute("CREATE TABLE correction ('regex', 'rotation', 'offset_x', 'offset_y')")
        con.executemany(
            "INSERT INTO correction VALUES (?, ?, ?, ?)",
            [(r, str(rot), ox, oy) for r, rot, (ox, oy) in rows],
        )


def read_db_corrections(dbfile):
    """Corrections of a plugin database, in the plugin's format and order."""
    with contextlib.closing(sqlite3.connect(f"file:{dbfile}?mode=ro", uri=True)) as con:
        result = con.execute("SELECT * FROM correction ORDER BY regex ASC").fetchall()
    return [(c[0], int(c[1]), (float(c[2]), float(c[3]))) for c in result]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv[1:]
    if len(args) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    board_path, plugin_dir, outdir, corrections_csv = (os.path.abspath(a) for a in args)
    if os.path.basename(outdir) != "jlcpcb":
        # Store and Library derive the database path as <project_path>/jlcpcb/project.db
        print("outdir must be named 'jlcpcb'", file=sys.stderr)
        return 2
    Path(outdir, "gerber").mkdir(parents=True, exist_ok=True)
    local_db = os.path.join(outdir, "project.db")
    corrections = read_corrections(corrections_csv)
    write_local_corrections(local_db, corrections)

    # Load the plugin modules as a package without running its __init__, which would
    # register the GUI action plugin.
    pkg = types.ModuleType("jlcpcb_tools")
    pkg.__path__ = [plugin_dir]
    sys.modules["jlcpcb_tools"] = pkg
    sys.path.append(os.path.join(plugin_dir, "lib"))
    from jlcpcb_tools.fabrication import Fabrication
    from jlcpcb_tools.library import Library
    from jlcpcb_tools.store import Store

    class OutdirFabrication(Fabrication):
        """Fabrication writing to <outdir> instead of <board dir>/jlcpcb/."""

        def create_folders(self):
            self.outputdir = outdir
            self.gerberdir = os.path.join(outdir, "gerber")

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    class Parent:  # the attributes Store/Library/Fabrication read from the plugin window
        pass

    parent = Parent()
    with open(os.path.join(plugin_dir, "settings.json"), encoding="utf-8") as f:
        parent.settings = json.load(f)
    parent.project_path = os.path.dirname(outdir)  # -> database in <outdir>/project.db

    board = pcbnew.LoadBoard(board_path)
    parent.library = Library(parent)
    if os.path.abspath(parent.library.correctionsdb_file) != local_db:
        print(f"Plugin does not use the project corrections ({parent.library.correctionsdb_file})",
              file=sys.stderr)
        return 1
    parent.store = Store(parent, parent.project_path, board)
    fab = OutdirFabrication(parent, board)

    warnings = fab.get_part_consistency_warnings()
    if warnings:
        print("Parts share an LCSC number but have different values:\n" + warnings)
        if not force:
            print("Aborted (pass --force to continue).", file=sys.stderr)
            return 3

    if parent.settings.get("gerber", {}).get("fill_zones", True):
        # Fabrication.fill_zones() also calls pcbnew.Refresh(), which needs the GUI
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    fab.generate_geber(None)  # layer count from the board
    fab.generate_excellon()
    fab.zip_gerber_excellon()
    fab.generate_cpl()
    fab.generate_bom()

    # Applied corrections and deviations from the plugin's global defaults, matched like
    # Fabrication.fix_rotation (reference, value, then footprint name) with its own
    # matching function, for the parts that are in the CPL
    in_cpl = set()
    with open(fab.get_cpl_csv_path(), encoding="utf-8") as f:
        in_cpl = {row["Designator"] for row in csv.DictReader(f)}

    def match(fp, table):
        fab.corrections = table
        for key in (fp.GetReference(), fp.GetValue(), str(fp.GetFPID().GetLibItemName())):
            hit = fab._find_correction(str(key))  # pylint: disable=protected-access
            if hit:
                return str(key), hit[0]
        return None, 0

    global_db = parent.library.globalcorrectionsdb_file
    global_table = read_db_corrections(global_db) if os.path.isfile(global_db) else []
    applied, deviations = {}, []
    for fp in sorted(board.Footprints(), key=lambda x: x.GetReference()):
        if fp.GetReference() not in in_cpl:
            continue
        key, rot = match(fp, corrections)
        if key:
            applied.setdefault(f"{key}: {rot:+d}°", []).append(fp.GetReference())
        gkey, grot = match(fp, global_table)
        if rot != grot:
            deviations.append(f"{fp.GetReference()} ({gkey or key}): project {rot:+d}°, "
                              f"plugin default {grot:+d}°")
    print(f"Rotation corrections ({os.path.relpath(corrections_csv, os.path.dirname(board_path))}):")
    for rule, refs in sorted(applied.items()):
        print(f"  {rule} -> {', '.join(refs)}")
    if deviations:
        print("Differs from the plugin's global corrections.db (check in the JLCPCB preview "
              "if a part is new):")
        for line in deviations:
            print("  " + line)

    missing = [p for p in fab.get_artifact_paths().values() if not os.path.isfile(p)]
    if missing:
        print("Missing outputs: " + ", ".join(missing), file=sys.stderr)
        return 1
    for path in fab.get_artifact_paths().values():
        print("  " + os.path.relpath(path, os.path.dirname(board_path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
