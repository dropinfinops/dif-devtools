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
from dif_devtools import blocks, card, config, decisions, display, moves, page, prices, report, review, stacks  # noqa: E402
import devtools  # noqa: E402

BEDROCK = "Claude Haiku 4.5 (Amazon Bedrock Edition)"
SONNET = "Claude Sonnet 4.5 (Amazon Bedrock Edition)"
TOKENS = ("USE1-MP:USE1_InputTokenCount-Units", "USE1-MP:USE1_OutputTokenCount-Units")


def line(usage_type, cost, quantity=1.0):
    return {"usage_type": usage_type, "unit": "u", "quantity": quantity, "cost": cost, "effective_cost": cost, "days_billed": 30, "rate": cost / quantity,
            "quantity_prior": 0.0, "effective_prior": 0.0, "monthly": False}


def chat_block(**extra):
    """A Bedrock profile on Haiku 4.5: $1.10 of input and $5.50 of output a month, at Haiku's list prices."""
    return dict({"address": "aws_bedrock_inference_profile.chat", "stack": "s", "key": "main.tf::aws_bedrock_inference_profile::chat", "file": "main.tf",
                 "line": 1, "name": "chat", "type": "aws_bedrock_inference_profile", "status": "billed", "service": BEDROCK, "effective_30d": 6.6,
                 "prior_30d": 6.6, "days": {}, "lines": [line(TOKENS[0], 1.1), line(TOKENS[1], 5.5)]}, **extra)


def with_review(path, review, reconfirmed=None):
    """A record written before review dates were dropped: its file still holds the lines."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    extra = f"review: {review}\n" + (f"reconfirmed: {reconfirmed}\n" if reconfirmed else "")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace("---\n", "---\n" + extra, 1))
    return path


def list_prices(extra=None):
    rates = {(BEDROCK, TOKENS[0]): 1.1, (BEDROCK, TOKENS[1]): 5.5, (SONNET, TOKENS[0]): 3.3, (SONNET, TOKENS[1]): 16.5,
             (None, "EBS:VolumeUsage.gp3"): 0.08, (None, "EBS:VolumeUsage.gp2"): 0.10}
    rates.update(extra or {})
    calls = []

    def get(need, profile):
        calls.append(need)
        filters = dict(need[1])
        return rates.get((filters.get("servicename"), filters["usagetype"]))
    return get, calls


class Home(unittest.TestCase):
    """A DIF folder of its own, and one stack with a decisions/ folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.environ.get("DIF_HOME")
        os.environ["DIF_HOME"] = self.tmp.name
        self.repo = os.path.join(self.tmp.name, "repo")
        self.folder = os.path.join(self.repo, "decisions")
        os.makedirs(self.repo)
        with open(os.path.join(self.repo, "main.tf"), "w") as fh:
            fh.write('resource "aws_db_instance" "db" {\n}\nresource "aws_bedrock_inference_profile" "chat" {\n}\n')
        config.write_json({"stacks": [{"name": "s", "root": self.repo}]}, "config.json")

    def tearDown(self):
        if self.home is None:
            del os.environ["DIF_HOME"]
        else:
            os.environ["DIF_HOME"] = self.home
        self.tmp.cleanup()

    def blocks(self, *found, window=None):
        config.write_json({"window": window or {"from": "2026-09-04", "to": "2026-10-03"}, "blocks": list(found)}, "blocks.json")

    def facts(self, as_of="2026-10-03"):
        config.write_json({"as_of": as_of, "source": {"currency": "USD", "providers": ["AWS"]}}, "facts.json")

    def keep(self, **fields):
        base = {"kind": "accepted", "what": "Keep it", "who": "Sam", "team": "web", "block": "aws_db_instance.db", "file": "main.tf", "date": "2026-10-01",
                "baseline_monthly": 10.0, "expected_monthly": 10.0}
        base.update(fields)
        return decisions.write(self.folder, base, fields.get("why", "Needed for launch."))

    def section(self, result, sid):
        return next((s for s in result["page"]["sections"] if s["id"] == sid), None)

    def text(self, parts):
        return "".join(p["t"] for p in parts or [])


def db_block(now=10.0, before=10.0, **extra):
    return dict({"address": "aws_db_instance.db", "stack": "s", "key": "main.tf::aws_db_instance::db", "file": "main.tf", "line": 1, "name": "db",
                 "type": "aws_db_instance", "status": "billed", "service": "AmazonRDS", "effective_30d": now, "prior_30d": before, "days": {}, "lines": []}, **extra)


class Prices(Home):
    def test_a_claude_model_is_priced_at_the_other_models_list_price_on_the_same_tokens(self):
        get, _ = list_prices()
        cache = prices.refresh([chat_block()], "p", {"from": "2026-09-04", "to": "2026-10-03"}, get=get, today=date(2026, 10, 3))
        other = cache["blocks"]["s|aws_bedrock_inference_profile.chat"]
        self.assertEqual((other["label"], other["own_monthly"], other["monthly"], other["ratio"]), ("Claude Sonnet 4.5", 6.6, 19.8, 3.0))
        self.assertEqual(other["source"], "AWS price list, read Oct 3")

    def test_the_persons_own_discount_carries_over(self):
        get, _ = list_prices()
        block = chat_block(lines=[line(TOKENS[0], 0.55), line(TOKENS[1], 2.75)], effective_30d=3.3)  # half price on their bill
        cache = prices.refresh([block], "p", {}, get=get, today=date(2026, 10, 3))
        self.assertEqual(cache["blocks"]["s|aws_bedrock_inference_profile.chat"]["monthly"], 9.9)

    def test_a_gp3_iops_line_costs_nothing_on_gp2(self):
        get, _ = list_prices()
        volume = db_block(address="aws_ebs_volume.data", service="AmazonEC2", effective_30d=10.0,
                          lines=[line("EBS:VolumeUsage.gp3", 8.0, 100.0), line("EBS:VolumeP-IOPS.gp3", 2.0, 400.0)])
        cache = prices.refresh([volume], "p", {}, get=get, today=date(2026, 10, 3))
        other = cache["blocks"]["s|aws_ebs_volume.data"]
        self.assertEqual((other["label"], other["monthly"]), ("gp2", 10.0))

    def test_a_price_the_list_lacks_leaves_the_option_unpriced(self):
        get, _ = list_prices({(SONNET, TOKENS[1]): None})
        cache = prices.refresh([chat_block()], "p", {}, get=get, today=date(2026, 10, 3))
        self.assertNotIn("s|aws_bedrock_inference_profile.chat", cache["blocks"])

    def test_each_price_is_read_once_a_month(self):
        get, calls = list_prices()
        prices.refresh([chat_block()], "p", {}, get=get, today=date(2026, 10, 3))
        prices.refresh([chat_block()], "p", {}, get=get, today=date(2026, 10, 20))
        self.assertEqual(len(calls), 4)
        prices.refresh([chat_block()], "p", {}, get=get, today=date(2026, 11, 10))
        self.assertEqual(len(calls), 8)

    def test_a_price_list_that_cant_be_reached_never_stops_update(self):
        def down(need, profile):
            raise RuntimeError("Unable to locate credentials")
        cache = prices.refresh([chat_block()], "p", {}, get=down, today=date(2026, 10, 3))
        self.assertEqual(cache["error"], "Unable to locate credentials")

    def test_two_products_that_disagree_give_no_price(self):
        one = {"product": {}, "terms": {"OnDemand": {"a": {"priceDimensions": {"x": {"beginRange": "0", "pricePerUnit": {"USD": "3.30"}}}}}}}
        other = {"product": {}, "terms": {"OnDemand": {"a": {"priceDimensions": {"x": {"beginRange": "0", "pricePerUnit": {"USD": "3.00"}}}}}}}
        self.assertEqual(prices.read_price(json.dumps({"PriceList": [json.dumps(one)]})), 3.3)
        self.assertIsNone(prices.read_price(json.dumps({"PriceList": [json.dumps(one), json.dumps(other)]})))

    def test_only_the_first_tier_counts(self):
        tiers = {"product": {}, "terms": {"OnDemand": {"a": {"priceDimensions": {
            "1": {"beginRange": "0", "pricePerUnit": {"USD": "0.0000166667"}}, "2": {"beginRange": "6000000000", "pricePerUnit": {"USD": "0.000015"}}}}}}}
        self.assertEqual(prices.read_price(json.dumps({"PriceList": [json.dumps(tiers)]})), 0.0000166667)


