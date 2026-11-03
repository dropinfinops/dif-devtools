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
from dif_devtools import blocks, charts, config, decisions, report  # noqa: E402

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


class Report(unittest.TestCase):
    def test_a_page_is_one_portable_file(self):
        page = report.render(document(), spec({"type": "summary"}, {"type": "history"}, {"type": "trend", "by": "service"}))
        self.assertEqual(page.count("<script"), 0)
        self.assertEqual([u for u in re.findall(r'https?://[^"\')\s]+', page) if "w3.org" not in u], [])

    def test_folding_keeps_every_month_summing_to_the_bill(self):
        ctx = report.Context(document())
        folded = report._fold(ctx, ctx.trends["by"]["service"], 5)
        self.assertEqual(len(folded), 6)
        for i, total in enumerate(ctx.totals):
            self.assertAlmostEqual(sum(s["values"][i] for s in folded), total, places=3)

    def test_only_twelve_full_months_plus_the_one_in_progress(self):
        ctx = report.Context(document())
        self.assertEqual(len(ctx.months), 13)
        self.assertEqual(ctx.months[ctx.last_full], "2026-09")
        closed = report.Context(document(partial=False, as_of="2026-10-31"))
        self.assertEqual(len(closed.months), 12)
        self.assertEqual(closed.months[closed.last_full], "2026-10")

    def test_a_new_month_reports_how_the_last_one_closed(self):
        page = report.render(document(partial=False, as_of="2026-10-31"), spec({"type": "summary"}, {"type": "movers"}))
        self.assertIn("Oct closed at", page)
        self.assertNotIn("0 days in", page)

    def test_a_month_in_progress_is_drawn_differently(self):
        page = report.render(document(), spec({"type": "trend", "by": "cloud"}))
        self.assertIn('stroke-dasharray="2 5"', page)
        self.assertNotIn('stroke-dasharray="2 5"', report.render(document(partial=False, as_of="2026-10-31"), spec({"type": "trend", "by": "cloud"})))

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

    def test_team_lines_use_ownership_when_it_exists(self):
        total = document()["facts"]["trends"]["total"]
        owned = {"series": [{"name": "web", "values": total, "effective": total}, {"name": "Unowned", "values": [0.0] * len(MONTHS), "effective": [0.0] * len(MONTHS)}]}
        self.assertIn(">web", report.render(document(), spec({"type": "trend", "by": "team"}), owned))

    def test_a_mover_without_a_record_says_so(self):
        self.assertIn("No reason on record", report.render(document(), spec({"type": "movers"})))

    def test_the_why_button_only_shows_inside_the_editor(self):
        page = report.render(document(), spec({"type": "movers"}))
        self.assertIn("data-why=", page)
        self.assertIn(".why-button{display:none", page)
        self.assertIn(".in-editor .why-button{display:inline-block}", page)

    def test_the_why_button_names_the_file_its_row_came_from(self):
        october = document(partial=False, as_of="2026-10-31")
        october["facts"]["trends"]["by"]["service"][0]["values"][-1] += 1.0
        closed = report.render(october, spec({"type": "movers"}))
        self.assertIn("&quot;source&quot;: &quot;trends.json&quot;", closed)
        self.assertIn("&quot;window&quot;: &quot;oct against sep&quot;", closed.lower())
        self.assertIn("&quot;source&quot;: &quot;month_movement.json&quot;", report.render(document(), spec({"type": "movers"})))

    def test_a_recorded_reason_appears_beside_its_mover(self):
        data = {"records": [{"service": "AmazonEC2", "why": "Scaled for launch", "kind": "accepted"}]}
        self.assertIn("Scaled for launch", report.render(document(), spec({"type": "movers"}), None, data))


class Charts(unittest.TestCase):
    def test_labels_are_pushed_apart_and_keep_their_order(self):
        placed = charts._spread([50.0, 51.0, 52.0], 13, 10, 200)
        self.assertEqual(placed, sorted(placed))
        self.assertTrue(all(b - a >= 13 for a, b in zip(placed, placed[1:])))

    def test_axis_covers_the_peak(self):
        for peak in (0.01, 3.2, 16.62, 950, 120000):
            self.assertGreaterEqual(charts._axis(peak)[0], peak)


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
        self.assertEqual((record["status"], record["actual_monthly"], record["counted_monthly"]), ("Waiting for the bill", None, None))

    def test_a_renamed_block_says_so_and_stops_counting(self):
        self.add(block="aws_db_instance.old")
        self.bill("2026-10-03", {"2026-10-02": 1.0})
        record = decisions.check()["records"][0]
        self.assertEqual((record["status"], record["counted_monthly"]), ("Block not found", None))

    def test_a_block_in_the_code_but_not_applied_is_waiting_not_lost(self):
        self.add()
        self.bill("2026-10-03", {}, addresses=())
        record = decisions.check()["records"][0]
        self.assertEqual(record["status"], "Waiting for the bill")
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
