"""Tests for the data rules and the daily refresh. Usage: python3 -I -m unittest discover -s tools -p 'test_*.py'
Each test works on a temporary copy of data/, so the real files are never touched."""
import datetime, json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_data, refresh  # noqa: E402

# The real date, so the tests keep passing as the data moves on. Sweeps use the Singapore date, which can be a day
# ahead of the container's UTC clock, so expected values are taken from the data rather than assumed.
TODAY = datetime.date.today()
NEXT = TODAY + datetime.timedelta(days=1)


class Repo(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        shutil.copytree(os.path.join(REPO, "data"), os.path.join(self.dir, "data"), ignore=shutil.ignore_patterns("img"))
        os.symlink(os.path.join(REPO, "data", "img"), os.path.join(self.dir, "data", "img"))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def load(self, iso):
        return check_data.read_json(os.path.join(self.dir, "data", f"{iso}.json"))

    def save(self, iso, d):
        with open(os.path.join(self.dir, "data", f"{iso}.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)

    def problems(self):
        return check_data.check(self.dir, TODAY)


class CheckData(Repo):
    def test_real_data_passes(self):
        self.assertEqual(check_data.check(REPO, TODAY), [])

    def test_unknown_source_is_caught(self):
        d = self.load("pol"); d["snapshot"]["bluf"]["sourceIds"] = ["s99999"]; self.save("pol", d)
        self.assertTrue(any("unknown source s99999" in p for p in self.problems()))

    def test_state_media_cannot_stand_alone(self):
        d = self.load("pol"); sid = d["snapshot"]["bluf"]["sourceIds"][0]
        next(s for s in d["sources"] if s["id"] == sid)["tier"] = "state-media"
        d["snapshot"]["bluf"]["sourceIds"] = [sid]; self.save("pol", d)
        self.assertTrue(any("state media alone" in p for p in self.problems()))

    def test_confidence_label_required(self):
        d = self.load("jpn"); d["snapshot"]["bluf"]["confidence"] = "certain"; self.save("jpn", d)
        self.assertTrue(any("confidence must be" in p for p in self.problems()))

    def test_so_what_is_plain_text(self):
        d = self.load("jpn"); d["snapshot"]["so_what_saf"] = {"text": "x", "confidence": "assessed", "sourceIds": []}; self.save("jpn", d)
        self.assertTrue(any("so_what_saf: must be plain text" in p for p in self.problems()))

    def test_first_screen_is_required_short_and_sourced(self):
        d = self.load("jpn"); f = d["front"]
        d["snapshot"]["bluf"]["text"] = "word " * 36; f["next"]["line"] = 99; f["changes"].pop(); f["ahead"][0]["sourceIds"] = []; f["ahead"][1]["until"] = "April"
        self.save("jpn", d); found = self.problems()
        for want in ("snapshot.bluf: 36 words", "next.line: 99", "needs exactly 3, has 2", "ahead[0]: needs a confidence label", "ahead[1]: until 'April'"):
            self.assertTrue(any(want in p for p in found), want)
        d = self.load("pol"); del d["front"]; self.save("pol", d)
        self.assertTrue(any("pol.front: missing" in p for p in self.problems()))

    def test_budget_cards_need_a_short_figure(self):
        d = self.load("jpn"); b = d["force"]["budget"]; del b["usd"]["figure"]; b["local"]["figure"] = b["local"]["text"]; self.save("jpn", d)
        self.assertEqual(2, sum("needs a short figure" in p for p in self.problems()))

    def test_notes_do_not_describe_the_research_process(self):
        d = self.load("jpn"); d["gaps"][0]["text"] = "WebFetch was blocked in this pass."; d["snapshot"]["bluf"]["text"] += " Not verified in this pass."; self.save("jpn", d)
        self.assertEqual(2, sum("describes the research process" in p for p in self.problems()))

    def test_future_sweep_date_is_caught(self):
        d = self.load("jpn"); d["last_refresh"] = (TODAY + datetime.timedelta(days=90)).isoformat(); self.save("jpn", d)
        self.assertTrue(any("in the future" in p for p in self.problems()))

    def test_validated_needs_an_officer_and_a_date(self):
        d = self.load("pol"); d["status"] = "validated"; d["reviewed_by"] = None; self.save("pol", d)
        self.assertTrue(any("reviewed_by" in p for p in self.problems()))

    def test_stale_manifest_is_caught(self):
        d = self.load("pol"); d["name"] = "Poland (changed)"; self.save("pol", d)
        self.assertTrue(any("countries.json is out of date" in p for p in self.problems()))

    def test_leader_short_name_reaches_the_manifest_only_when_given(self):
        d = self.load("pol"); d["leadership"][0]["short_name"] = "Short"; self.save("pol", d)
        m, _ = check_data.build_manifest.build(self.dir)
        leaders = next(c for c in m["countries"] if c["iso3"] == "pol")["leaders"]
        self.assertEqual(leaders[0].get("short"), "Short")
        self.assertTrue(all("short" not in L for L in leaders[1:]))

    def test_review_flag_needs_a_section_the_app_shows(self):
        d = self.load("pol"); d["review"] = [{"part": "engage", "text": "Clear before use."}, {"part": "nowhere", "text": "Lost."}]
        self.save("pol", d)
        found = [p for p in self.problems() if "review[" in p]
        self.assertEqual(len(found), 1)
        self.assertIn("pol.review[1]", found[0])

    def test_career_steps_are_dated_and_in_order(self):
        d = self.load("pol"); L = d["leadership"][1]
        L["career"] = [{"years": "2012–2016", "start": "2012", "end": "2016", "role": "A", "kind": "command"},
                       {"years": "2010", "start": "2010", "role": "B", "kind": "staff"},
                       {"years": "2016–2019", "start": "2016-13", "end": "2019", "role": "C", "kind": "battle"}]
        L["promotions"] = [{"rank": "Colonel", "date": "2012"}, {"rank": "Major", "date": "2008"}]
        self.save("pol", d)
        found = " ".join(p for p in self.problems() if L["name"] in p)
        for bit in ("career[1]: out of time order", "career[2]: start '2016-13'", "unknown kind 'battle'", "promotions[1]: out of time order"):
            self.assertIn(bit, found)

    def test_gift_ideas_are_judgement_and_career_cites_known_sources(self):
        d = self.load("pol"); L = d["leadership"][1]
        L["careerSourceIds"] = ["nope"]
        L["gifts"] = [{"idea": "A book", "text": "He reads.", "confidence": "claimed", "sourceIds": [d["sources"][0]["id"]]}]
        self.save("pol", d)
        found = " ".join(p for p in self.problems() if L["name"] in p)
        self.assertIn("careerSourceIds: unknown source nope", found)
        self.assertIn("gifts[0]: a gift idea needs an idea and is our judgement", found)

    def test_review_sections_match_the_app(self):
        with open(os.path.join(REPO, "web", "index.html"), encoding="utf-8") as f:
            stages = f.read().split("const STAGES = [", 1)[1].split("];", 1)[0]
        self.assertEqual(set(re.findall(r"\{ id: '([a-z]+)', title:", stages)), check_data.PARTS)


SIGNAL = {"date": "2026-12", "event_date": "2026-12-03", "headline": "Test headline for the sweep.", "short": "Test signal",
          "sowhat": "Why it matters.", "url": "https://example.org/test-signal", "publisher": "Example", "tier": "press"}


class Refresh(Repo):
    def swept(self, iso):
        """A sweep date no earlier than the brief's own last_refresh: today, or the brief's date if it is a day ahead."""
        return max(self.load(iso)["last_refresh"], TODAY.isoformat())

    def test_sweep_adds_signals_and_moves_currency_only(self):
        before, day = self.load("pol"), self.swept("pol")
        problems, _ = refresh.apply(self.dir, [{"country": "pol", "swept": day, "signals": [SIGNAL]}], TODAY)
        self.assertEqual(problems, [])
        after = self.load("pol")
        self.assertEqual(after["last_refresh"], day)
        self.assertEqual((after["status"], after.get("reviewed_by"), after.get("last_reviewed")),
                         (before["status"], before.get("reviewed_by"), before.get("last_reviewed")))
        added = next(s for s in after["signals"] if s["url"] == SIGNAL["url"])
        self.assertTrue(added["auto"])
        self.assertEqual((after["front"], after["snapshot"]), (before["front"], before["snapshot"]))  # a sweep never rewrites the first screen
        dates = [refresh.when(s) for s in after["signals"]]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(len(after["signals"]), len(before["signals"]) + 1)
        m = check_data.read_json(os.path.join(self.dir, "data", "countries.json"))
        self.assertEqual(next(c for c in m["countries"] if c["iso3"] == "pol")["last_refresh"], day)

    def test_a_sweep_reports_a_first_screen_that_needs_an_officer(self):
        d = self.load("pol"); d["front"]["ahead"][0]["until"] = "2026-01-31"; d["front"]["as_of"] = "2026-01-01"
        due = refresh.front_due(d, "2026-02-15")
        self.assertEqual(len(due), 2)
        self.assertIn("has passed (2026-01-31)", due[0]); self.assertIn("written 45 days ago", due[1])

    def test_empty_sweep_still_records_the_sweep(self):
        d = self.load("jpn"); d["last_refresh"] = (TODAY - datetime.timedelta(days=3)).isoformat(); self.save("jpn", d)
        problems, _ = refresh.apply(self.dir, [{"country": "jpn", "swept": TODAY.isoformat(), "signals": []}], TODAY)
        self.assertEqual(problems, [])
        self.assertEqual(self.load("jpn")["last_refresh"], TODAY.isoformat())

    def test_a_sweep_a_day_ahead_is_accepted(self):
        problems, _ = refresh.apply(self.dir, [{"country": "jpn", "swept": NEXT.isoformat(), "signals": []}], TODAY)
        self.assertEqual(problems, [])
        self.assertEqual(self.load("jpn")["last_refresh"], NEXT.isoformat())

    def test_duplicates_are_skipped(self):
        refresh.apply(self.dir, [{"country": "pol", "swept": self.swept("pol"), "signals": [SIGNAL]}], TODAY)
        n = len(self.load("pol")["signals"])
        refresh.apply(self.dir, [{"country": "pol", "swept": self.swept("pol"), "signals": [SIGNAL]}], TODAY)
        self.assertEqual(len(self.load("pol")["signals"]), n)

    def test_malformed_sweep_writes_nothing(self):
        before = self.load("pol")
        bad = dict(SIGNAL, url="http://insecure.example.org", short="")
        problems, _ = refresh.apply(self.dir, [{"country": "pol", "swept": self.swept("pol"), "signals": [bad]}], TODAY)
        self.assertTrue(problems)
        self.assertEqual(self.load("pol"), before)

    def test_old_signals_are_archived(self):
        many = [dict(SIGNAL, url=f"https://example.org/s{i}", short=f"Signal {i}", event_date=f"2026-11-{i % 28 + 1:02d}") for i in range(refresh.MAX_SIGNALS + 5)]
        problems, _ = refresh.apply(self.dir, [{"country": "pol", "swept": self.swept("pol"), "signals": many}], TODAY)
        self.assertEqual(problems, [])
        self.assertEqual(len(self.load("pol")["signals"]), refresh.MAX_SIGNALS)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "data", "archive", "pol-signals.json")))


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class AppCurrencyLogic(unittest.TestCase):
    """The app's freshness() reads only last_refresh; validation() reads only status, reviewed_by and last_reviewed."""
    def run_js(self, expr):
        with open(os.path.join(REPO, "web", "index.html"), encoding="utf-8") as f:
            page = f.read()
        consts = re.search(r"const FRESH_DAYS = \d+, AGING_DAYS = \d+;", page).group(0)
        helpers = [re.search(rf"  const {n} = .*;\n", page).group(0) for n in ("parseISO", "daysBetween")]
        fns = [re.search(rf"  function {n}\(.*\n", page).group(0) for n in ("freshness", "validation")]
        js = consts + "".join(helpers + fns) + f"\nconsole.log(JSON.stringify({expr}));"
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)

    def test_fresh_aging_stale(self):
        self.assertEqual(self.run_js("freshness('2026-12-06', parseISO('2026-12-07'))"), {"age": 1, "level": "fresh"})
        self.assertEqual(self.run_js("freshness('2026-11-20', parseISO('2026-12-07'))")["level"], "aging")
        self.assertEqual(self.run_js("freshness('2026-10-13', parseISO('2026-12-07'))")["level"], "stale")

    def test_a_new_sweep_never_validates(self):
        self.assertEqual(self.run_js("validation({ status: 'draft', last_refresh: '2026-12-07' }, parseISO('2026-12-07'))"), {"state": "draft"})
        v = self.run_js("validation({ status: 'validated', reviewed_by: 'Officer', last_reviewed: '2026-11-01', last_refresh: '2026-12-07' }, parseISO('2026-12-07'))")
        self.assertEqual((v["state"], v["on"], v["age"]), ("validated", "2026-11-01", 36))


if __name__ == "__main__":
    unittest.main()
