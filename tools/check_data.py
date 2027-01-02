"""Check the data files before they go live. Usage: python3 -I tools/check_data.py [REPO_DIR]
Exits 1 and lists every problem if any file breaks the COMPASS rules the app depends on:
every claim cites known sources and carries a confidence label, state media never stands alone,
currency (last_refresh) and validation (status, last_reviewed) are well formed and kept apart,
the first screen is short and sourced, signals carry a source link and a short headline, photos exist and carry a licence, officer-review
flags name a section the app shows, and data/countries.json matches the country files."""
import datetime, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_manifest  # noqa: E402

TIERS = {"official", "reference", "press", "state-media", "think-tank", "academic"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTH = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")
WHEN = re.compile(r"^\d{4}(-(0[1-9]|1[0-2]))?$")  # career and promotion dates: a year, or a year and month
KINDS = {"command", "staff", "education", "overseas", "political", "other"}
SHORT_MAX = 48
FRONT_WORDS = {"bluf": 35, "so": 32, "do": 22}  # the first screen is read in a minute, standing up
FRONT_LINE = 130  # characters for one change or one coming event
FIGURE_MAX = 30  # a budget card shows its figure large; the detail belongs in the claim's text
# How the research was done is not the reader's business: notes say what is unconfirmed and what to check.
WORKING = re.compile(r"\b(WebFetch|this (?:research )?pass|(?:next|later|further) pass|this session|(?:build|research) environment"
                     r"|search budget|search extracts?|supplier_mix|hq_geo|name_fix)\b", re.I)
# The section ids the app renders (web/index.html STAGES); a review flag on any other id would never be seen.
PARTS = {"bluf", "now", "talk", "frame", "facts", "signals", "force", "doctrine", "capabilities", "leaders", "ties", "scholars",
         "budget", "manpower", "conops", "relations", "learn", "engage", "units", "venues", "trade"}


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def is_date(s, pattern=DATE):
    if not isinstance(s, str) or not pattern.match(s):
        return False
    p = [int(x) for x in s.split("-")]
    try:
        datetime.date(p[0], p[1], p[2] if len(p) > 2 else 1)
        return True
    except ValueError:
        return False


def walk_claims(node, path, out):
    """Yield (path, claim) for every dict shaped like a Claim (text + confidence + sourceIds)."""
    if isinstance(node, dict):
        if "confidence" in node and "sourceIds" in node:
            out.append((path, node))
        for k, v in node.items():
            walk_claims(v, f"{path}.{k}", out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk_claims(v, f"{path}[{i}]", out)
    return out


def career_problems(iso, L, src, flagged):
    """Career steps and promotions are dated (YYYY or YYYY-MM), in time order, and rest on known, not only state, sources."""
    p, at = [], f"{iso}: {L.get('name')}"
    prev = ""
    for i, c in enumerate(L.get("career", [])):
        for k in ("start", "end"):
            if k in c and not WHEN.match(str(c[k])):
                p.append(f"{at} career[{i}]: {k} {c[k]!r} is not YYYY or YYYY-MM")
        if c.get("kind") and c["kind"] not in KINDS:
            p.append(f"{at} career[{i}]: unknown kind {c['kind']!r}")
        s = str(c.get("start", ""))
        if WHEN.match(s):
            if s < prev[:len(s)]:
                p.append(f"{at} career[{i}]: out of time order")
            if WHEN.match(str(c.get("end", ""))) and c["end"][:4] < s[:4]:
                p.append(f"{at} career[{i}]: ends before it starts")
            prev = s
    prev = ""
    for i, r in enumerate(L.get("promotions", [])):
        if not r.get("rank") or not WHEN.match(str(r.get("date", ""))):
            p.append(f"{at} promotions[{i}]: needs a rank and a YYYY or YYYY-MM date")
        elif r["date"] < prev[:len(r["date"])]:
            p.append(f"{at} promotions[{i}]: out of time order")
        else:
            prev = r["date"]
    ids = L.get("careerSourceIds") or []
    unknown = [x for x in ids if x not in src]
    if unknown:
        p.append(f"{at} careerSourceIds: unknown source {', '.join(unknown)}")
    elif ids and all(flagged(src[x]) for x in ids):
        p.append(f"{at} career rests on state media alone")
    for i, g in enumerate(L.get("gifts", [])):
        if not g.get("idea") or g.get("confidence") != "assessed":
            p.append(f"{at} gifts[{i}]: a gift idea needs an idea and is our judgement (assessed)")
    return p


def front_problems(iso, d):
    """The brief's first screen: short, complete, and every line sourced. Its bottom line and so-what live in snapshot."""
    p, f, snap, at = [], d.get("front"), d.get("snapshot") or {}, f"{iso}.front"
    if not isinstance(f, dict):
        return [f"{at}: missing; every brief opens on its first screen (see schema)"]
    nxt = f.get("next") or {}
    for k, where, text in (("bluf", f"{iso}.snapshot.bluf", (snap.get("bluf") or {}).get("text")), ("so", f"{iso}.snapshot.so_what_saf", snap.get("so_what_saf")), ("do", f"{at}.next.do", nxt.get("do"))):
        n = len(str(text or "").split())
        if not 0 < n <= FRONT_WORDS[k]:
            p.append(f"{where}: {n} words; the first screen needs 1 to {FRONT_WORDS[k]}")
    if not is_date(f.get("as_of")):
        p.append(f"{at}.as_of: {f.get('as_of')!r} is not a YYYY-MM-DD date")
    for k in ("why", "who"):
        if not str(nxt.get(k) or "").strip():
            p.append(f"{at}.next: missing {k}")
    lines = (d.get("engagement") or {}).get("lines") or []
    if type(nxt.get("line")) is not int or not 0 <= nxt["line"] < len(lines):
        p.append(f"{at}.next.line: {nxt.get('line')!r} is not one of the {len(lines)} lines of effort")
    changes, ahead = f.get("changes") or [], f.get("ahead") or []
    if len(changes) != 3:
        p.append(f"{at}.changes: needs exactly 3, has {len(changes)}")
    if not 1 <= len(ahead) <= 4:
        p.append(f"{at}.ahead: needs 1 to 4, has {len(ahead)}")
    for name, rows, when, need in (("changes", changes, "date", ("so",)), ("ahead", ahead, "until", ("when",))):
        for i, c in enumerate(rows):
            if not is_date(c.get(when)):
                p.append(f"{at}.{name}[{i}]: {when} {c.get(when)!r} is not a YYYY-MM-DD date")
            if "confidence" not in c or not c.get("sourceIds"):
                p.append(f"{at}.{name}[{i}]: needs a confidence label and at least one source")
            if not 0 < len(str(c.get("text") or "")) <= FRONT_LINE:
                p.append(f"{at}.{name}[{i}]: text must be 1 to {FRONT_LINE} characters")
            p += [f"{at}.{name}[{i}]: missing {k}" for k in need if not str(c.get(k) or "").strip()]
    return p


def check_country(repo, f, today):
    p, name = [], os.path.basename(f)
    try:
        d = read_json(f)
    except ValueError as e:
        return [f"{name}: not valid JSON ({e})"]
    iso = name[:-5]
    if d.get("iso3") != iso:
        p.append(f"{name}: iso3 is {d.get('iso3')!r}, expected {iso!r}")
    for k in ("name", "status", "last_refresh", "sources", "snapshot", "signals"):
        if k not in d:
            p.append(f"{name}: missing {k}")
    # Currency and validation stay separate: last_refresh is the sweep date, last_reviewed the officer's sign-off.
    if not is_date(d.get("last_refresh")):
        p.append(f"{name}: last_refresh {d.get('last_refresh')!r} is not a YYYY-MM-DD date")
    elif datetime.date.fromisoformat(d["last_refresh"]) > today + datetime.timedelta(days=1):
        p.append(f"{name}: last_refresh {d['last_refresh']} is in the future")
    if d.get("status") not in ("draft", "validated"):
        p.append(f"{name}: status must be draft or validated, not {d.get('status')!r}")
    if d.get("status") == "validated" and not (d.get("reviewed_by") and is_date(d.get("last_reviewed"))):
        p.append(f"{name}: validated briefs need reviewed_by and a last_reviewed date")
    if d.get("last_reviewed") is not None and not is_date(d.get("last_reviewed")):
        p.append(f"{name}: last_reviewed {d.get('last_reviewed')!r} is not a YYYY-MM-DD date")

    src = {}
    for s in d.get("sources", []):
        if s.get("id") in src:
            p.append(f"{name}: duplicate source id {s.get('id')}")
        src[s.get("id")] = s
        if not str(s.get("url", "")).startswith(("http://", "https://")):
            p.append(f"{name}: source {s.get('id')} has no web address")
        if s.get("tier") not in TIERS:
            p.append(f"{name}: source {s.get('id')} has unknown tier {s.get('tier')!r}")
    flagged = lambda s: s.get("flagged") or s.get("tier") == "state-media"
    for path, c in walk_claims(d, iso, []):
        if c["confidence"] not in ("claimed", "assessed"):
            p.append(f"{path}: confidence must be claimed or assessed")
        ids = c.get("sourceIds") or []
        unknown = [i for i in ids if i not in src]
        if unknown:
            p.append(f"{path}: unknown source {', '.join(unknown)}")
        known = [src[i] for i in ids if i in src]
        if known and all(flagged(s) for s in known):
            p.append(f"{path}: rests on state media alone")
        if WORKING.search(str(c.get("text", ""))):
            p.append(f"{path}: describes the research process ({WORKING.search(c['text']).group(0)!r}); say what is unconfirmed instead")
        if c["confidence"] == "claimed" and not ids:
            p.append(f"{path}: a claimed fact needs at least one source")

    if not isinstance((d.get("snapshot") or {}).get("so_what_saf"), str):
        p.append(f"{iso}.snapshot.so_what_saf: must be plain text, or the brief shows [object Object]")
    p += front_problems(iso, d)
    budget = (d.get("force") or {}).get("budget") or {}
    for k in ("pct_gdp", "local", "usd"):
        if k in budget and not 0 < len(str(budget[k].get("figure") or "")) <= FIGURE_MAX:
            p.append(f"{iso}.force.budget.{k}: needs a short figure for its card (at most {FIGURE_MAX} characters)")
    for k in ("gaps", "review"):
        for i, g in enumerate(d.get(k) or []):
            m = WORKING.search(str(g.get("text", "")))
            if m:
                p.append(f"{iso}.{k}[{i}]: describes the research process ({m.group(0)!r}); say what is unconfirmed instead")

    urls = set()
    for i, g in enumerate(d.get("signals", [])):
        at = f"{iso}.signals[{i}]"
        for k in ("date", "headline", "sowhat", "url"):
            if not g.get(k):
                p.append(f"{at}: missing {k}")
        if g.get("date") and not is_date(g["date"], MONTH):
            p.append(f"{at}: date {g['date']!r} is not YYYY-MM")
        if not g.get("short"):
            p.append(f"{at}: missing the short headline Pulse shows")
        elif len(g["short"]) > SHORT_MAX:
            p.append(f"{at}: short headline is {len(g['short'])} characters (at most {SHORT_MAX})")
        for k in ("event_date", "event_end"):
            if k in g and not is_date(g[k]):
                p.append(f"{at}: {k} {g[k]!r} is not a YYYY-MM-DD date")
        if is_date(g.get("event_date")) and is_date(g.get("event_end")) and g["event_end"] < g["event_date"]:
            p.append(f"{at}: event_end is before event_date")
        if g.get("url") and not str(g["url"]).startswith("https://"):
            p.append(f"{at}: url must be https")
        if g.get("tier") == "state-media":
            p.append(f"{at}: a signal cannot rest on state media alone")
        if g.get("url") in urls:
            p.append(f"{at}: duplicate url {g['url']}")
        urls.add(g.get("url"))

    keys = set()
    for ph in d.get("photos", []):
        keys.add(ph.get("key"))
        if not ph.get("src") or not os.path.exists(os.path.join(repo, "data", ph["src"])):
            p.append(f"{name}: photo {ph.get('key')} file {ph.get('src')!r} is missing")
        if not ph.get("license"):
            p.append(f"{name}: photo {ph.get('key')} has no licence")
    if d.get("hero_photo") and d["hero_photo"] not in keys:
        p.append(f"{name}: hero_photo {d['hero_photo']!r} is not in photos")
    for L in d.get("leadership", []):
        if L.get("photo") and L["photo"] not in keys:
            p.append(f"{name}: {L.get('name')}'s photo {L['photo']!r} is not in photos")
        p += career_problems(iso, L, src, flagged)
    if d.get("geo") and not os.path.exists(os.path.join(repo, "data", d["geo"])):
        p.append(f"{name}: map file {d['geo']} is missing")
    for i, r in enumerate(d.get("review", [])):
        if not isinstance(r, dict) or r.get("part") not in PARTS or not str(r.get("text") or "").strip():
            p.append(f"{iso}.review[{i}]: an officer-review flag needs a known section id and text")
    return p


def check(repo, today=None):
    today = today or datetime.date.today()
    files = sorted(glob.glob(f"{repo}/data/[a-z][a-z][a-z].json"))
    problems = [] if files else ["no country files in data/"]
    for f in files:
        problems += check_country(repo, f, today)
    try:
        current = read_json(f"{repo}/data/countries.json")
        built, _ = build_manifest.build(repo)
        if current != built:
            problems.append("data/countries.json is out of date: run python3 -I tools/build_manifest.py .")
    except (OSError, ValueError, KeyError, AssertionError) as e:
        problems.append(f"data/countries.json could not be checked ({e})")
    try:
        w = read_json(f"{repo}/data/geo/world.json")
        if "world" not in w.get("maps", {}):
            problems.append("data/geo/world.json has no world map")
    except (OSError, ValueError) as e:
        problems.append(f"data/geo/world.json could not be read ({e})")
    return problems


if __name__ == "__main__":
    repo = sys.argv[1] if len(sys.argv) > 1 else "."
    found = check(repo)
    for x in found:
        print("PROBLEM", x)
    print(f"{len(found)} problem(s)" if found else "Data check passed.")
    sys.exit(1 if found else 0)
