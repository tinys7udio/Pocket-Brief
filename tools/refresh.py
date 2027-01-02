"""Apply an OSINT sweep to the country files. Usage: python3 -I tools/refresh.py SWEEP.json [SWEEP.json ...] [--repo DIR]

A sweep file covers one country: {"country": "pol", "swept": "YYYY-MM-DD", "signals": [Signal, ...]}, where
Signal = {date, headline, short, event_date?, event_end?, sowhat, url, publisher?, tier?} (see tools/REFRESH.md).
For each sweep this:
  - adds the new signals (skipping any whose url or short headline is already there), marked auto: true,
    newest first, keeping the latest MAX_SIGNALS and moving older ones to data/archive/<iso3>-signals.json;
  - sets last_refresh to the sweep date: the sweep ran, so currency is fresh even when nothing new was found.
    It never touches status, reviewed_by or last_reviewed: only an officer validates;
  - lists anything on the brief's first screen that is out of date, for an officer (it never rewrites `front`);
  - rebuilds data/countries.json and runs tools/check_data.py. Nothing is written if a sweep is malformed."""
import datetime, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_manifest, check_data  # noqa: E402

MAX_SIGNALS = 40
FRONT_DAYS = 30  # after this the first screen's "What changed" is old news
ORDER = ("date", "headline", "short", "event_date", "event_end", "sowhat", "url", "publisher", "tier", "auto")


def when(s):
    return s.get("event_date") or s.get("date") or ""


def validate(sweep, existing_isos, today):
    p, iso = [], sweep.get("country")
    if iso not in existing_isos:
        return [f"sweep country {iso!r} has no data/{iso}.json"]
    if not check_data.is_date(sweep.get("swept")):
        p.append(f"{iso}: swept {sweep.get('swept')!r} is not a YYYY-MM-DD date")
    elif datetime.date.fromisoformat(sweep["swept"]) > today + datetime.timedelta(days=1):
        p.append(f"{iso}: swept date {sweep['swept']} is in the future")
    for i, g in enumerate(sweep.get("signals", [])):
        at = f"{iso} signal {i + 1}"
        for k in ("date", "headline", "short", "sowhat", "url"):
            if not str(g.get(k) or "").strip():
                p.append(f"{at}: missing {k}")
        if g.get("date") and not check_data.is_date(g["date"], check_data.MONTH):
            p.append(f"{at}: date {g['date']!r} is not YYYY-MM")
        if len(str(g.get("short", ""))) > check_data.SHORT_MAX:
            p.append(f"{at}: short headline longer than {check_data.SHORT_MAX} characters")
        for k in ("event_date", "event_end"):
            if g.get(k) and not check_data.is_date(g[k]):
                p.append(f"{at}: {k} {g[k]!r} is not YYYY-MM-DD")
        if not str(g.get("url", "")).startswith("https://"):
            p.append(f"{at}: url must start with https://")
        if g.get("tier") == "state-media":
            p.append(f"{at}: state media cannot be a signal's only source")
        if g.get("tier") and g["tier"] not in check_data.TIERS:
            p.append(f"{at}: unknown tier {g['tier']!r}")
    return p


def front_due(d, day):
    """What on the first screen an officer should look at: coming events now past, and a screen written long ago."""
    f, iso = d["front"], d["iso3"]
    due = [f"{iso}: FOR OFFICER REVIEW, first screen: '{a['text']}' has passed ({a['until']})" for a in f["ahead"] if a["until"] < day]
    age = (datetime.date.fromisoformat(day) - datetime.date.fromisoformat(f["as_of"])).days
    return due + ([f"{iso}: FOR OFFICER REVIEW, first screen: written {age} days ago"] if age > FRONT_DAYS else [])


def apply(repo, sweeps, today=None):
    today = today or datetime.date.today()
    isos = {os.path.basename(f)[:-5] for f in os.listdir(os.path.join(repo, "data")) if len(f) == 8 and f.endswith(".json") and f[:3].isalpha()}
    problems = [x for s in sweeps for x in validate(s, isos, today)]
    if problems:
        return problems, []
    report = []
    for sw in sweeps:
        iso, path = sw["country"], os.path.join(repo, "data", f"{sw['country']}.json")
        d = check_data.read_json(path)
        have_url = {s.get("url") for s in d.get("signals", [])}
        have_short = {str(s.get("short", "")).lower() for s in d.get("signals", [])}
        added = []
        for g in sw.get("signals", []):
            if g["url"] in have_url or g["short"].lower() in have_short:
                continue
            row = {k: g[k].strip() if isinstance(g.get(k), str) else g.get(k) for k in ORDER if g.get(k) not in (None, "")}
            row["auto"] = True
            added.append(row)
            have_url.add(g["url"]); have_short.add(g["short"].lower())
        signals = sorted(added + d.get("signals", []), key=when, reverse=True)
        kept, old = signals[:MAX_SIGNALS], signals[MAX_SIGNALS:]
        if old:
            ap = os.path.join(repo, "data", "archive", f"{iso}-signals.json")
            os.makedirs(os.path.dirname(ap), exist_ok=True)
            arch = check_data.read_json(ap) if os.path.exists(ap) else []
            with open(ap, "w", encoding="utf-8") as f:
                json.dump(sorted(arch + old, key=when, reverse=True), f, ensure_ascii=False, indent=2)
                f.write("\n")
        d["signals"] = kept
        d["last_refresh"] = max(d.get("last_refresh") or "", sw["swept"])
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
            f.write("\n")
        report.append(f"{iso}: {len(added)} new signal(s), {len(old)} archived, last_refresh {d['last_refresh']}")
        report += front_due(d, sw["swept"])
    report += build_manifest.write(repo)
    return check_data.check(repo, today), report


if __name__ == "__main__":
    args, repo = sys.argv[1:], "."
    if "--repo" in args:
        i = args.index("--repo"); repo = args[i + 1]; del args[i:i + 2]
    if not args:
        sys.exit(__doc__)
    problems, report = apply(repo, [check_data.read_json(a) for a in args])
    print("\n".join(report))
    for x in problems:
        print("PROBLEM", x)
    sys.exit(1 if problems else 0)
