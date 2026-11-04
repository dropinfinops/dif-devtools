"""
The promises behind the numbers: money sums, cost lands on the block that owns it, and estimates stay labelled.

    python3 -m unittest discover -s tests
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import dif_devtools  # noqa: E402
from dif_devtools import blocks, config, decisions, display, report  # noqa: E402

MONTHS = [f"2025-{m:02d}" for m in range(10, 13)] + [f"2026-{m:02d}" for m in range(1, 11)]


def _series(name, value):
    values = [value] * len(MONTHS)
    return {"name": name, "values": values, "effective": values}


def document(partial=True, as_of="2026-10-09"):
    names = ["AmazonEC2", "AmazonS3", "awskms", "AmazonRDS", "AWSLambda", "AmazonSNS", "AmazonSQS"]
    services = [_series(n, 1.0 + i) for i, n in enumerate(names)]
    total = [sum(s["values"][i] for s in services) for i in range(len(MONTHS))]
    return {
        "as_of": as_of, "source": {"currency": "USD", "providers": ["AWS"]},
        "facts": {
            "trends": {"months": MONTHS, "partial_month": MONTHS[-1] if partial else None, "total": total, "total_effective": total,
                       "by": {"service": services, "cloud": [{"name": "AWS", "values": total, "effective": total}],
                              "account": [{"name": "dev", "values": total, "effective": total}]},
                       "tags": {"Team": {"tagged_share_pct": 50.0, "series": [_series("payments", 10.0), _series("(no tag)", total[0] - 10.0)]}}},
            "account_summary": {"daily_trend": [{"date": "2026-10-01", "cost": 1.0}, {"date": "2026-10-02", "cost": 2.0}]},
            "month_movement": {"change": 5.0, "total_before": 10.0, "total_now": 15.0, "window": {"current_from": "2026-10-01"},
                               "services": [{"service": "AmazonEC2", "cost_now": 10.0, "cost_before": 5.0, "change": 5.0, "usage_types": [{"kind": "more usage"}]}]} if partial else {"services": []},
            "forecast": {"month_to_date_actual": 15.0, "days_elapsed_this_month": 9, "projected_calendar_month_end": 50.0, "confidence": "medium", "projected_next_30d": 40.0},
            "findings": [],
        },
    }


def spec(*sections):
    return {"title": "Test", "sections": list(sections)}


def closed():
    """A closed October: every service steady, so nothing moved."""
    return document(partial=False, as_of="2026-10-31")


def charts_in(page):
    found = re.search(r'<script type="application/json" id="dif-charts">(.*?)</script>', page)
    return json.loads(found.group(1))["charts"]


def quiet(page):
    return re.findall(r'<details class="quiet" id="([^"]+)"', page)


def cards(page):
    return re.findall(r'<section class="card" id="([^"]+)"', page)


def steady(name, value, last=None):
    values = [value] * len(MONTHS)
    if last is not None:
        values[-1] = last
    return {"name": name, "values": values, "effective": values}


TEAMS = {"series": [steady("web", 10.0), steady("platform", 18.0)]}


class Report(unittest.TestCase):
    def test_a_page_is_one_portable_file(self):
        page = report.render(document(), spec({"type": "summary"}, {"type": "history"}, {"type": "trend", "by": "service"}))
        self.assertNotIn("<script src", page)
        self.assertNotIn("<link", page)
        self.assertEqual([u for u in re.findall(r'https?://[^"\')\s]+', page) if "w3.org" not in u], [])
        self.assertIn("window.DIF=", page)

    def test_every_chart_gets_its_numbers_from_code(self):
        page = report.render(document(), spec({"type": "history"}, {"type": "trend", "by": "service"}))
        history, service = [c["cfg"] for c in charts_in(page) if c["kind"] == "bars"]
        self.assertEqual(history["series"][0]["values"], document()["facts"]["trends"]["total"][-13:])
        self.assertEqual(len(service["series"]), 6)

    def test_folding_keeps_every_month_summing_to_the_bill(self):
        ctx = report.Context(document())
        folded = report._fold(ctx, ctx.trends["by"]["service"], 5)
        self.assertEqual(len(folded), 6)
        self.assertEqual(folded[-1]["kind"], "other")
        for i, total in enumerate(ctx.totals):
            self.assertAlmostEqual(sum(s["values"][i] for s in folded), total, places=3)

    def test_credits_reach_the_chart_as_they_are(self):
        doc = closed()
        doc["facts"]["trends"]["by"]["service"].append(steady("AWSSupport", -2.0))
        page = report.render(doc, spec({"type": "trend", "by": "service", "top": 8}))
        self.assertIn(-2.0, [v for s in charts_in(page)[0]["cfg"]["series"] for v in s["values"]])

    def test_only_twelve_full_months_plus_the_one_in_progress(self):
        ctx = report.Context(document())
        self.assertEqual(len(ctx.months), 13)
        self.assertEqual(ctx.months[ctx.last_full], "2026-09")
        done = report.Context(closed())
        self.assertEqual(len(done.months), 12)
        self.assertEqual(done.months[done.last_full], "2026-10")

    def test_a_month_in_progress_is_drawn_lighter_and_isnt_the_focus(self):
        cfg = charts_in(report.render(document(), spec({"type": "trend", "by": "cloud"})))[0]["cfg"]
        self.assertEqual((cfg["partial"], cfg["focus"]), (12, 11))
        cfg = charts_in(report.render(closed(), spec({"type": "trend", "by": "cloud"})))[0]["cfg"]
        self.assertEqual((cfg["partial"], cfg["focus"]), (None, 11))

    def test_the_month_in_progress_is_the_monthly_bar_in_focus(self):
        page = report.render(document(), spec({"type": "history"}, {"type": "runrate"}))
        history, rate = [c["cfg"] for c in charts_in(page)]
        self.assertEqual((history["focus"], history["partial"]), (12, 12))
        self.assertIn(12, history["caps"])
        self.assertEqual(rate["focus"], 12)
        self.assertIn("Oct so far <b>$28.00</b>.", page)
        done = charts_in(report.render(closed(), spec({"type": "history"})))[0]["cfg"]
        self.assertEqual((done["focus"], done["partial"]), (11, None))

    def test_the_page_opens_with_one_figure_its_change_and_a_sentence(self):
        page = report.render(closed(), spec({"type": "summary"}, {"type": "movers"}))
        self.assertLess(page.index('class="digest"'), page.index('class="fig-xl"'))
        self.assertIn("October 2026 · last full month", page)
        self.assertIn("flat on Sep", page)
        self.assertIn("October closed flat.", page)
        self.assertNotIn("0 days in", page)

    def test_a_month_in_progress_compares_the_same_days(self):
        page = report.render(document(), spec({"type": "summary"}))
        self.assertIn("9 days in", page)
        self.assertIn("on the same days in Sep", page)

    def test_no_zeros_as_content(self):
        doc = closed()
        doc["facts"]["forecast"] = {}
        page = report.render(doc, spec({"type": "summary"}, {"type": "decisions"}))
        self.assertNotIn("Next 30 days", page)
        self.assertNotIn('<span class="q-v">$0.00', page)
        self.assertIn("None recorded yet", page)

    def test_a_daily_level_that_holds_is_said_once(self):
        doc = closed()
        doc["facts"]["account_summary"]["daily_trend"] = [{"date": f"2026-10-{d:02d}", "cost": 0.7 if d < 10 else 0.0134} for d in range(1, 32)]
        page = report.render(doc, spec({"type": "summary"}, {"type": "daily"}))
        self.assertIn("Daily spend fell to $0.01 a day from Oct 10 and has held there.", page)
        self.assertIn("From <b>Oct 10</b>, spend held at <b>$0.01</b> a day.", page)

    def test_monthly_charges_dont_break_a_daily_level(self):
        doc = closed()
        doc["as_of"] = "2026-11-02"
        days = [(f"2026-10-{d:02d}", 0.7 if d < 10 else 0.0134) for d in range(4, 32)] + [("2026-11-01", 0.584), ("2026-11-02", 0.0139)]
        doc["facts"]["account_summary"]["daily_trend"] = [{"date": d, "cost": c} for d, c in days]
        doc["facts"]["monthly_charges"] = [{"service": "AmazonRoute53", "day_of_month": 1, "last_amount": 0.5}]
        page = report.render(doc, spec({"type": "daily"}))
        self.assertIn("From <b>Oct 10</b>, spend held at <b>$0.01</b> a day, apart from monthly charges on Nov 1 ($0.58).", page)
        del doc["facts"]["monthly_charges"]
        self.assertNotIn("spend held at", report.render(doc, spec({"type": "daily"})))

    def test_it_says_when_every_chart_sums_to_the_bill(self):
        self.assertIn("Reconciled", report.render(document(), spec()))

    def test_it_says_when_one_does_not(self):
        broken = document()
        broken["facts"]["trends"]["by"]["cloud"][0] = {"name": "AWS", "values": [0.0] * len(MONTHS), "effective": [0.0] * len(MONTHS)}
        self.assertIn("Doesn't reconcile", report.render(broken, spec()))

    def test_asking_for_something_the_bill_lacks_is_an_error_not_a_chart(self):
        with self.assertRaises(report.SpecError):
            report.render(document(), spec({"type": "trend", "by": "tag:Nope"}))
        with self.assertRaises(report.SpecError):
            report.render(document(), spec({"type": "trend", "by": "azure"}))
        with self.assertRaises(report.SpecError):
            report.render(document(), spec({"type": "sparkle"}))

    def test_team_uses_ownership_when_it_exists(self):
        page = report.render(closed(), spec({"type": "trend", "by": "team"}), TEAMS)
        self.assertEqual([s["name"] for s in charts_in(page)[0]["cfg"]["series"]], ["platform", "web"])

    def test_names_are_written_as_the_data_has_them(self):
        page = report.render(closed(), spec({"type": "trend", "by": "team"}), TEAMS)
        self.assertIn("<b>platform</b> was largest", page)

    def test_one_cloud_is_one_line(self):
        page = report.render(closed(), spec({"type": "trend", "by": "cloud", "title": "Spend by cloud"}))
        self.assertEqual(quiet(page), ["cloud"])
        self.assertIn('<span class="q-n">Cloud</span><span class="q-t">AWS only</span>', page)

    def test_service_and_team_are_cards_even_when_steady(self):
        page = report.render(closed(), spec({"type": "trend", "by": "service"}, {"type": "trend", "by": "team"}), TEAMS)
        self.assertEqual(cards(page), ["service", "team"])

    def test_a_breakdown_that_repeats_another_says_so_in_one_line(self):
        doc = closed()
        doc["facts"]["trends"]["tags"]["Project"] = {"series": [steady("site", 10.0), steady("dropinfinops", 18.0)]}
        page = report.render(doc, spec({"type": "trend", "by": "team"}, {"type": "trend", "by": "tag:Project", "title": "Spend by product"}), TEAMS)
        self.assertEqual(quiet(page), ["product"])
        self.assertIn("dropinfinops largest; same split as team", page)

    def test_a_breakdown_that_moved_is_a_card(self):
        doc = closed()
        doc["facts"]["trends"]["tags"]["Project"] = {"series": [steady("site", 10.0, last=20.0), steady("dropinfinops", 8.0)]}
        self.assertEqual(cards(report.render(doc, spec({"type": "trend", "by": "tag:Project"}))), ["project"])

    def test_a_spec_can_pin_a_section_either_way(self):
        page = report.render(closed(), spec({"type": "trend", "by": "cloud", "show": "card"}, {"type": "trend", "by": "service", "show": "quiet"}))
        self.assertEqual((cards(page), quiet(page)), (["cloud"], ["service"]))

    def test_tag_values_that_mean_the_same_are_flagged(self):
        doc = closed()
        doc["facts"]["trends"]["tags"]["Environment"] = {"series": [steady("dev", 17.0), steady("prod", 10.0), steady("production", 1.0)]}
        self.assertIn("prod and production are both in use", report.render(doc, spec({"type": "trend", "by": "tag:Environment"})))

    def test_a_steady_run_rate_is_one_line(self):
        page = report.render(closed(), spec({"type": "runrate"}))
        self.assertEqual(quiet(page), ["rate"])

    def test_movers_without_reasons_get_one_note(self):
        page = report.render(document(), spec({"type": "movers"}))
        self.assertIn("No reasons on record yet.", page)
        self.assertNotIn("No reason on record<", page)

    def test_the_why_button_only_shows_inside_the_editor(self):
        page = report.render(document(), spec({"type": "movers"}))
        self.assertIn("data-why=", page)
        self.assertIn(".go[data-why]{display:none}", page)
        self.assertIn(".in-editor .go[data-why]{display:inline-block}", page)

    def test_the_why_button_names_the_file_its_row_came_from(self):
        october = closed()
        october["facts"]["trends"]["by"]["service"][0]["values"][-1] += 1.0
        done = report.render(october, spec({"type": "movers"}))
        self.assertIn("&quot;source&quot;: &quot;trends.json&quot;", done)
        self.assertIn("&quot;window&quot;: &quot;oct against sep&quot;", done.lower())
        self.assertIn("&quot;source&quot;: &quot;month_movement.json&quot;", report.render(document(), spec({"type": "movers"})))

    def test_a_recorded_reason_appears_beside_its_mover(self):
        data = {"records": [{"service": "AmazonEC2", "why": "Scaled for launch", "kind": "accepted"}]}
        page = report.render(document(), spec({"type": "movers"}), None, data)
        self.assertIn("Scaled for launch", page)
        self.assertNotIn("No reasons on record yet.", page)

    def test_decisions_not_yet_on_the_bill_are_one_line_without_empty_columns(self):
        data = {"records": [{"kind": "accepted", "what": "Keep it", "team": "web", "status": "Not on the bill yet", "expected_monthly": 0.0,
                             "actual_monthly": None}] * 3, "totals": {}}
        page = report.render(closed(), spec({"type": "decisions"}), None, data)
        self.assertEqual(quiet(page), ["decisions"])
        self.assertIn("3 accepted, none on the bill yet", page)
        self.assertNotIn("Expected</th>", page)
        self.assertNotIn("On the bill</th>", page)

    def test_decisions_on_the_bill_keep_saved_and_avoided_apart(self):
        data = {"records": [{"kind": "saved", "what": "Resize", "expected_monthly": 5.0, "actual_monthly": 4.0},
                            {"kind": "avoided", "what": "Skip", "expected_monthly": 0.0, "actual_monthly": 0.0}],
                "totals": {"saved_monthly": 4.0, "avoided_monthly": 120.0}}
        page = report.render(closed(), spec({"type": "decisions"}), None, data)
        self.assertEqual(cards(page), ["decisions"])
        self.assertIn("Saved <b>$4.00</b> a month, proven by the bill.", page)
        self.assertIn("Avoided <b>$120.00</b> a month, an estimate that's never added to Saved.", page)

    def test_bill_text_stays_text(self):
        doc = closed()
        doc["facts"]["trends"]["by"]["service"].append(steady("<script>alert(1)</script>", 1.0))
        doc["facts"]["trends"]["tags"]["Project"] = {"series": [steady('<img src=x onerror="alert(2)">', 10.0), steady("ok", 18.0)]}
        data = {"records": [{"kind": "accepted", "what": "<b>bold</b>", "why": "</script><script>alert(3)</script>", "actual_monthly": None}]}
        page = report.render(doc, spec({"type": "summary"}, {"type": "movers"}, {"type": "trend", "by": "service", "top": 8},
                                       {"type": "trend", "by": "tag:Project"}, {"type": "decisions"}), None, data)
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn("<b>bold</b>", page)
        self.assertEqual(page.count("<script"), 3)
        self.assertIn("<script>alert(1)</script>", [s["name"] for c in charts_in(page) if c["kind"] == "bars" for s in c["cfg"]["series"]])

    def test_a_masked_copy_says_so(self):
        self.assertIn('<span class="dif-tag">Masked</span>', report.render(closed(), spec(), masked=True))


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        os.environ["DIF_HOME"] = self.home

    def tearDown(self):
        os.environ.pop("DIF_HOME", None)

    def test_an_unedited_old_spec_moves_to_the_new_default(self):
        old = subprocess.run(["git", "show", "57ad4b5:dif_devtools/assets/report.spec.json"], cwd=ROOT, capture_output=True, text=True).stdout
        with open(config.path("report.spec.json"), "w") as fh:
            fh.write(old)
        with open(report.DEFAULT_SPEC) as fh:
            self.assertEqual(report.load_spec(), json.load(fh))

    def test_an_edited_spec_is_left_alone(self):
        mine = {"sections": [{"type": "summary"}, {"type": "trend", "by": "service", "title": "Mine"}]}
        config.write_json(mine, "report.spec.json")
        self.assertEqual(report.load_spec(), mine)

    def test_a_report_from_another_version_is_redrawn(self):
        self.assertFalse(report.is_current())
        with open(config.path("report.html"), "w") as fh:
            fh.write(report.render(closed(), spec()).replace(f'content="{dif_devtools.__version__}"', 'content="0.3.1"'))
        self.assertFalse(report.is_current())
        with open(config.path("report.html"), "w") as fh:
            fh.write(report.render(closed(), spec()))
        self.assertTrue(report.is_current())


class Display(unittest.TestCase):
    def test_numbers_read_the_same_as_in_the_charts(self):
        with open(os.path.join(ROOT, "tests", "formats.json"), encoding="utf-8") as fh:
            cases = json.load(fh)
        for case in cases:
            sym = display.symbol(case.get("currency", "USD"))
            args = list(case["args"])
            if case["fn"] == "money":
                got = display.money(args[0], sym, bool(args[1].get("exact")) if len(args) > 1 else False)
            elif case["fn"] == "signed":
                got = display.signed(args[0], sym)
            else:
                got = display.pct(*args)
            self.assertEqual(got, case["want"], case)


class Version(unittest.TestCase):
    def test_the_report_and_the_extension_name_the_same_version(self):
        with open(os.path.join(ROOT, "package.json")) as fh:
            self.assertEqual(dif_devtools.__version__, json.load(fh)["version"])


class CostSettings(unittest.TestCase):
    def test_the_page_and_the_table_the_code_reads_match(self):
        with open(os.path.join(ROOT, "dif_devtools", "assets", "cost_settings.json")) as fh:
            table = json.load(fh)
        with open(os.path.join(ROOT, "docs", "cost-settings.md")) as fh:
            page = fh.read()
        terms = ("what exists", "how much", "what rate", "how long")
        found = {}
        for line in page.split("\n"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if line.startswith("| `aws_") and len(cells) == 5:
                rules = {}
                for term, cell in zip(terms, cells[1:]):
                    for name in re.findall(r"`([^`]+)`", cell):
                        rules[name] = term
                    if "the block" in cell:
                        rules["(the block)"] = term
                found[cells[0].strip("`")] = rules
        self.assertEqual(found, table["resources"])

    def test_every_setting_lands_on_a_term_of_the_equation(self):
        with open(os.path.join(ROOT, "dif_devtools", "assets", "cost_settings.json")) as fh:
            table = json.load(fh)
        used = set(table["any"].values()) | {t for rules in table["resources"].values() for t in rules.values()}
        self.assertEqual(used, {"what exists", "how much", "what rate", "how long"})


def state(*resources):
    return {"resources": [dict(r, mode="managed") for r in resources]}


def resource(type_, tf_name, module=None, **attributes):
    out = {"type": type_, "name": tf_name, "instances": [{"attributes": attributes}]}
    if module:
        out["module"] = module
    return out


def billed(id_, cost=10.0, **extra):
    return dict({"id": id_, "service": "x", "account": "acct", "tags": {}, "cost_30d": cost, "effective_30d": cost, "effective_prior_30d": 0.0,
                 "months": {"2026-10": cost}, "days": {}, "lines": [{"usage_type": "u", "unit": "h", "quantity": 1.0, "cost": cost, "effective_cost": cost, "days_billed": 30, "rate": cost,
                            "quantity_prior": 2.0, "effective_prior": 4.0, "monthly": False}]}, **extra)


class Stack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "modules", "db"))
        self._write("main.tf", 'module "db" {\n  source = "./modules/db"\n}\n\nresource "aws_s3_bucket" "logs" {\n}\nresource "aws_s3_object" "file" {\n}\n')
        self._write("modules/db/main.tf", '\nresource "aws_db_instance" "db" {\n}\n')

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, text):
        with open(os.path.join(self.root, name), "w") as fh:
            fh.write(text)

    def index(self, *resources, **stack):
        index = blocks.Index()
        index.add_stack(dict({"name": "s", "root": self.root}, **stack), state(*resources))
        return index

    def test_a_block_is_found_in_its_module_with_its_line(self):
        found = blocks.Sources(self.root).locate("module.db", "aws_db_instance", "db")
        self.assertEqual(found, (os.path.join(self.root, "modules/db/main.tf"), 2))

    def test_cost_lands_on_the_owner_not_a_block_that_references_it(self):
        index = self.index(resource("aws_s3_object", "file", bucket="my-log-bucket", id="my-log-bucket/k"),
                           resource("aws_s3_bucket", "logs", bucket="my-log-bucket", id="my-log-bucket", arn="arn:aws:s3:::my-log-bucket"))
        result, _ = blocks.join({"window": {}, "resources": [billed("my-log-bucket")], "without_id": []}, index)
        hit = next(b for b in result["blocks"] if b["status"] == "billed")
        self.assertEqual(hit["type"], "aws_s3_bucket")

    def test_a_bill_arn_reaches_a_short_state_id(self):
        index = self.index(resource("aws_nat_gateway", "nat", id="nat-0abc123def"))
        self.assertTrue(index.owner_of("arn:aws:ec2:us-east-1:1:natgateway/nat-0abc123def"))

    def test_fargate_tasks_land_on_their_cluster(self):
        index = self.index(resource("aws_ecs_cluster", "c", name="web-cluster", id="arn:aws:ecs:us-east-1:1:cluster/web-cluster"))
        self.assertTrue(index.owner_of("arn:aws:ecs:us-east-1:1:task/web-cluster/17364b"))

    def test_azure_ids_differ_only_by_case(self):
        index = self.index(resource("azurerm_postgresql_flexible_server", "db", id="/subscriptions/A/resourceGroups/RG/providers/Microsoft.DB/servers/db1"))
        self.assertTrue(index.owner_of("/subscriptions/a/resourcegroups/rg/providers/microsoft.db/servers/db1"))

    def test_gcp_global_names_drop_their_service_prefix(self):
        index = self.index(resource("google_sql_database_instance", "db", id="projects/p/instances/db1"))
        self.assertTrue(index.owner_of("//sqladmin.googleapis.com/projects/p/instances/db1"))

    def test_route53_is_billable_and_its_records_are_not(self):
        self.assertFalse(blocks.no_charge("aws_route53_zone"))
        self.assertTrue(blocks.no_charge("aws_route53_record"))
        self.assertTrue(blocks.no_charge("aws_route"))

    def test_unattached_spend_is_kept_and_explained(self):
        index = self.index(resource("aws_s3_bucket", "logs", bucket="my-log-bucket", id="my-log-bucket"))
        section = {"window": {}, "resources": [billed("my-log-bucket", 3.0), billed("arn:aws:bedrock:us-east-1:1:inference-profile/us.anthropic", 2.0)],
                   "without_id": [{"service": "tax", "cost": 1.0, "effective_cost": 1.0}]}
        result, _ = blocks.join(section, index)
        cover = result["coverage"]
        self.assertAlmostEqual(cover["total_30d"], 6.0)
        self.assertEqual((cover["attached_30d"], cover["unattached_30d"], cover["without_id_30d"]), (3.0, 2.0, 1.0))
        self.assertEqual(result["unattached"][0]["reason"], "No Terraform block owns this id")

    def test_nothing_from_state_but_ids_reaches_the_output(self):
        index = self.index(resource("aws_s3_bucket", "logs", bucket="my-log-bucket", id="my-log-bucket", secret_value="hunter2"))
        result, _ = blocks.join({"window": {}, "resources": [billed("my-log-bucket")], "without_id": []}, index)
        self.assertNotIn("hunter2", json.dumps(result))

    def test_a_line_keeps_its_prior_30_days_across_resources(self):
        index = self.index(resource("aws_s3_bucket", "logs", bucket="my-log-bucket", id="my-log-bucket"))
        result, _ = blocks.join({"window": {}, "resources": [billed("my-log-bucket"), billed("arn:aws:s3:::my-log-bucket")], "without_id": []}, index)
        line = next(b for b in result["blocks"] if b["status"] == "billed")["lines"][0]
        self.assertEqual((line["effective_prior"], line["quantity_prior"]), (8.0, 4.0))

    def test_a_block_knows_what_bills_once_a_month(self):
        index = self.index(resource("aws_route53_zone", "z", zone_id="Z03097842MW5MH", id="Z03097842MW5MH"))
        zone = billed("Z03097842MW5MH", 0.5)
        zone["lines"][0]["monthly"] = True
        result, _ = blocks.join({"window": {}, "resources": [zone], "without_id": []}, index)
        self.assertEqual(next(b for b in result["blocks"] if b["status"] == "billed")["monthly_30d"], 0.5)

    def test_each_block_knows_its_share_of_the_bill(self):
        index = self.index(resource("aws_s3_bucket", "logs", bucket="my-log-bucket", id="my-log-bucket"))
        result, _ = blocks.join({"window": {}, "resources": [billed("my-log-bucket", 3.0), billed("orphan-id-123", 97.0)], "without_id": []}, index)
        self.assertEqual(next(b for b in result["blocks"] if b["status"] == "billed")["bill_share_pct"], 3.0)

    def test_codeowners_names_the_team_without_a_tag(self):
        self._write("CODEOWNERS", "* @org/platform\n/teams/ @org/payments\n")
        os.makedirs(os.path.join(self.root, ".git"))
        rules = blocks.load_codeowners(self.root)
        self.assertEqual(blocks.owner_from_codeowners(rules, "teams/pay/main.tf"), "payments")
        self.assertEqual(blocks.owner_from_codeowners(rules, "other/main.tf"), "platform")

    def test_a_shared_module_is_owned_by_the_stack_calling_it(self):
        self._write("CODEOWNERS", "/modules/ @org/modules-team\nmain.tf @org/payments\n")
        os.makedirs(os.path.join(self.root, ".git"))
        index = self.index(resource("aws_db_instance", "db", module="module.db", arn="arn:aws:rds:us-east-1:1:db:mydb"))
        block = next(iter(index.blocks.values()))
        self.assertEqual((block["team"], block["team_source"]), ("payments", "CODEOWNERS"))

    def test_an_email_in_a_tag_is_not_a_team(self):
        self.assertEqual(blocks._team_from_resource({"tags": {"Owner": "someone@example.com"}}, {}), (None, None))
        self.assertEqual(blocks._team_from_resource({"tags": {"Team": "CloudOps"}}, {}), ("CloudOps", "tag"))

    def test_the_account_is_a_fallback_for_spend_with_no_block(self):
        index = self.index(resource("aws_s3_bucket", "logs", bucket="my-log-bucket", id="my-log-bucket"))
        _, teams = blocks.join({"window": {}, "resources": [billed("orphan-id-123", account="prod")], "without_id": []}, index, {"prod": "platform"})
        self.assertAlmostEqual(teams["platform"]["2026-10"], 10.0)

    def test_team_lines_sum_to_the_bill(self):
        trends = {"months": ["2026-10"], "total_effective": [12.0]}
        out = blocks.ownership({"web": {"2026-10": 7.0}}, trends)
        self.assertEqual(sum(s["values"][0] for s in out["series"]), 12.0)
        self.assertEqual(out["series"][-1]["name"], "Unowned")


class Decisions(unittest.TestCase):
    DB = "aws_db_instance.db"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.environ.get("DIF_HOME")
        os.environ["DIF_HOME"] = self.tmp.name
        self.repo = os.path.join(self.tmp.name, "repo")
        self.folder = os.path.join(self.repo, "decisions")
        os.makedirs(self.repo)
        with open(os.path.join(self.repo, "main.tf"), "w") as fh:
            fh.write('resource "aws_db_instance" "db" {\n}\n')
        config.write_json({"stacks": [{"name": "s", "root": self.repo}]}, "config.json")

    def tearDown(self):
        if self.home is None:
            del os.environ["DIF_HOME"]
        else:
            os.environ["DIF_HOME"] = self.home
        self.tmp.cleanup()

    def bill(self, as_of, days, month_cost=0.0, addresses=(DB,)):
        config.write_json({"blocks": [{"address": a, "stack": "s", "key": f"main.tf::{a}", "file": "main.tf", "effective_30d": month_cost, "days": days,
                                       "service": "AmazonRDS"} for a in addresses]}, "blocks.json")
        config.write_json({"as_of": as_of}, "facts.json")

    def add(self, **fields):
        base = {"kind": "saved", "what": "Resize db", "who": "a", "team": "payments", "block": self.DB, "file": "main.tf", "date": "2026-10-01",
                "review": "2027-01-01", "baseline_monthly": 100.0, "expected_monthly": 40.0}
        base.update(fields)
        return decisions.write(self.folder, base, fields.get("why", "It was oversized."))

    def decide(self, what="Resize db", kind="saved", expected=40.0, baseline=100.0, **extra):
        return decisions.record(self.folder, kind, what, "Too big.", expected, self.DB, baseline=baseline, **extra)

    def test_a_record_reads_back_as_written(self):
        with open(self.add()) as fh:
            parsed = decisions.parse(fh.read())
        self.assertEqual((parsed["kind"], parsed["expected_monthly"], parsed["why"]), ("saved", 40.0, "It was oversized."))

    def test_a_record_never_holds_a_local_path(self):
        file = decisions.record(self.folder, "saved", "x", "y", 1.0, self.DB, file=os.path.join(self.repo, "stack", "main.tf"))
        with open(file) as fh:
            self.assertIn("file: stack/main.tf", fh.read())

    def test_one_file_per_block_named_after_it(self):
        self.assertEqual(decisions.file_name("aws_kms_key.k"), "aws_kms_key-k.md")
        self.assertEqual(decisions.file_name('module.a["x"].b[0].aws_kms_key.k'), "module-a-b-aws_kms_key-k.md")

    def test_a_terraform_gitignore_can_not_hide_a_record(self):
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        with open(os.path.join(self.repo, ".gitignore"), "w") as fh:
            fh.write("*.tfstate\n*.tfstate.*\n*.tfvars\n")
        plan = decisions.draft(self.folder, "accepted", "Keep it", "Needed.", 0.1, "aws_s3_bucket.tfstate")
        self.assertEqual(os.path.basename(plan["path"]), "aws_s3_bucket-tfstate.md")
        self.assertFalse(plan["ignored"])

    def test_a_record_git_would_ignore_is_flagged(self):
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        with open(os.path.join(self.repo, ".gitignore"), "w") as fh:
            fh.write("decisions/\n")
        self.assertTrue(decisions.draft(self.folder, "accepted", "Keep it", "Needed.", 0.1, self.DB)["ignored"])

    def test_a_second_decision_on_a_block_lands_on_the_same_file_and_counts_once(self):
        self.add()
        self.add(what="Resize db again")
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        self.assertEqual(os.listdir(self.folder), ["aws_db_instance-db.md"])
        self.assertEqual(decisions.check()["totals"]["saved_monthly"], 70.0)

    def test_a_repeat_never_overwrites_silently(self):
        self.decide()
        with self.assertRaises(SystemExit):
            self.decide("Another call on the same day")
        self.assertEqual(len(os.listdir(self.folder)), 1)

    def test_a_file_that_changed_since_review_is_not_overwritten(self):
        path = self.decide()
        reviewed = decisions.draft(self.folder, "saved", "New", "Why.", 1.0, self.DB)["sha"]
        with open(path, "a") as fh:
            fh.write("A hand edit.\n")
        with self.assertRaises(SystemExit):
            self.decide("New", reviewed=reviewed)

    def test_the_preview_is_what_gets_written_and_writes_nothing(self):
        plan = decisions.draft(self.folder, "saved", "Resize db", "Too big.", 40.0, self.DB, baseline=100.0)
        self.assertEqual((plan["before"], os.path.exists(self.folder)), ("", False))
        with open(self.decide(reviewed=plan["sha"])) as fh:
            self.assertEqual(fh.read(), plan["after"])

    def test_rewording_keeps_the_date_and_baseline_and_a_new_decision_restarts_them(self):
        self.add(date="2026-01-01", baseline_monthly=70.0)
        kept = decisions.draft(self.folder, "saved", "Resize db", "Better reason.", 30.0, self.DB, baseline=500.0)
        self.assertEqual((kept["fields"]["date"], kept["fields"]["baseline_monthly"]), ("2026-01-01", 70.0))
        fresh = decisions.draft(self.folder, "accepted", "Keep it big", "Launch.", 500.0, self.DB, baseline=500.0)
        self.assertEqual((fresh["fields"]["date"], fresh["fields"]["baseline_monthly"]), (date.today().isoformat(), 500.0))

    def test_only_days_after_the_decision_count(self):
        self.add()
        self.bill("2026-10-03", {"2026-09-30": 3.33, "2026-10-01": 3.33, "2026-10-02": 1.0, "2026-10-03": 1.0})
        record = decisions.check()["records"][0]
        self.assertEqual(record["actual_monthly"], 30.0)
        self.assertEqual(record["counted_monthly"], 70.0)

    def test_a_day_with_no_bill_line_counts_as_zero(self):
        self.add()
        self.bill("2026-10-11", {"2026-10-02": 2.0})
        self.assertEqual(decisions.check()["records"][0]["actual_monthly"], 6.0)

    def test_a_monthly_charge_is_added_once_not_multiplied(self):
        self.add()
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        blocks_file = config.read_json("blocks.json")
        blocks_file["blocks"][0]["monthly_30d"] = 0.5
        config.write_json(blocks_file, "blocks.json")
        self.assertEqual(decisions.check()["records"][0]["actual_monthly"], 30.5)

    def test_no_days_yet_means_waiting_not_zero(self):
        self.add(date="2026-10-03")
        self.bill("2026-10-03", {"2026-10-03": 1.0})
        record = decisions.check()["records"][0]
        self.assertEqual((record["status"], record["actual_monthly"], record["counted_monthly"]),
                         ("Not on the bill yet: decided Oct 3, bill runs to Oct 3", None, None))

    def test_a_renamed_block_says_so_and_stops_counting(self):
        self.add(block="aws_db_instance.old")
        self.bill("2026-10-03", {"2026-10-02": 1.0})
        record = decisions.check()["records"][0]
        self.assertEqual((record["status"], record["counted_monthly"]), ("Block not found", None))

    def test_a_block_in_the_code_but_not_applied_is_waiting_not_lost(self):
        self.add()
        self.bill("2026-10-03", {}, addresses=())
        record = decisions.check()["records"][0]
        self.assertEqual(record["status"], "No bill lines since Oct 1; reads at 30 days, Oct 31")
        self.assertEqual(record["key"], f"{os.path.join(self.repo, 'main.tf')}::aws_db_instance::db")

    def test_a_block_still_in_state_but_gone_from_the_code_is_not_found(self):
        self.add(block="aws_db_instance.old")
        config.write_json({"blocks": [{"address": "aws_db_instance.old", "stack": "s", "key": "k", "file": "", "effective_30d": 5.0, "days": {}}]}, "blocks.json")
        config.write_json({"as_of": "2026-10-03"}, "facts.json")
        self.assertEqual(decisions.check()["records"][0]["status"], "Block not found")

    def test_a_block_recorded_before_apply_finds_itself_inside_a_module_afterwards(self):
        self.add()
        key = f"{os.path.join(self.repo, 'main.tf')}::aws_db_instance::db"
        config.write_json({"blocks": [{"address": "module.core.aws_db_instance.db", "stack": "s", "key": key, "file": "main.tf", "effective_30d": 30.0,
                                       "days": {"2026-10-02": 1.0, "2026-10-03": 1.0}}]}, "blocks.json")
        config.write_json({"as_of": "2026-10-03"}, "facts.json")
        self.assertEqual(decisions.check()["records"][0]["actual_monthly"], 30.0)

    def test_two_files_claiming_one_block_count_once(self):
        os.makedirs(self.folder)
        for name, day in (("2026-10-01-resize.md", "2026-10-01"), ("2026-10-02-resize.md", "2026-10-02")):
            text = decisions.render({"kind": "saved", "what": "Resize", "block": self.DB, "file": "main.tf", "date": day, "review": "2027-01-01",
                                     "baseline_monthly": 100.0, "expected_monthly": 40.0}, "Too big.")
            with open(os.path.join(self.folder, name), "w") as fh:
                fh.write(text)
        self.bill("2026-10-04", {"2026-10-03": 1.0, "2026-10-04": 1.0})
        result = decisions.check()
        self.assertEqual(result["totals"]["saved_monthly"], 70.0)
        self.assertEqual(sum("not counted" in r["status"] for r in result["records"]), 1)

    def test_the_same_address_in_two_stacks_stays_apart(self):
        other = os.path.join(self.tmp.name, "other")
        os.makedirs(other)
        config.write_json({"stacks": [{"name": "s", "root": self.repo}, {"name": "t", "root": other}]}, "config.json")
        self.add()
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        blocks_file = config.read_json("blocks.json")
        blocks_file["blocks"].append(dict(blocks_file["blocks"][0], stack="t", days={"2026-10-02": 50.0, "2026-10-03": 50.0}))
        config.write_json(blocks_file, "blocks.json")
        self.assertEqual(decisions.check()["records"][0]["actual_monthly"], 30.0)

    def test_a_broken_file_is_flagged_and_the_rest_still_count(self):
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "bad.md"), "w") as fh:
            fh.write("---\nkind: saved\nblock: aws_x.y\ndate: soon\nexpected_monthly: lots\n---\n")
        self.add()
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        result = decisions.check()
        self.assertEqual(result["totals"]["saved_monthly"], 70.0)
        self.assertIn("Can't read this record", [r["status"] for r in result["records"]])

    def test_a_record_needs_a_block_and_a_reason(self):
        with self.assertRaises(SystemExit):
            decisions.record(self.folder, "saved", "x", "y", 1.0, "")
        with self.assertRaises(SystemExit):
            decisions.record(self.folder, "saved", "x", "  ", 1.0, self.DB)

    def test_a_file_outside_every_stack_is_refused_rather_than_lost(self):
        with self.assertRaises(SystemExit):
            decisions.folder_for(os.path.join(self.tmp.name, "elsewhere", "main.tf"))

    def test_a_saving_that_comes_back_says_so(self):
        self.add()
        self.bill("2026-10-03", {"2026-10-02": 3.0, "2026-10-03": 3.0})
        self.assertEqual(decisions.check()["records"][0]["status"], "Spend came back")

    def test_avoided_is_labelled_and_never_added_to_saved(self):
        self.add(kind="avoided", what="Skip the big db", baseline_monthly=None, rejected_monthly=500.0)
        self.add(what="Resize other db", block="aws_db_instance.other")
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0}, addresses=(self.DB, "aws_db_instance.other"))
        totals = decisions.check()["totals"]
        self.assertEqual(totals["avoided_monthly"], 470.0)
        self.assertEqual(totals["saved_monthly"], 70.0)

    def test_avoided_stops_counting_at_its_review_date(self):
        self.add(kind="avoided", rejected_monthly=500.0, review="2026-10-02")
        self.bill("2026-10-03", {"2026-10-02": 1.0})
        result = decisions.check()
        self.assertEqual(result["totals"]["avoided_monthly"], 0.0)
        self.assertIn("Expired", result["records"][0]["status"])

    def test_a_reconfirmed_avoidance_keeps_counting(self):
        self.add(kind="avoided", rejected_monthly=500.0, review="2026-10-02", reconfirmed="2026-10-03")
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        self.assertEqual(decisions.check()["totals"]["avoided_monthly"], 470.0)

    def test_avoided_needs_the_rejected_option(self):
        with self.assertRaises(SystemExit):
            decisions.record(self.folder, "avoided", "x", "y", 1.0, self.DB)

    def test_credit_rolls_up_by_team(self):
        self.add()
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        self.assertEqual(decisions.check()["by_team"]["payments"]["saved"], 70.0)

    def test_the_estimate_track_record_comes_from_the_bill(self):
        self.add()
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        result = decisions.check()
        self.assertEqual((result["accuracy"], result["accuracy_count"]), ("±25%", 1))


if __name__ == "__main__":
    unittest.main()
