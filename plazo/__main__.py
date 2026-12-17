import argparse, json, sys
from datetime import date
from . import parse, to_ics, PlazoError, __version__


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="plazo", description="Read the deadline from Spanish or English terms text.")
    ap.add_argument("text", nargs="*", help="text to read (default: stdin, one item per line)")
    ap.add_argument("--zone", default="Europe/Madrid", help="zone when the text names none (Europe/Madrid, Atlantic/Canary, UTC, +01:00)")
    ap.add_argument("--today", help="reference date YYYY-MM-DD for texts without a year")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--ics", metavar="SUMMARY", help="print a calendar event with this title")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else None
    items = [" ".join(a.text)] if a.text else [l for l in sys.stdin.read().splitlines() if l.strip()]
    rc = 0
    for item in items:
        try:
            d = parse(item, default_zone=a.zone, today=today)
        except PlazoError as e:
            print(f"plazo: {e}", file=sys.stderr); rc = 1; continue
        if a.ics:
            sys.stdout.write(to_ics(d, a.ics))
        elif a.json:
            print(json.dumps(d.to_dict(), ensure_ascii=False))
        else:
            flags = [n for n, v in (("time assumed", d.time_assumed), ("year assumed", d.year_assumed), ("zone assumed", d.zone_assumed)) if v]
            print(d.iso + (f"   ({', '.join(flags)})" if flags else ""))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