class Counting(Home):
    """What a decision counts, judged on the bill alone, so the figure holds up when someone checks it."""

    def test_a_block_never_on_the_bill_counts_nothing(self):
        self.keep(kind="saved", date="2026-08-01", baseline_monthly=276.6, expected_monthly=138.3)
        self.blocks(db_block(now=0.0, before=0.0, status="no_bill_line", months={}))
        self.facts()
        result = decisions.check()
        record = result["records"][0]
        self.assertEqual((record["counted_monthly"], record["status"], result["totals"]["saved_monthly"]), (None, decisions.NOT_BILLED, 0.0))
        self.assertEqual(result["misses"], [], "a block the bill never saw doesn't test the estimate")

    def test_a_block_that_stopped_billing_counts_only_the_change_its_decision_expected(self):
        self.keep(kind="saved", date="2026-08-01", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(now=0.0, before=0.0, last_day="2026-08-20", months={"2026-07": 100.0, "2026-08": 60.0}))
        self.facts()
        result = decisions.check()
        record = result["records"][0]
        self.assertEqual((record["counted_monthly"], record["stopped"]), (60.0, "2026-08-20"))
        self.assertTrue(record["status"].startswith("Stopped billing Aug 20"), record["status"])
        self.assertEqual(result["misses"], [])

    def test_a_block_billed_at_no_charge_is_on_the_bill(self):
        """CloudFront in a free tier: bill lines with usage and no cost. It's on the bill, at $0.00, and still billing."""
        self.keep(kind="accepted", date="2026-08-01", baseline_monthly=0.0, expected_monthly=0.0)
        self.blocks(db_block(now=0.0, before=0.0, last_day="2026-10-03", months={"2026-09": 0.0, "2026-10": 0.0},
                             lines=[dict(line("CA-Requests-Tier2-HTTPS", 0.0, 3005.0), rate=0.0)]))
        self.facts()
        record = decisions.check()["records"][0]
        self.assertNotEqual(record["status"], decisions.NOT_BILLED)
        self.assertIsNone(record["stopped"])
        self.assertEqual(record["status"], "Within the estimate")

    def test_a_block_with_no_cost_lately_stopped_only_once_its_last_line_is_days_old(self):
        self.keep(kind="saved", date="2026-08-01", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(now=0.0, before=0.0, last_day="2026-10-02", months={"2026-07": 100.0, "2026-08": 60.0}))
        self.facts()
        self.assertIsNone(decisions.check()["records"][0]["stopped"], "a line yesterday: still billing, at $0")
        self.blocks(db_block(now=0.0, before=0.0, last_day="2026-09-29", months={"2026-07": 100.0, "2026-08": 60.0}))
        self.assertEqual(decisions.check()["records"][0]["stopped"], "2026-09-29")

    def test_turning_a_block_off_counts_its_whole_bill(self):
        self.keep(kind="saved", date="2026-08-01", baseline_monthly=100.0, expected_monthly=0.0)
        self.blocks(db_block(now=0.0, before=0.0, last_day="2026-08-01", months={"2026-07": 100.0, "2026-08": 3.2}))
        self.facts()
        self.assertEqual(decisions.check()["records"][0]["counted_monthly"], 100.0)

    def test_an_estimate_on_a_block_that_stopped_billing_counts_nothing(self):
        self.keep(kind="avoided", date="2026-08-01", rejected_monthly=500.0, baseline_monthly=None, expected_monthly=30.0)
        self.blocks(db_block(now=0.0, before=0.0, last_day="2026-08-20", months={"2026-08": 20.0}))
        self.facts()
        self.assertEqual(decisions.check()["totals"]["avoided_monthly"], 0.0)

    def test_on_purpose_counts_only_a_rise_that_is_on_the_bill(self):
        self.keep(kind="accepted", baseline_monthly=48.9, expected_monthly=48.9)
        self.blocks(db_block(days={"2026-10-02": 0.2, "2026-10-03": 0.2}, months={"2026-09": 48.9}))
        self.facts()
        result = decisions.check()
        self.assertEqual(result["totals"]["accepted_monthly"], 0.0, "spend that went down isn't spend chosen on purpose")

    def test_a_review_date_left_in_an_old_record_changes_nothing(self):
        with_review(self.keep(kind="saved", baseline_monthly=100.0, expected_monthly=40.0), "2026-10-01")
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        result = decisions.check()
        record = result["records"][0]
        self.assertEqual((record.get("due"), record.get("expired"), record["counted_monthly"]), (None, None, 70.0))
        self.assertNotIn("s-look", [s["id"] for s in result["review"]["sections"]], "nothing needs a look: the bill is current")

    def test_a_bad_review_line_in_an_old_record_doesnt_stop_it_being_read(self):
        with_review(self.keep(kind="saved", baseline_monthly=100.0, expected_monthly=40.0), "someday")
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        self.assertFalse(decisions.check()["records"][0].get("unreadable"))

    def test_the_days_read_for_now_are_named(self):
        self.keep(kind="saved", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        record = decisions.check()["records"][0]
        self.assertEqual((record["now_from"], record["now_to"], record["now_days"]), ("2026-10-02", "2026-10-03", 2))

    def test_a_record_names_the_commit_that_holds_it(self):
        path = self.keep(kind="saved", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        self.assertEqual(decisions.check()["records"][0]["commit"], None, "not in a repo yet")
        git = lambda *a: subprocess.run(["git", "-C", self.repo, *a], capture_output=True, text=True, check=True)
        git("init", "-q")
        git("-c", "user.name=Sam Lee", "-c", "user.email=t@t", "add", ".")
        git("-c", "user.name=Sam Lee", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-qm", "decide")
        record = decisions.check()["records"][0]
        self.assertRegex(record["commit"]["sha"], r"^[0-9a-f]{7,}$")
        self.assertEqual((record["commit"]["author"], record["commit"]["signed"], record["commit"]["changed"]), ("Sam Lee", False, False),
                         "who made the call is the commit's author, which git keeps")
        with open(path, "a") as fh:
            fh.write("\nmore\n")
        result = decisions.check()
        self.assertTrue(result["records"][0]["commit"]["changed"])
        fields = {x["k"]: "".join(p["t"] for p in x["v"]) for x in result["review"]["sections"][0]["rows"][0]["fields"] if "v" in x}
        self.assertIn("changed since commit", fields["Who"], "the card's evidence says so")


class Review(Home):
    """Decision Tracking: one card per decision that answers when, who made the call, what was decided, what could have been
    against what is, and what that's worth; the evidence when it opens; what needs a look first."""

    def page(self):
        return decisions.check()["review"]

    def sec(self, review_, sid):
        return next((s for s in review_["sections"] if s["id"] == sid), None)

    def fields(self, c):
        """A card's inside, by its labels: a list for bill lines, one line each for the figures, else the text."""
        return {x["k"]: x["list"] if "list" in x else [self.text(p) for p in x["rows"]] if "rows" in x else self.text(x["v"]) for x in c["fields"]}

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, "-c", "user.name=Sam Lee", "-c", "user.email=s@example.com", "-c", "commit.gpgsign=false", *args],
                              capture_output=True, text=True, check=True)

    def test_the_page_answers_in_one_sentence_and_never_with_a_total(self):
        self.keep(kind="saved", what="Resize", baseline_monthly=100.0, expected_monthly=40.0)
        self.keep(kind="avoided", what="Skip Multi-AZ", block="aws_db_instance.other", rejected_monthly=500.0, baseline_monthly=None)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}), db_block(address="aws_db_instance.other", key="k2", days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        review_ = self.page()
        self.assertEqual(self.text(review_["head"]["say"]), "2 decided: $70.00 a month saved, ~$470.00 avoided.")
        self.assertNotIn("line", review_["head"], "the date is in the top bar, once")
        self.assertNotIn("strip", review_)
        self.assertNotIn("total", json.dumps(review_).lower())

    def test_a_card_answers_when_what_could_have_been_what_is_and_so_far(self):
        self.keep(kind="saved", what="Resize", date="2026-09-01", baseline_monthly=100.0, expected_monthly=40.0, instead="gp2, the setting it replaced",
                  instead_source="Bill before the change", rejected_monthly=100.0)
        self.blocks(db_block(days={"2026-11-01": 1.0, "2026-11-02": 1.0}, months={"2026-08": 100.0, "2026-09": 80.0, "2026-10": 4.0},
                             lines=[line("USE1-InstanceUsage:db.t3.medium", 28.0, 720.0)], service_category="Databases"))
        self.facts(as_of="2026-11-02")
        c = self.sec(self.page(), "s-log")["rows"][0]
        self.assertEqual((c["title"], c["foot"]), ("Resize", {"when": "Sep 1", "service": "Databases", "where": "main.tf:1", "open": True}))
        self.assertIn("databases", c["search"], "the filter finds it by its category")
        for gone in ("who", "status", "quote", "meta", "reason"):
            self.assertNotIn(gone, c, "the face holds what could have been, what is and what it's worth, nothing else")
        self.assertEqual([(r["k"], r["t"], r.get("note")) for r in c["bars"]["rows"]], [("Could have been", "$100.00", None), ("What is", "$4.29", None)])
        self.assertEqual(self.text(c["result"]), "Saved $95.71 a month")
        self.assertEqual((c.get("action"), [a["act"] for a in c["inside"]]), (None, ["change", "copy"]), "nothing to do: no button on its face")
        fields = self.fields(c)
        self.assertEqual(list(fields), ["Why", "Who", "Figures", "Bill lines"], "the decision first, then the figures, each said once")
        self.assertEqual(fields["Why"], "Needed for launch.")
        self.assertEqual(fields["Who"], "Sam · decisions/aws_db_instance-db.md · not committed yet")
        self.assertEqual(fields["Figures"], ["Could have been: gp2, the setting it replaced, the bill before the decision",
                                             "What is: the bill, Oct 20 – Nov 2, at a month's rate",
                                             "So far: $96.00 · 1 whole month since, from Oct 2026"],
                         "where each bar comes from, not its figure again; no Expected when nothing is off it")
        self.assertEqual(fields["Bill lines"], ["USE1-InstanceUsage:db.t3.medium · 720 u × $0.03889 = $28.00"])
        self.assertNotIn("Sep 1", json.dumps(c["fields"]), "the day it was decided is said once, in the foot")
        self.assertEqual((len(c["spark"]["v"]), c["spark"]["mark"], c["spark"].get("face")), (12, 9.0, None), "the bars are its face, the year inside")

    def test_a_card_with_nothing_to_compare_shows_its_year_on_its_face(self):
        self.keep(kind="accepted", what="Keep the replica", date="2026-09-01", baseline_monthly=30.0, expected_monthly=30.0)
        self.blocks(db_block(now=30.0, before=30.0, days={f"2026-10-{d:02d}": 1.0 for d in range(18, 32)},
                             months={"2026-08": 30.0, "2026-09": 30.0, "2026-10": 31.0}))
        self.facts(as_of="2026-10-31")
        c = self.sec(self.page(), "s-log")["rows"][0]
        self.assertEqual((c["bars"], self.text(c["result"])), (None, "$30.00 a month, as chosen"))
        self.assertTrue(c["spark"]["face"], "nothing to set against what is, so a year of its cost is the face's picture")
        self.assertEqual(self.fields(c), {"Why": "Needed for launch.", "Who": "Sam · decisions/aws_db_instance-db.md · not committed yet",
                                          "Figures": ["What is: the bill, Oct 18–31, at a month's rate"]})

    def test_so_far_waits_for_a_whole_month(self):
        self.keep(kind="saved", what="Resize", date="2026-09-20", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}, months={"2026-09": 80.0, "2026-10": 4.0}))
        self.facts()
        c = self.sec(self.page(), "s-log")["rows"][0]
        self.assertEqual(self.text(c["result"]), "Saved $95.38 a month", "September is the decision's own month, October isn't over")
        self.assertNotIn("So far", [x["k"] for x in c["fields"]])

    def test_who_made_the_call_is_the_author_of_the_commit_that_holds_the_record(self):
        self.keep(kind="saved", what="Resize", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "decide")
        result = decisions.check()
        c = self.sec(result["review"], "s-log")["rows"][0]
        self.assertRegex(self.fields(c)["Who"], r"^Sam Lee \(recorded as Sam\) · decisions/aws_db_instance-db\.md · commit [0-9a-f]{7,}$")
        self.assertRegex(c["credit"], r"^Resize \(main\.tf:1, commit [0-9a-f]{7,}, Oct 1, 2026\)\. Saved \$70\.00 a month on the AWS bill\. Decided by Sam Lee\.$")
        self.assertEqual(result["targets"][c["id"]]["credit"], c["credit"], "the editor copies the line from its own decisions.json")
        self.assertEqual([(a["act"], a["label"]) for a in c["inside"]][-1], ("copy", "Copy for review"))

    def test_to_decide_comes_first_the_biggest_change_first_none_open_one_button_each(self):
        self.keep(kind="saved", what="Resize", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={"2026-10-02": 3.0, "2026-10-03": 3.0}),
                    db_block(address="aws_db_instance.big", key="k2", name="big", now=150.0, before=10.0, service_category="Networking"))
        self.facts()
        review_ = self.page()
        look = self.sec(review_, "s-look")
        rows = look["rows"]
        self.assertEqual((look["title"], [r["reason"] for r in rows]), ("To decide", ["Moved with no decision", "Spend came back"]))
        self.assertFalse(any(r.get("open") for r in rows), "the face has what the action needs, so nothing opens by itself")
        moved, back = rows
        self.assertEqual((moved["action"], [a["act"] for a in moved["inside"]]), ({"act": "decide", "label": "Decide"}, ["why"]))
        self.assertEqual(self.text(moved["result"]), "Up $140.00 a month")
        self.assertEqual([(r["k"], r["t"]) for r in moved["bars"]["rows"]], [("30 days before", "$10.00"), ("Last 30 days", "$150.00")])
        self.assertEqual((moved["foot"], moved["fields"]), ({"when": "", "service": "Networking", "where": "main.tf:1", "open": True}, []))
        self.assertIn("networking", moved["search"])
        self.assertEqual((back["action"]["act"], self.text(back["result"])), ("change", "Came back: $90.00 a month, $40.00 expected"))
        self.assertIn("Expected: $40.00 a month, at the decision", self.fields(back)["Figures"], "what it's off is the reason it's here")
        self.assertEqual((self.sec(review_, "s-log")["title"], self.sec(review_, "s-log")["rows"]), ("Decided", []))
        self.assertEqual(self.text(review_["head"]["say"]), "2 to decide. 1 decided: $10.00 a month saved.")

    def test_a_flag_puts_a_decision_under_to_decide_in_a_few_words(self):
        self.keep(kind="accepted", what="Keep it", why_by="dif")
        self.blocks(db_block(days={"2026-10-02": 0.3333, "2026-10-03": 0.3333}))
        self.facts()
        row = self.sec(self.page(), "s-look")["rows"][0]
        self.assertEqual((self.text(row["note"]), row["action"]["act"]), ("dif drafted this reason. Confirm or rewrite it.", "change"))

    def test_a_kind_that_points_the_other_way_by_less_than_a_cent_is_not_a_flag(self):
        f = page.Fmt("USD")
        self.assertEqual(page.flags({"kind": "accepted", "baseline_monthly": 0.000915, "expected_monthly": 0.0}, f), [], "your tfstate bucket's Check")
        self.assertEqual(len(page.flags({"kind": "accepted", "baseline_monthly": 10.0, "expected_monthly": 5.0}, f)), 1)

    def test_bars_never_draw_a_negative_figure(self):
        f = page.Fmt("USD")
        self.assertIsNone(review.bars({"kind": "saved", "actual_monthly": -5.0, "instead_monthly": 10.0}, f), "a credit month is said in words")
        self.assertIsNotNone(review.bars({"kind": "saved", "actual_monthly": 0.0, "instead_monthly": 10.0}, f))

    def test_there_is_no_made_up_example_on_the_page(self):
        get, _ = list_prices()
        chat = chat_block()
        self.blocks(chat)
        prices.refresh([chat], "p", {"from": "2026-09-04", "to": "2026-10-03"}, get=get, today=date(2026, 10, 3))
        self.facts()
        self.assertNotIn("g-example", [x["id"] for x in self.page()["sections"]])

    def test_the_filter_finds_a_card_by_its_words_its_block_its_service_or_its_person(self):
        self.keep(kind="saved", what="Resize", baseline_monthly=100.0, expected_monthly=40.0, why="The queue never needed eight vCPUs.")
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        words = self.sec(self.page(), "s-log")["rows"][0]["search"]
        for want in ("resize", "sam", "aws_db_instance.db", "main.tf:1", "vcpus", "amazonrds"):
            self.assertIn(want, words)

    def test_a_block_at_no_charge_shows_its_usage_as_the_evidence(self):
        self.keep(kind="accepted", what="Keep the CDN", date="2026-08-01", baseline_monthly=0.0, expected_monthly=0.0)
        self.blocks(db_block(now=0.0, before=0.0, last_day="2026-10-03", months={"2026-09": 0.0},
                             lines=[dict(line("CA-Requests-Tier2-HTTPS", 0.0, 3005.0), rate=0.0, unit="Requests"),
                                    dict(line("EU-DataTransfer-Out-Bytes", 0.0, 0.043606), rate=0.0, unit="GB")]))
        self.facts()
        review_ = self.page()
        c = self.sec(review_, "s-log")["rows"][0]
        self.assertEqual((self.text(c["result"]), c["bars"]), ("No charge, as chosen", None))
        fields = self.fields(c)
        self.assertEqual(fields["Bill lines"], ["CA-Requests-Tier2-HTTPS · 3,005 Requests · no charge", "EU-DataTransfer-Out-Bytes · 0.04361 GB · no charge"])
        self.assertNotIn("Figures", fields, "No charge says it all, and the bill lines prove it")
        self.assertIsNone(c["spark"], "a year at no charge is a flat line: nothing to draw")
        self.assertIsNone(self.sec(review_, "s-quiet"))

    def test_the_days_since_a_recent_decision_are_named_as_such(self):
        self.keep(kind="saved", what="Resize", date="2026-09-20", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        c = self.sec(self.page(), "s-log")["rows"][0]
        self.assertEqual(self.fields(c)["Figures"], ["Could have been: the bill before the decision", "What is: the bill, Sep 21 – Oct 3, at a month's rate"])
        self.assertEqual([r["t"] for r in c["bars"]["rows"]], ["$100.00", "$4.62"])
        self.assertEqual((review.span("2026-11-08", "2026-11-21"), review.span("2026-10-23", "2026-11-21")), ("Nov 8–21", "Oct 23 – Nov 21"))

    def test_a_unit_price_keeps_four_significant_digits(self):
        f = page.Fmt("USD")
        self.assertEqual([review._rate(v, f) for v in (0.192, 0.0416, 0.000004, 0.0000123456, 3.5)], ["$0.192", "$0.0416", "$0.000004", "$0.00001235", "$3.50"])

    def test_what_counts_nothing_is_folded_away_one_line_each(self):
        self.keep(kind="saved", date="2026-08-01", baseline_monthly=276.6, expected_monthly=138.3)
        self.blocks(db_block(now=0.0, before=0.0, status="no_bill_line", months={}))
        self.facts()
        review_ = self.page()
        quiet = self.sec(review_, "s-quiet")
        self.assertEqual((quiet["title"], quiet["fold"], quiet["rows"][0]["compact"], self.text(quiet["rows"][0]["result"])), ("Not counted · 1", True, True, "Not on the bill"))
        self.assertNotIn("note", quiet)
        self.assertEqual(self.sec(review_, "s-log")["empty"], "Nothing here counts on the bill yet.")
        self.assertEqual(self.text(review_["head"]["say"]), "1 decided. None has changed the bill yet.")
        how = self.sec(review_, "s-how")
        self.assertEqual((how["title"], how["fold"], len(how["notes"])), ("How it's counted", True, 4))
        self.assertEqual(review_["foot"], "~ estimate · AWS bill · computed by code, not a model")

    def test_the_report_draws_the_review_and_report_builder_keeps_its_page(self):
        self.keep()
        self.blocks(db_block())
        self.facts()
        data = decisions.check()
        self.assertEqual((data["page"]["schema"], data["review"]["schema"]), (1, 5))
        self.assertEqual([s["id"] for s in data["page"]["sections"]], ["s-dec", "s-acc"], "Report Builder's page is as it was")
        html = report.render(data)
        self.assertIn('"head":{"title":"Decision Tracking"', html)
        self.assertIn('<meta name="dif-layout" content="review-5">', html)
        self.assertNotIn("Data through", html)
        self.assertIn('<div class="dif-layout solo">', html)

    def test_a_page_drawn_with_an_older_layout_is_redrawn(self):
        self.keep()
        self.blocks(db_block())
        self.facts()
        decisions.check()
        report.build()
        self.assertTrue(report.is_current())
        with open(config.path("report.html"), encoding="utf-8") as fh:
            old = fh.read().replace('content="review-5"', 'content="review-4"')
        with open(config.path("report.html"), "w", encoding="utf-8") as fh:
            fh.write(old)
        self.assertFalse(report.is_current())


class Page(Home):
    def priced(self):
        get, _ = list_prices()
        prices.refresh([chat_block()], "p", {"from": "2026-09-04", "to": "2026-10-03"}, get=get, today=date(2026, 10, 3))

    def test_saved_avoided_and_on_purpose_are_never_added_up(self):
        self.keep(kind="saved", what="Resize", baseline_monthly=100.0, expected_monthly=40.0)
        self.keep(kind="avoided", what="Skip Multi-AZ", block="aws_db_instance.other", rejected_monthly=500.0, baseline_monthly=None)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}), db_block(address="aws_db_instance.other", key="k2", days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        result = decisions.check()
        strip = {c["key"]: c["text"] for c in result["page"]["strip"]}
        self.assertEqual(strip, {"saved": "$70.00", "avoided": "~$470.00", "accepted": "$0.00", "none": "0"})
        self.assertNotIn("total", json.dumps(result["page"]).lower())

    def test_an_estimate_is_marked_wherever_it_appears(self):
        self.keep(kind="avoided", what="Skip Multi-AZ", rejected_monthly=500.0, baseline_monthly=None)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        row = self.section(decisions.check(), "s-dec")["rows"][0]
        self.assertEqual(self.text(row["impact"]), "~$470.00 avoided")
        self.assertTrue(row["impact"][0]["est"] and row["compare"][1]["est"] and row["fork"]["est"])
        self.assertEqual(row["fork"]["gap_text"], "~$470.00 never billed")

    def test_could_have_been_moves_with_usage(self):
        self.priced()
        self.keep(kind="avoided", what="Use Haiku", block="aws_bedrock_inference_profile.chat", instead="Claude Sonnet 4.5",
                  instead_source="AWS price list, read Oct 3", instead_ratio=3.0, rejected_monthly=19.8, baseline_monthly=6.6)
        self.blocks(chat_block(days={"2026-10-02": 0.5, "2026-10-03": 0.5}))
        self.facts()
        record = decisions.check()["records"][0]
        self.assertEqual((record["actual_monthly"], record["instead_monthly"], record["counted_monthly"]), (15.0, 45.0, 30.0))

    def test_an_avoided_estimate_counts_while_its_block_is_on_the_bill(self):
        with_review(self.keep(kind="avoided", what="Skip Multi-AZ", rejected_monthly=500.0, baseline_monthly=None), "2026-10-02")
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        result = decisions.check()
        row = self.section(result, "s-dec")["rows"][0]
        self.assertNotIn("expired", row)
        self.assertEqual([a["act"] for a in row["actions"]][:1], ["change"])
        self.assertNotIn("reconfirm", [a["act"] for a in row["actions"]])
        self.assertEqual(result["totals"]["avoided_monthly"], 470.0)

    def test_a_kind_that_points_the_other_way_is_flagged(self):
        self.keep(kind="accepted", baseline_monthly=10.0, expected_monthly=5.0)
        self.blocks(db_block())
        self.facts()
        row = self.section(decisions.check(), "s-dec")["rows"][0]
        self.assertEqual(row["flags"], ["Expected cost goes from $10.00 to $5.00. By direction this reads as Saved, not Accepted."])
        self.assertIn("Check", [m["t"] for m in row["meta"]])

    def test_a_reason_drafted_by_dif_is_flagged(self):
        self.keep(why_by="dif")
        self.blocks(db_block())
        self.facts()
        self.assertIn(page.DRAFTED, self.section(decisions.check(), "s-dec")["rows"][0]["flags"])

    def test_a_move_with_no_decision_is_listed_only_past_the_threshold(self):
        self.blocks(db_block(now=10.10, before=10.0), db_block(address="aws_db_instance.small", key="k2", name="small", now=10.04, before=10.0))
        self.facts()
        result = decisions.check()
        rows = self.section(result, "s-moves")["rows"]
        self.assertEqual([(r["title"], self.text(r["impact"]), self.text(r["compare"])) for r in rows], [("db", "+$0.10", "$10.10, was $10.00")])
        self.assertEqual(result["lens"]["main.tf::aws_db_instance::db"], "Moved +$0.10/mo, no decision")
        self.assertEqual([a["act"] for a in rows[0]["actions"]], ["decide", "why", "open"])

    def test_the_threshold_is_a_setting(self):
        config.write_json({"stacks": [{"name": "s", "root": self.repo}], "materiality_30d": 1.0}, "config.json")
        self.blocks(db_block(now=10.5, before=10.0))
        self.facts()
        self.assertIsNone(self.section(decisions.check(), "s-moves"))

    def test_blocks_that_stopped_billing_together_are_one_event(self):
        gone = [db_block(address=f"aws_kms_key.k{i}", key=f"k{i}", name=f"k{i}", now=0.01, before=0.30, last_day="2026-09-10") for i in range(3)]
        self.blocks(*gone, db_block())
        self.facts()
        rows = self.section(decisions.check(), "s-moves")["rows"]
        self.assertEqual([(r["title"], self.text(r["impact"]), self.text(r["compare"])) for r in rows], [("s stopped billing", "−$0.90", "$0.00, was $0.90")])
        self.assertEqual(rows[0]["meta"][0]["t"], "3 blocks")

    def test_the_example_shows_only_while_nothing_is_avoided(self):
        self.priced()
        self.blocks(chat_block())
        self.facts()
        row = self.section(decisions.check(), "g-example")["rows"][0]
        self.assertEqual((row["title"], self.text(row["impact"]), row["open"]), ("Claude Haiku 4.5 instead of Claude Sonnet 4.5", "~$13.20 avoided", True))
        self.keep(kind="avoided", what="Skip Multi-AZ", rejected_monthly=500.0, baseline_monthly=None)
        self.assertIsNone(self.section(decisions.check(), "g-example"))

    def test_estimates_are_checked_once_a_decision_has_30_billed_days(self):
        self.keep(kind="saved", date="2026-08-01", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={f"2026-09-{d}": 1.0 for d in range(20, 31)} | {"2026-10-01": 1.0, "2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        result = decisions.check()
        self.assertEqual((result["accuracy"], result["misses"]), ("±25%", [-25.0]))
        row = self.section(result, "s-acc")["rows"][0]
        self.assertEqual((self.text(row["impact"]), self.text(row["compare"]), row["dots"]), ("±25%", "typical miss, 1 checked", [-25.0]))

    def test_a_decision_younger_than_30_days_is_not_checked_yet(self):
        self.keep(kind="saved", baseline_monthly=100.0, expected_monthly=40.0)
        self.blocks(db_block(days={"2026-10-02": 1.0, "2026-10-03": 1.0}))
        self.facts()
        row = self.section(decisions.check(), "s-acc")["rows"][0]
        self.assertEqual((self.text(row["impact"]), row["say"]), ("Not checked yet", "Checked once a decision has 30 billed days."))

    def test_a_page_is_one_portable_file_with_no_local_path(self):
        self.keep()
        self.blocks(db_block(now=10.5, before=10.0, key=os.path.join(self.repo, "main.tf") + "::x::y"))
        self.facts()
        page_html = report.render(decisions.check())
        self.assertNotRegex(page_html, r'(src|href)="(https?:)?//')
        self.assertIn("@font-face", page_html)
        self.assertNotIn(self.tmp.name, page_html)

    def test_bill_text_stays_text(self):
        self.keep(what="<img src=x onerror=alert(1)>", why="</script><script>alert(1)</script>")
        self.blocks(db_block())
        self.facts()
        page_html = report.render(decisions.check())
        self.assertNotIn("<img src=x", page_html)
        self.assertNotIn("</script><script>alert", page_html)

    def test_row_actions_show_only_in_the_editor(self):
        self.assertIn("[data-act]{display:none!important}.in-editor .acts [data-act]", report.PAGE_CSS)

    def test_a_report_from_another_version_is_redrawn(self):
        self.keep()
        self.blocks(db_block())
        self.facts()
        decisions.check()
        self.assertFalse(report.is_current())
        report.build()
        self.assertTrue(report.is_current())
        with open(config.path("report.html"), encoding="utf-8") as fh:
            old = fh.read().replace(f'content="{dif_devtools.__version__}"', 'content="0.3.1"')
        with open(config.path("report.html"), "w", encoding="utf-8") as fh:
            fh.write(old)
        self.assertFalse(report.is_current())

    def test_a_masked_copy_says_so(self):
        self.keep()
        self.blocks(db_block())
        self.facts()
        self.assertIn('<span class="dif-tag">Masked</span>', report.render(decisions.check(), masked=True))


def stepped(levels, as_of="2026-10-03", held=60):
    """A daily cost, oldest first: each (days, cost a day) in turn, ending on as_of. Days not listed are at zero."""
    x = [v for days, v in levels for _ in range(days)]
    end = date.fromisoformat(as_of)
    return {(end - timedelta(days=len(x) - 1 - i)).isoformat(): v for i, v in enumerate(x) if v} if len(x) <= held else None


class Detector(unittest.TestCase):
    """A week's typical day against the four weeks before it: raised fast, quiet otherwise, and held until the cost goes back."""

    def windows(self, x, floor=0.05):
        """What the card says on each day with 60 days behind it."""
        return {t: moves.daily_move(x[t - 59:t + 1], floor) for t in range(59, len(x))}

    def test_a_flat_cost_and_a_weekly_rhythm_never_move(self):
        self.assertFalse(any(self.windows([1.0] * 120).values()))
        self.assertFalse(any(self.windows(([1.0] * 5 + [0.4] * 2) * 20).values()), "weekends cost less every week: that's normal")

    def test_a_step_is_raised_on_its_fourth_day_with_the_day_it_began(self):
        x = [1.0] * 70 + [2.0] * 30
        cards = self.windows(x)
        self.assertEqual([t for t in range(70, 74) if cards[t]], [73], "four days of seven at the new level move the middle day")
        self.assertEqual((cards[73]["start"] + 73 - 59, cards[73]["before"], cards[73]["now"]), (70, 1.0, 2.0))

    def test_it_stays_while_the_cost_holds_and_goes_when_it_goes_back(self):
        x = [1.0] * 70 + [2.0] * 20 + [1.0] * 10
        cards = self.windows(x)
        self.assertTrue(all(cards[t] and cards[t]["now"] > cards[t]["before"] for t in range(73, 93)),
                        "held after the four weeks before it stopped being normal")
        self.assertFalse(any(cards[t] and cards[t]["now"] > cards[t]["before"] for t in range(93, 100)), "back where it was")

    def test_it_goes_once_the_weeks_before_it_leave_the_days_held(self):
        x = [1.0] * 70 + [2.0] * 50
        cards = self.windows(x)
        self.assertTrue(cards[97])
        self.assertFalse(any(cards[t] for t in range(98, 120)), "27 days after it began, the weeks before it are older than 60 days")

    def test_a_spike_never_raises_a_block(self):
        x = [1.0] * 120
        x[80] = 50.0
        self.assertFalse(any(self.windows(x).values()))

    def test_a_few_days_up_and_back_reads_as_nothing(self):
        x = [1.0] * 70 + [2.0] * 5 + [1.0] * 30
        cards = self.windows(x)
        self.assertTrue(cards[77], "four of the last seven days are still up")
        self.assertFalse(any(cards[t] for t in range(78, 105)), "the weeks before the return were normal, so there's no fall")

    def test_weeks_up_and_back_reads_as_a_fall_from_those_weeks(self):
        """The weeks it was up became normal, so coming back is a fall with nothing on record: a saving someone may own."""
        x = [1.0] * 70 + [2.0] * 20 + [1.0] * 10
        fall = self.windows(x)[93]
        self.assertEqual((fall["start"] + 93 - 59, fall["before"], fall["now"]), (90, 2.0, 1.0))

    def test_a_new_cost_starts_from_nothing(self):
        cards = self.windows([0.0] * 70 + [0.5] * 20)
        self.assertEqual((cards[73]["before"], cards[73]["now"]), (0.0, 0.5))

    def test_a_move_under_the_floor_is_not_raised(self):
        self.assertFalse(any(self.windows([0.002] * 70 + [0.004] * 30, floor=0.10).values()), "6 cents a month, under 10")
        self.assertTrue(any(self.windows([0.002] * 70 + [0.004] * 30, floor=0.05).values()))

    def test_days_before_the_bill_began_are_not_read_as_a_cost_starting(self):
        x = [0.0] * 40 + [1.0] * 20
        self.assertTrue(moves.daily_move(x, 0.05), "read as zeros, a bill 20 days old looks like a new cost")
        self.assertIsNone(moves.daily_move(x, 0.05, known=40), "the days before it are days nobody can see")
        self.assertIsNone(moves.daily_move([1.0] * 60, 0.05, known=26), "a bill 34 days old is a day short of the test")
        later = [0.0] * 10 + [1.0] * 40 + [2.0] * 10
        found = moves.daily_move(later, 0.05, known=10)
        self.assertEqual((found["start"], found["before"], found["now"]), (50, 1.0, 2.0), "a bill 50 days old is read from its start")

    def test_a_fee_billed_once_a_month_counts_as_it_changed(self):
        flat = stepped([(60, 1.0)])
        found = moves.move({"days": flat, "monthly_30d": 1.0, "monthly_prior_30d": 0.0}, date(2026, 10, 3), 60, 0.05)
        self.assertEqual(found, {"before": 30.0, "now": 31.0, "since": None})
        self.assertIsNone(moves.move({"days": flat, "monthly_30d": 1.0, "monthly_prior_30d": 1.0}, date(2026, 10, 3), 60, 0.05))

    def test_a_fee_is_not_new_when_the_30_days_before_predate_the_bill(self):
        block = {"days": stepped([(40, 1.0)]), "monthly_30d": 1.0, "monthly_prior_30d": 0.0, "bill_from": "2026-08-25"}
        self.assertIsNone(moves.move(block, date(2026, 10, 3), 60, 0.05))
        self.assertIsNotNone(moves.move(dict(block, bill_from="2026-08-05"), date(2026, 10, 3), 60, 0.05))

    def test_facts_from_an_older_engine_use_30_days_against_30(self):
        block = {"days": stepped([(14, 1.0)]), "effective_30d": 12.0, "prior_30d": 10.0}
        self.assertEqual(moves.move(block, date(2026, 10, 3), 14, 0.05), {"before": 10.0, "now": 12.0, "since": None})


class Moves(Home):
    """A move with no decision, on both pages and in the editor, from the days the facts hold."""

    WINDOW = {"from": "2026-09-04", "to": "2026-10-03", "daily_days": 60}

    def test_a_move_says_before_and_now_a_month_and_the_day_it_began(self):
        self.blocks(db_block(now=45.0, before=30.0, service_category="Databases", days=stepped([(46, 1.0), (14, 2.0)])), window=self.WINDOW)
        self.facts()
        result = decisions.check()
        row = self.section(result, "s-moves")["rows"][0]
        self.assertEqual((self.text(row["impact"]), self.text(row["compare"])), ("+$30.00", "$60.00, was $30.00"))
        self.assertEqual(self.section(result, "s-moves")["note"], "last week vs the 4 weeks before it moved")
        self.assertEqual(result["lens"]["main.tf::aws_db_instance::db"], "Moved +$30.00/mo, no decision")
        moved = next(c for c in result["review"]["sections"][0]["rows"] if c.get("none"))
        self.assertEqual(self.text(moved["result"]), "Up $30.00 a month")
        self.assertEqual([(r["k"], r["t"]) for r in moved["bars"]["rows"]], [("Before Sep 20", "$30.00"), ("Now", "$60.00")])
        self.assertEqual(moved["foot"]["when"], "Sep 20")

    def test_a_cost_that_went_back_is_not_listed_though_the_30_day_totals_differ(self):
        self.blocks(db_block(now=30.0, before=40.0, days=stepped([(40, 1.0), (10, 2.0), (10, 1.0)])), window=self.WINDOW)
        self.facts()
        self.assertIsNone(self.section(decisions.check(), "s-moves"))

    def test_a_bill_weeks_old_raises_nothing(self):
        """A first install often has an export a few weeks old: every resource on it would otherwise read as a new cost."""
        res = {"id": "db-orders-1", "account": "acct", "service": "AmazonRDS", "cost_30d": 20.0, "effective_30d": 20.0, "effective_prior_30d": 0.0,
               "months": {"2026-09": 17.0, "2026-10": 3.0}, "days": stepped([(20, 1.0)]), "lines": []}
        index = blocks.Index()
        index.add_stack({"name": "s", "root": self.repo}, state(resource("aws_db_instance", "db", id="db-orders-1")))
        joined = blocks.join({"window": dict(self.WINDOW, bills_from={"acct": "2026-09-14"}), "resources": [res], "without_id": []}, index)
        found = next(b for b in joined[0]["blocks"] if b["status"] == "billed")
        self.assertEqual(found["bill_from"], "2026-09-14")
        self.facts()
        self.blocks(dict(found, bill_from=None), window=self.WINDOW)
        self.assertIsNotNone(self.section(decisions.check(), "s-moves"), "read as zeros, the bill's first day is a new cost")
        self.blocks(found, window=self.WINDOW)
        self.assertIsNone(self.section(decisions.check(), "s-moves"))

    def test_a_spike_is_not_listed(self):
        days = stepped([(60, 1.0)])
        days["2026-09-30"] = 40.0
        self.blocks(db_block(now=69.0, before=30.0, days=days), window=self.WINDOW)
        self.facts()
        self.assertIsNone(self.section(decisions.check(), "s-moves"))

    def test_now_reads_only_its_own_14_days_however_many_the_facts_hold(self):
        """Decided figures stay as they were when the facts went from 14 days to 60."""
        self.keep(kind="saved", date="2026-09-13", baseline_monthly=100.0, expected_monthly=60.0)
        figures = []
        for held in (14, 60):
            self.blocks(db_block(days=stepped([(held, 2.0)])), window=dict(self.WINDOW, daily_days=held))
            self.facts()
            record = decisions.check()["records"][0]
            figures.append((record["actual_monthly"], record["now_from"], record["now_days"]))
        self.assertEqual(figures, [(60.0, "2026-09-20", 14), (60.0, "2026-09-20", 14)])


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


class Alternatives(unittest.TestCase):
    def test_the_page_names_every_swap_the_code_prices(self):
        with open(os.path.join(ROOT, "docs", "alternatives.md")) as fh:
            page = fh.read()
        rows = {line.split("|")[1].strip() for line in page.split("\n") if line.startswith("| ") and not line.startswith("| Swap")}
        self.assertEqual(rows, {rule["name"] for rule in prices.rules()["rules"]})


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
        self.assertEqual(found, (os.path.join(self.root, "modules", "db", "main.tf"), 2))

    def test_cost_lands_on_the_owner_not_a_block_that_references_it(self):
        index = self.index(resource("aws_s3_object", "file", bucket="my-log-bucket", id="my-log-bucket/k"),
                           resource("aws_s3_bucket", "logs", bucket="my-log-bucket", id="my-log-bucket", arn="arn:aws:s3:::my-log-bucket"))
        result, _ = blocks.join({"window": {}, "resources": [billed("my-log-bucket", service_category="Storage")], "without_id": []}, index)
        hit = next(b for b in result["blocks"] if b["status"] == "billed")
        self.assertEqual((hit["type"], hit["service_category"]), ("aws_s3_bucket", "Storage"), "the bill's FOCUS category rides on the block")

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
                                       "service": "AmazonRDS", "status": "billed"} for a in addresses]}, "blocks.json")
        config.write_json({"as_of": as_of}, "facts.json")

    def add(self, **fields):
        base = {"kind": "saved", "what": "Resize db", "who": "a", "team": "payments", "block": self.DB, "file": "main.tf", "date": "2026-10-01",
                "baseline_monthly": 100.0, "expected_monthly": 40.0}
        base.update(fields)
        return decisions.write(self.folder, base, fields.get("why", "It was oversized."))

    def decide(self, what="Resize db", kind="saved", **extra):
        return decisions.record(self.folder, kind, what, "Too big.", self.DB, **extra)

    def test_a_record_reads_back_as_written(self):
        with open(self.add()) as fh:
            parsed = decisions.parse(fh.read())
        self.assertEqual((parsed["kind"], parsed["expected_monthly"], parsed["why"]), ("saved", 40.0, "It was oversized."))

    def test_a_record_never_holds_a_local_path(self):
        file = decisions.record(self.folder, "saved", "x", "y", self.DB, file=os.path.join(self.repo, "stack", "main.tf"))
        with open(file) as fh:
            self.assertIn("file: stack/main.tf", fh.read())

    def _link(self, target, link):
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            self.skipTest("this system can't make links")

    def test_a_record_that_is_a_link_is_never_read_or_written(self):
        # Security audit 2, E4: a repo could commit decisions/<block>.md as a link to ~/.bashrc and have Record overwrite it.
        outside = os.path.join(self.tmp.name, "outside.txt")
        with open(outside, "w") as fh:
            fh.write("someone else's file\n")
        os.makedirs(self.folder)
        self._link(outside, os.path.join(self.folder, decisions.file_name(self.DB)))
        with self.assertRaises(SystemExit):
            decisions.draft(self.folder, "saved", "Resize db", "Too big.", self.DB)
        with self.assertRaises(SystemExit):
            self.decide(reviewed="anything")
        with self.assertRaises(SystemExit):
            self.add()
        with open(outside) as fh:
            self.assertEqual(fh.read(), "someone else's file\n")
        self.assertEqual(decisions.load_all(config.load()), [])

    def test_a_linked_decisions_folder_is_refused(self):
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(elsewhere)
        self._link(elsewhere, self.folder)
        with self.assertRaises(SystemExit):
            self.decide()
        self.assertEqual(os.listdir(elsewhere), [])
        with open(os.path.join(elsewhere, decisions.file_name(self.DB)), "w") as fh:
            fh.write("---\nkind: saved\nwhat: planted\nblock: aws_db_instance.db\ndate: 2026-10-01\n---\n\nx\n")
        self.assertEqual(decisions.load_all(config.load()), [])

    def test_a_real_record_beside_a_linked_one_still_reads(self):
        self.add()
        self.assertEqual([r["what"] for r in decisions.load_all(config.load())], ["Resize db"])

    def test_one_file_per_block_named_after_it(self):
        self.assertEqual(decisions.file_name("aws_kms_key.k"), "aws_kms_key-k.md")
        self.assertEqual(decisions.file_name('module.a["x"].b[0].aws_kms_key.k'), "module-a-b-aws_kms_key-k.md")

    def test_a_terraform_gitignore_can_not_hide_a_record(self):
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        with open(os.path.join(self.repo, ".gitignore"), "w") as fh:
            fh.write("*.tfstate\n*.tfstate.*\n*.tfvars\n")
        plan = decisions.draft(self.folder, "accepted", "Keep it", "Needed.", "aws_s3_bucket.tfstate")
        self.assertEqual(os.path.basename(plan["path"]), "aws_s3_bucket-tfstate.md")
        self.assertFalse(plan["ignored"])

    def test_a_record_git_would_ignore_is_flagged(self):
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        with open(os.path.join(self.repo, ".gitignore"), "w") as fh:
            fh.write("decisions/\n")
        self.assertTrue(decisions.draft(self.folder, "accepted", "Keep it", "Needed.", self.DB)["ignored"])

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
        reviewed = decisions.draft(self.folder, "saved", "New", "Why.", self.DB)["sha"]
        with open(path, "a") as fh:
            fh.write("A hand edit.\n")
        with self.assertRaises(SystemExit):
            self.decide("New", reviewed=reviewed)

    def test_the_preview_is_what_gets_written_and_writes_nothing(self):
        plan = decisions.draft(self.folder, "saved", "Resize db", "Too big.", self.DB)
        self.assertEqual((plan["before"], os.path.exists(self.folder)), ("", False))
        with open(self.decide(reviewed=plan["sha"])) as fh:
            self.assertEqual(fh.read(), plan["after"])

    def test_rewording_keeps_the_date_and_baseline_and_a_new_decision_restarts_them(self):
        self.add(date="2026-01-01", baseline_monthly=70.0)
        self.bill("2026-10-03", {}, month_cost=500.0)
        kept = decisions.draft(self.folder, "saved", "Resize db", "Better reason.", self.DB)
        self.assertEqual((kept["fields"]["date"], kept["fields"]["baseline_monthly"]), ("2026-01-01", 70.0))
        fresh = decisions.draft(self.folder, "accepted", "Keep it big", "Launch.", self.DB)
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
            text = decisions.render({"kind": "saved", "what": "Resize", "block": self.DB, "file": "main.tf", "date": day,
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
            decisions.record(self.folder, "saved", "x", "y", "")
        with self.assertRaises(SystemExit):
            decisions.record(self.folder, "saved", "x", "  ", self.DB)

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

    def test_avoided_keeps_counting_past_a_review_date_in_an_old_record(self):
        with_review(self.add(kind="avoided", rejected_monthly=500.0), "2026-10-02")
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        result = decisions.check()
        self.assertEqual(result["totals"]["avoided_monthly"], 470.0)
        self.assertEqual(result["records"][0]["status"], "Estimate, chosen option on the bill")

    def test_avoided_needs_an_option_dif_could_price(self):
        self.bill("2026-10-03", {}, month_cost=42.0)
        with self.assertRaises(SystemExit) as caught:
            decisions.record(self.folder, "avoided", "x", "y", self.DB)
        self.assertIn("can't price another option", str(caught.exception))

    def test_a_person_never_types_a_number(self):
        self.bill("2026-10-03", {}, month_cost=42.0)
        fields = decisions.draft(self.folder, "accepted", "Keep it", "Needed.", self.DB)["fields"]
        self.assertEqual((fields["baseline_monthly"], fields["expected_monthly"], fields["rejected_monthly"]), (42.0, 42.0, None))

    def test_an_edit_makes_the_setting_it_replaced_the_option_not_taken(self):
        self.bill("2026-10-03", {}, month_cost=10.0)
        plan = decisions.draft(self.folder, "saved", "Move to gp3", "Cheaper.", self.DB, edit={"setting": "type", "was": '"gp2"', "now": '"gp3"'})
        f = plan["fields"]
        self.assertEqual((f["instead"], f["rejected_monthly"], f["instead_source"]), ("gp2, the setting it replaced", 10.0, "Bill before the change"))

    def test_the_option_dif_priced_is_the_option_not_taken(self):
        get, _ = list_prices()
        chat = chat_block(key="main.tf::aws_bedrock_inference_profile::chat")
        config.write_json({"blocks": [chat], "window": {}}, "blocks.json")
        prices.refresh([chat], "p", {}, get=get, today=date(2026, 10, 3))
        plan = decisions.draft(self.folder, "avoided", "Use Haiku", "Good enough.", "aws_bedrock_inference_profile.chat")
        f = plan["fields"]
        self.assertEqual((f["instead"], f["rejected_monthly"], f["instead_ratio"], plan["fork"]["suggested"]), ("Claude Sonnet 4.5", 19.8, 3.0, "avoided"))
        both = card.fork(os.path.join(self.repo, "main.tf"), "aws_bedrock_inference_profile.chat")
        self.assertEqual((both["instead"]["label"], both["instead"]["figure"], both["now"], both["gap"], both["suggested"]),
                         ("Claude Sonnet 4.5", "~$19.80/mo", "$6.60/mo on the bill", "~$13.20 less", "avoided"))

    def test_a_decision_is_written_with_no_review_date(self):
        with_review(self.add(kind="avoided", rejected_monthly=500.0), "2026-10-02", reconfirmed="2026-10-03")
        plan = decisions.draft(self.folder, "avoided", "Resize db", "Still true.", self.DB)
        self.assertNotIn("review:", plan["after"])
        self.assertNotIn("reconfirmed:", plan["after"])
        self.assertEqual(plan["fields"]["rejected_monthly"], 500.0, "rewording keeps the fork")
        with self.assertRaises(TypeError):
            decisions.draft(self.folder, "avoided", "Resize db", "Still true.", self.DB, review="2027-04-01")

    def test_credit_rolls_up_by_team(self):
        self.add()
        self.bill("2026-10-03", {"2026-10-02": 1.0, "2026-10-03": 1.0})
        self.assertEqual(decisions.check()["by_team"]["payments"]["saved"], 70.0)

    def test_the_estimate_track_record_comes_from_the_bill(self):
        self.add(date="2026-09-01")
        self.bill("2026-10-03", {f"2026-09-{d}": 1.0 for d in range(20, 31)} | {"2026-10-01": 1.0, "2026-10-02": 1.0, "2026-10-03": 1.0})
        result = decisions.check()
        self.assertEqual((result["accuracy"], result["accuracy_count"]), ("±25%", 1))


class OneConfig(Home):
    """A machine set up before 0.6 had two configs. They fold into one, and nothing pulled is lost."""

    def test_two_configs_fold_into_one_and_both_are_kept_as_backups(self):
        config.write_json({"title": "Cloud spend", "engine": "/x/dif.py", "stacks": [{"name": "s", "root": self.repo}],
                           "exports": [{"name": "9012", "profile": "p", "s3": "s3://b/x/data/"},
                                       {"name": "only-devtools", "profile": "p", "s3": "s3://c/y/data/"}]}, "config.json")
        config.write_json({"title": "Cloud consumption", "currency": "CAD", "calendar": {"week_starts": "Friday"},
                           "bills": [{"name": "AWS 9012", "folder": "~/.dif/bills/9012", "aws_s3": "s3://b/x/data/", "profile": "p"},
                                     {"name": "GCP g", "folder": "~/.dif/bills/gcp-g", "bigquery": "g.d.t"}],
                           "identities": [{"cloud": "AWS", "profile": "p"}]}, "report", "config.json")
        self.assertIn("folded 3 bills", config.migrate())
        cfg = config.load()
        self.assertNotIn("exports", cfg)
        # A DevTools-only export keeps the folder DevTools pulled it into: bills/<name> in the DIF folder.
        self.assertEqual([b["folder"] for b in cfg["bills"]], ["~/.dif/bills/9012", "~/.dif/bills/gcp-g", "bills/only-devtools"])
        self.assertEqual((cfg["title"], cfg["report_title"], cfg["currency"]), ("Cloud spend", "Cloud consumption", "CAD"))
        self.assertEqual(cfg["stacks"], [{"name": "s", "root": self.repo}])
        self.assertFalse(os.path.exists(config.path("report", "config.json")))
        self.assertTrue(os.path.exists(config.path("report", config.BACKUP)))
        self.assertTrue(os.path.exists(config.path(config.BACKUP)))
        self.assertIsNone(config.migrate())

    def test_one_export_listed_by_both_tools_is_one_bill_whatever_its_folder_says(self):
        config.write_json({"stacks": [], "exports": [{"name": "9012", "profile": "p", "s3": "s3://b/x/data/"}]}, "config.json")
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        config.write_json({"bills": [{"name": "AWS 9012", "folder": elsewhere, "aws_s3": "s3://b/x/data", "profile": "p"}]},
                          "report", "config.json")
        config.migrate()
        cfg = config.load()
        self.assertEqual(len(cfg["bills"]), 1)
        cfg["bills"].append(dict(cfg["bills"][0], name="copy", folder="bills/copy"))
        for bill in cfg["bills"]:
            os.makedirs(config.bill_folder(bill), exist_ok=True)
            open(os.path.join(config.bill_folder(bill), "x.parquet"), "w").close()
        self.assertEqual(len(config.bill_folders(cfg)), 1, "a bill listed twice is read once")

    def test_a_new_machine_has_nothing_to_fold(self):
        self.assertIsNone(config.migrate())


class SignIns(unittest.TestCase):
    """Check setup's sign-in rows, with a stand-in for the CLIs: no cloud is called."""

    def _rows(self, answers, bills, which=lambda tool: "/bin/" + tool):
        calls = []

        def run(command, env=None, keep_output=True):
            calls.append((command, (env or {}).get("AWS_PROFILE"), keep_output))
            return answers[command[0] + " " + command[1]]
        return devtools.sign_ins({"bills": bills}, run=run, which=which), calls

    def test_each_aws_profile_a_bill_uses_is_checked_and_an_expired_sso_says_how_to_renew(self):
        answers = {"aws sts": (255, "", "Error when retrieving token from sso: Token has expired and refresh failed")}
        rows, calls = self._rows(answers, [{"name": "a", "aws_s3": "s3://b/x/", "profile": "prod"},
                                           {"name": "b", "aws_s3": "s3://c/y/", "profile": "prod"}])
        self.assertEqual(len(calls), 1, "one profile, checked once")
        self.assertEqual(calls[0][1], "prod")
        self.assertEqual(rows, [("AWS profile prod", False, "not signed in", "Sign in again: aws sso login --profile prod")])

    def test_signed_in_clouds_say_who(self):
        answers = {"aws sts": (0, "123456789012", ""), "az account": (0, "2026-11-06 10:00:00", ""), "gcloud auth": (0, "", ""),
                   "gcloud config": (0, "me@example.com", "")}
        answers["az account"] = (0, "me@example.com", "")
        rows, calls = self._rows(answers, [{"aws_s3": "s3://b/x/", "profile": "p"}, {"azure": {"account": "s"}},
                                           {"bigquery": "p.d.gcp_billing_export_v1_X"}])
        self.assertEqual(rows[0], ("AWS profile p", True, "signed in, account 123456789012", ""))
        self.assertEqual(rows[1][:2], ("Azure", True))
        self.assertEqual(rows[2], ("GCP", True, "signed in as me@example.com", ""))
        token_call = [c for c in calls if c[0][:3] == ["gcloud", "auth", "print-access-token"]][0]
        self.assertFalse(token_call[2], "the token gcloud prints is never kept")
        expiry = [c for c in calls if c[0][:3] == ["az", "account", "get-access-token"]][0][0]
        self.assertIn("expiresOn", expiry, "Azure is asked only for when its token expires, never the token")

    def test_azure_not_signed_in_says_az_login(self):
        rows, _ = self._rows({"az account": (1, "", "Please run 'az login' to setup account.")}, [{"azure": {"account": "s"}}])
        self.assertEqual(rows, [("Azure", False, "not signed in", "Sign in: az login")])

    def test_with_no_bills_yet_every_cloud_whose_cli_is_here_is_checked(self):
        rows, _ = self._rows({"gcloud auth": (1, "", "x")}, [], which=lambda tool: "/bin/gcloud" if tool == "gcloud" else None)
        self.assertEqual([r[0] for r in rows], ["GCP"])


class Currency(unittest.TestCase):
    def _command(self, cfg):
        from dif_devtools import update
        seen = []
        real = update.subprocess.run
        update.subprocess.run = lambda command, **kw: seen.append(command)
        try:
            update.facts(["/bills/aws", "/bills/azure"], cfg, "/engine/dif.py")
        finally:
            update.subprocess.run = real
        return seen[0]

    def test_update_reads_every_bill_in_usd_unless_the_config_says_otherwise(self):
        command = self._command({})
        self.assertEqual(command[command.index("--currency") + 1], "USD")
        self.assertIn("/bills/azure", command)
        command = self._command({"currency": "CAD"})
        self.assertEqual(command[command.index("--currency") + 1], "CAD")


class Stacks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def folder(self, name, files):
        path = os.path.join(self.tmp.name, *name.split("/"))
        os.makedirs(path, exist_ok=True)
        for file, text in files.items():
            with open(os.path.join(path, file), "w") as fh:
                fh.write(text)
        return path

    def test_backends_and_state_files_make_stacks_and_modules_dont(self):
        s3 = self.folder("web", {"main.tf": 'terraform {\n  backend "s3" {\n    bucket = "tf"\n    key    = "web/terraform.tfstate"\n'
                                            '    region = "us-east-1"\n  }\n}\n'})
        local = self.folder("db", {"main.tf": 'resource "aws_db_instance" "d" {}\n', "terraform.tfstate":
                                   json.dumps({"resources": [{"mode": "managed", "instances": [{}]}, {"mode": "data", "instances": [{}]}]})})
        self.folder("db/modules/net", {"main.tf": 'variable "x" {}\n'})
        self.folder("gcs", {"main.tf": 'terraform {\n  backend "gcs" {\n    bucket = "b"\n  }\n}\n'})
        self.folder("app/.terraform/modules/x", {"main.tf": 'terraform {\n  backend "s3" {\n bucket = "z"\n key = "k"\n }\n}\n'})
        self.folder("ref", {"main.tf": 'data "terraform_remote_state" "x" {\n  backend = "s3"\n}\n'})
        found = stacks.find([self.tmp.name])
        by_name = {s["name"]: s for s in found["stacks"]}
        self.assertEqual(sorted(by_name), ["db", "web"])
        self.assertEqual(by_name["web"]["s3_state"], "s3://tf/web/terraform.tfstate")
        self.assertEqual(by_name["db"]["root"], local)
        self.assertEqual(stacks.resources(by_name["db"]), 1)
        self.assertEqual(len(found["notes"]), 1)
        self.assertIn("gcs backend", found["notes"][0])

    def test_s3_state_with_no_profile_gets_the_first_profile_that_can_read_it(self):
        found = [{"name": "web", "root": "/r", "s3_state": "s3://tf/k"}, {"name": "x", "root": "/x", "s3_state": "s3://no/k"}]
        stacks.pick_profiles(found, ["a", "b"], can_read=lambda uri, p: uri == "s3://tf/k" and p == "b")
        self.assertEqual(found[0]["profile"], "b")
        self.assertIn("No AWS profile", found[1]["unreadable"])

    def test_a_stack_already_in_the_config_keeps_its_team_and_product(self):
        web = self.folder("web", {"main.tf": "", "terraform.tfstate": "{}", "terraform.tfstate.backup": "{}"})
        db = self.folder("db", {"main.tf": ""})
        cfg = {"stacks": [{"name": "Platform", "root": web, "state": "terraform.tfstate.backup", "team": "platform"}]}
        done = stacks.merge(cfg, [{"name": "web", "root": web, "state": "terraform.tfstate", "known": True, "resources": 0},
                                  {"name": "db", "root": db, "state": "terraform.tfstate", "resources": 3}])
        self.assertEqual(done, {"added": ["db"], "kept": ["web"], "moved": [], "removed": []})
        self.assertEqual(cfg["stacks"][0], {"name": "Platform", "root": web, "state": "terraform.tfstate.backup", "team": "platform"})
        self.assertEqual(cfg["stacks"][1], {"name": "db", "root": db, "state": "terraform.tfstate"})

    def test_connect_removes_a_stack_whose_folder_is_gone(self):
        here = self.folder("examples/azure", {"main.tf": "", "terraform.tfstate": "{}"})
        gone = os.path.join(self.tmp.name, "stacks", "azure")
        cfg = {"stacks": [{"name": "azure", "root": gone, "state": "terraform.tfstate"}]}
        done = stacks.merge(cfg, [{"name": "azure", "root": here, "state": "terraform.tfstate"}])
        self.assertEqual(done, {"added": ["azure"], "kept": [], "moved": [], "removed": ["azure"]})
        self.assertEqual([s["root"] for s in cfg["stacks"]], [here])
        self.assertEqual(stacks.merge(cfg, []), {"added": [], "kept": [], "moved": [], "removed": []})
        self.assertEqual([s["root"] for s in cfg["stacks"]], [here])

    def test_connect_reads_state_from_where_it_moved_and_keeps_the_rest(self):
        # Moving to S3 leaves the old local file behind; DIF must stop reading it.
        web = self.folder("web", {"main.tf": "", "terraform.tfstate": "{}"})
        db = self.folder("db", {"main.tf": "", "now.tfstate": "{}"})
        cfg = {"stacks": [{"name": "Web", "root": web, "state": "terraform.tfstate", "team": "web", "product": "Site"},
                          {"name": "DB", "root": db, "state": "terraform.tfstate", "team": "data"}]}
        done = stacks.merge(cfg, [{"name": "web", "root": web, "s3_state": "s3://tf/web", "profile": "p"},
                                  {"name": "db", "root": db, "state": "now.tfstate"}])
        self.assertEqual(done["moved"], ["Web", "DB"])
        self.assertEqual(cfg["stacks"][0], {"name": "Web", "root": web, "s3_state": "s3://tf/web", "profile": "p", "team": "web", "product": "Site"})
        self.assertEqual(cfg["stacks"][1], {"name": "DB", "root": db, "state": "now.tfstate", "team": "data"})
        back = stacks.merge(cfg, [{"name": "web", "root": web, "state": "terraform.tfstate"}])
        self.assertEqual(back["moved"], ["Web"])
        self.assertEqual(cfg["stacks"][0], {"name": "Web", "root": web, "state": "terraform.tfstate", "team": "web", "product": "Site"})


class LeftOut(Home):
    """A stack whose state isn't where the config says: left out with why, or Update stops and says what happened."""

    def setUp(self):
        super().setUp()
        config.write_json({"as_of": "2026-10-03", "facts": {"resources": {"window": {}, "resources": [], "without_id": []},
                                                            "trends": {"months": [], "total_effective": []}}}, "facts.json")
        with open(os.path.join(self.repo, "terraform.tfstate"), "w") as fh:
            json.dump(state(resource("aws_db_instance", "db", id="db-123456")), fh)

    def connect(self, *extra):
        config.write_json({"stacks": [{"name": "s", "root": self.repo}, *extra]}, "config.json")

    def test_a_stack_whose_folder_is_gone_is_left_out_and_the_rest_build(self):
        gone = os.path.join(self.tmp.name, "stacks", "azure")
        self.connect({"name": "azure", "root": gone, "state": "terraform.tfstate"})
        result = blocks.build()
        self.assertEqual([b["address"] for b in result["blocks"]], ["aws_db_instance.db"])
        (left,) = result["left_out"]
        self.assertIn(f"Its folder is gone: {gone}.", left["why"])
        self.assertTrue(blocks.said(left).startswith("stacks: azure is left out. "))
        self.assertIn("Press Connect", left["why"])
        self.assertEqual(config.read_json("blocks.json")["left_out"], result["left_out"])

    def test_a_folder_with_no_state_is_left_out(self):
        empty = os.path.join(self.tmp.name, "new")
        os.makedirs(empty)
        self.connect({"name": "new", "root": empty})
        (left,) = blocks.build()["left_out"]
        self.assertIn("There's no state at", left["why"])

    def test_state_that_cant_be_read_stops_update_with_what_happened(self):
        self.connect({"name": "Landing page", "root": self.repo, "s3_state": "s3://tf/lp", "profile": "web"})
        real = blocks.subprocess.run
        blocks.subprocess.run = lambda *a, **kw: subprocess.CompletedProcess(a, 1, "", "\nError when retrieving token from sso: Token has expired\n")
        try:
            with self.assertRaises(SystemExit) as stop:
                blocks.build()
        finally:
            blocks.subprocess.run = real
        text = str(stop.exception)
        self.assertIn("Landing page at s3://tf/lp with profile web: Error when retrieving token from sso", text)
        self.assertIn("aws sso login --profile web, then press Update", text)

    def test_a_state_file_that_isnt_json_stops_update(self):
        with open(os.path.join(self.repo, "terraform.tfstate"), "w") as fh:
            fh.write("{")
        self.connect()
        with self.assertRaises(SystemExit) as stop:
            blocks.build()
        self.assertIn("isn't a Terraform state", str(stop.exception))


class Checks(Home):
    def test_each_bill_says_how_its_last_pull_went(self):
        config.write_json({"stacks": [], "bills": [{"name": "AWS 9012", "folder": "~/x", "aws_s3": "s3://b/x/data/"},
                                                   {"name": "Azure e", "folder": "~/y", "azure": {"account": "st"}},
                                                   {"name": "GCP g", "folder": "~/z", "bigquery": "g.d.t"}]}, "config.json")
        config.write_json({"bills": [
            {"name": "AWS 9012", "ok": False, "error": "The AWS sign-in has expired. Sign in again: aws sso login", "has_files": True},
            {"name": "Azure e", "ok": True, "note": "the export hasn't delivered a run yet", "has_files": False}]}, "pulls.json")
        rows = {r["name"]: r for r in devtools.checks() if r["area"] == "Bills"}
        self.assertIs(rows["AWS 9012"]["ok"], False)
        self.assertIn("aws sso login", rows["AWS 9012"]["fix"])
        self.assertIn("using what's held", rows["AWS 9012"]["text"])
        self.assertIsNone(rows["Azure e"]["ok"])
        self.assertIn("hasn't delivered", rows["Azure e"]["text"])
        self.assertIn("press Update", rows["GCP g"]["text"])

    def test_a_stack_whose_folder_is_gone_says_so_with_its_fix(self):
        config.write_json({"stacks": [{"name": "azure", "root": os.path.join(self.tmp.name, "gone")}], "bills": []}, "config.json")
        real = devtools.sign_ins
        devtools.sign_ins = lambda cfg: []
        try:
            (row,) = [r for r in devtools.checks() if r["area"] == "Stacks"]
        finally:
            devtools.sign_ins = real
        self.assertIs(row["ok"], False)
        self.assertIn("folder is gone", row["text"])
        self.assertIn("Press Connect", row["fix"])

    def test_a_missing_aws_cli_on_windows_gets_the_powershell_lines_and_only_the_install_page_is_a_link(self):
        windows, other = devtools.install_fix("AWS", windows=True), devtools.install_fix("AWS", windows=False)
        first = windows.index("https://")
        self.assertTrue(windows[first:].startswith("https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html "))
        self.assertIn("\nirm https://awscli.amazonaws.com/v2/install.ps1 | iex\n", windows)
        self.assertIn('\n$env:Path += ";$env:LOCALAPPDATA\\Programs\\Amazon\\AWSCLIV2"\n', windows)
        self.assertTrue(windows.endswith("\naws configure\nthen press Check again."))
        self.assertNotIn("irm", other)
        self.assertNotIn("irm", devtools.install_fix("Azure", windows=True))
        config.write_json({"stacks": [], "bills": [{"name": "AWS 9012", "folder": "~/x", "aws_s3": "s3://b/x/data/"}]}, "config.json")
        real_which, real_sign_ins = devtools.cli.which, devtools.sign_ins
        devtools.cli.which, devtools.sign_ins = (lambda tool: None), (lambda cfg: [])
        try:
            (row,) = [r for r in devtools.checks() if r["name"] == "AWS CLI"]
        finally:
            devtools.cli.which, devtools.sign_ins = real_which, real_sign_ins
        self.assertEqual((row["ok"], row["fix"]), (False, devtools.install_fix("AWS")))


class BrowserStart(unittest.TestCase):
    """VS Code's processes on Windows carry __COMPAT_LAYER=DetectorsAppHealth. Edge started with it quits at once and a second
    Edge prints a moment later, so the PDF looked missing."""

    def started_env(self, layer):
        seen = []

        class Browser:
            pid = 0

            def __init__(self, args, **options):
                seen.append(options.get("env", dict(os.environ)))

            def wait(self, timeout=None):
                return 0

        real_popen, real_layer = subprocess.Popen, os.environ.get("__COMPAT_LAYER")
        subprocess.Popen, os.environ["__COMPAT_LAYER"] = Browser, layer
        try:
            report.run_browser(["browser"], timeout=5)
        finally:
            subprocess.Popen = real_popen
            if real_layer is None:
                os.environ.pop("__COMPAT_LAYER", None)
            else:
                os.environ["__COMPAT_LAYER"] = real_layer
        return seen[0]

    def test_the_app_health_layer_never_reaches_the_browser(self):
        self.assertIsNone(self.started_env("DetectorsAppHealth").get("__COMPAT_LAYER"))

    def test_any_other_layer_does(self):
        self.assertEqual(self.started_env("RunAsInvoker DetectorsAppHealth").get("__COMPAT_LAYER"), "RunAsInvoker")


if __name__ == "__main__":
    unittest.main()
