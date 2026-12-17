"""
Put billed cost on Terraform blocks: bill line, resource, block, file, owner.

State can hold secrets, so it's read in memory for ids and types only, and only those reach blocks.json.
A resource is joined to the block that owns its id, never to one that merely references it.
"""
import fnmatch
import json
import os
import re
import subprocess
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from . import cli, config

# Blocks that hold another resource's id, or configure one, and never bill by themselves.
NO_CHARGE_PREFIXES = (
    "aws_iam_", "aws_s3_bucket_", "aws_s3_object", "aws_lambda_permission", "aws_lambda_layer_version", "aws_lambda_alias",
    "aws_cloudwatch_event_", "aws_cloudwatch_metric_alarm", "aws_cloudwatch_log_stream", "aws_route_table", "aws_route53_record",
    "aws_security_group", "aws_vpc_security_group", "aws_subnet", "aws_internet_gateway", "aws_db_subnet_group", "aws_elasticache_subnet_group",
    "aws_kms_alias", "aws_secretsmanager_secret_version", "aws_secretsmanager_secret_policy", "aws_acm_certificate_validation",
    "aws_lb_listener", "aws_lb_target_group", "aws_ecs_task_definition", "aws_sns_topic_subscription", "aws_sns_topic_policy",
    "aws_cognito_user_pool_client", "aws_cognito_user_pool_domain", "aws_cloudfront_origin", "aws_cloudfront_cache_policy",
    "aws_glue_catalog_", "aws_ssm_parameter", "aws_budgets_", "aws_cur_", "aws_bcmdataexports_",
    "null_resource", "local_file", "random_", "tls_", "time_", "terraform_data", "archive_",
    "azurerm_role_", "azurerm_subnet", "azurerm_network_security_", "azurerm_resource_group", "google_project_iam", "google_service_account",
)
# Beyond `arn` and `id`, the attribute a bill uses for these types.
BILLED_AS = {"aws_s3_bucket": ("bucket",), "aws_db_instance": ("identifier",), "aws_elasticache_cluster": ("cluster_id",),
             "aws_route53_zone": ("zone_id",), "aws_ecs_cluster": ("name",), "aws_lambda_function": ("function_name",),
             "aws_eip": ("allocation_id",), "aws_rds_cluster": ("cluster_identifier",)}
ID_ATTRIBUTES = ("arn", "id", "self_link")
TEAM_TAGS = ("Team", "team", "Owner", "owner")
UNOWNED = "Unowned"
ECS_TASK = re.compile(r":task/([^/]+)/")
GCP_PREFIX = re.compile(r"^//[a-z0-9.-]+\.googleapis\.com/")


def no_charge(resource_type: str) -> bool:
    return resource_type == "aws_route" or resource_type.startswith(NO_CHARGE_PREFIXES)


def missing(stack: Dict[str, Any]) -> Optional[str]:
    """Why a stack has no state to read, or None when it has one. There's nothing to read, so it's left out and Update goes on."""
    root = stack.get("root", "")
    if not os.path.isdir(root):
        return f"Its folder is gone: {root}. It moved or was deleted. Press Connect to remove it and pick it up where it is now."
    path = os.path.join(root, stack.get("state", "terraform.tfstate"))
    if not stack.get("s3_state") and not os.path.isfile(path):
        return f"There's no state at {path} yet. Its blocks show up once it's applied, or press Connect if its state moved."
    return None


def said(left: Dict[str, Any]) -> str:
    return f"stacks: {left['name']} is left out. {left['why']}"


def read_state(stack: Dict[str, Any]) -> Dict[str, Any]:
    """Local state by path, or a remote copy streamed from S3 and never written to disk.

    State that's there but can't be read stops Update with what happened: leaving the stack out would show its decisions
    as not on the bill yet."""
    name = stack.get("name")
    if stack.get("s3_state"):
        env = dict(os.environ)
        where = stack["s3_state"] + (f" with profile {stack['profile']}" if stack.get("profile") else "")
        if stack.get("profile"):
            env["AWS_PROFILE"] = stack["profile"]
            for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_DEFAULT_PROFILE"):
                env.pop(key, None)
        try:
            out = subprocess.run(cli.command(["aws", "s3", "cp", stack["s3_state"], "-"]), env=env, capture_output=True, text=True)
        except (OSError, ValueError) as error:
            raise SystemExit(f"Couldn't read the state of {name} at {where}: {error}. Check that the AWS CLI is installed, then press Update.")
        if out.returncode:
            reason = ([l.strip() for l in (out.stderr or "").splitlines() if l.strip()] or ["the AWS CLI gave no reason"])[-1][:300]
            low = reason.lower()
            fix = (f"Sign in again with aws sso login{' --profile ' + stack['profile'] if stack.get('profile') else ''}, then press Update."
                   if "sso" in low or "expired" in low or "token" in low else "Once this sign-in can read it, press Update.")
            raise SystemExit(f"Couldn't read the state of {name} at {where}: {reason}. {fix}")
        text = out.stdout
    else:
        where = os.path.join(stack["root"], stack.get("state", "terraform.tfstate"))
        try:
            with open(where, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, ValueError) as error:
            raise SystemExit(f"Couldn't read the state of {name} at {where}: {getattr(error, 'strerror', None) or error}. "
                             "Once it can be read, press Update.")
    try:
        return json.loads(text)
    except ValueError:
        raise SystemExit(f"Couldn't read the state of {name} at {where}: it isn't a Terraform state (not valid JSON). "
                         "If Terraform is writing it right now, let it finish, then press Update.") from None


def identifiers(resource_type: str, attributes: Dict[str, Any]) -> List[str]:
    out = []
    for key in ID_ATTRIBUTES + BILLED_AS.get(resource_type, ()):
        value = attributes.get(key)
        if isinstance(value, str) and len(value) >= 6:
            out.append(value)
    return out


def _normal(value: str) -> str:
    return GCP_PREFIX.sub("", value).lower()


class Sources:
    """Where a state address lives on disk: the module directories, and the file each block is in."""

    def __init__(self, root: str):
        self.root = root
        self.dirs: Dict[str, str] = {}
        manifest = os.path.join(root, ".terraform", "modules", "modules.json")
        if os.path.exists(manifest):
            with open(manifest, encoding="utf-8") as fh:
                for module in json.load(fh).get("Modules", []):
                    if module.get("Dir"):
                        self.dirs[module.get("Key", "")] = os.path.normpath(os.path.join(root, module["Dir"]))
        self.calls: Dict[str, Tuple[str, str]] = {}
        for name in self._tf_files(root):
            with open(os.path.join(root, name), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            for module, body in re.findall(r'module\s+"([^"]+)"\s*\{(.*?)\n\}', text, re.S):
                found = re.search(r'source\s*=\s*"([^"]+)"', body)
                self.calls[module] = (found.group(1) if found else "", name)

    @staticmethod
    def _tf_files(folder: str) -> List[str]:
        return sorted(f for f in os.listdir(folder) if f.endswith(".tf")) if os.path.isdir(folder) else []

    def directory(self, module: Optional[str]) -> Optional[str]:
        if not module:
            return self.root
        names = re.findall(r"module\.([^.\[]+)", module)
        key = ".".join(names)
        if key in self.dirs:
            return self.dirs[key]
        folder: Optional[str] = self.root
        for name in names:
            source = self.calls.get(name, ("", ""))[0]
            if not source.startswith(".") or folder is None:
                return None
            folder = os.path.normpath(os.path.join(folder, source))
        return folder

    def locate(self, module: Optional[str], resource_type: str, name: str) -> Optional[Tuple[str, int]]:
        folder = self.directory(module)
        if not folder:
            return None
        pattern = re.compile(r'^[ \t]*resource\s+"%s"\s+"%s"' % (re.escape(resource_type), re.escape(name)), re.M)
        for file in self._tf_files(folder):
            path = os.path.join(folder, file)
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            found = pattern.search(text)
            if found:
                return path, text[: found.start()].count("\n") + 1
        return None

    def caller(self, module: Optional[str], file: str) -> str:
        """The file that decides ownership: the block's own, or the root file calling its module."""
        if not module:
            return file
        names = re.findall(r"module\.([^.\[]+)", module)
        call = self.calls.get(names[0], ("", "")) if names else ("", "")
        return os.path.join(self.root, call[1]) if call[1] else file


def repo_root(folder: str) -> str:
    current = os.path.abspath(folder)
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return folder
        current = parent


def load_codeowners(root: str) -> List[Tuple[str, List[str]]]:
    for place in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"):
        file = os.path.join(root, place)
        if os.path.exists(file):
            rules = []
            with open(file, encoding="utf-8") as fh:
                for line in fh:
                    line = line.split("#", 1)[0].strip()
                    parts = line.split()
                    if len(parts) >= 2:
                        rules.append((parts[0], parts[1:]))
            return rules
    return []


def _pattern_matches(pattern: str, path: str) -> bool:
    if pattern == "*":
        return True
    anchored = pattern.startswith("/")
    body = pattern.lstrip("/")
    if body.endswith("/"):
        body += "*"
    if anchored or "/" in body.rstrip("*"):
        return fnmatch.fnmatch(path, body) or fnmatch.fnmatch(path, body + "/*") or path.startswith(body.rstrip("*"))
    return fnmatch.fnmatch(os.path.basename(path), body) or f"/{body}/" in f"/{path}" or fnmatch.fnmatch(path, f"*/{body}")


def owner_from_codeowners(rules: List[Tuple[str, List[str]]], path: str) -> Optional[str]:
    """Last matching rule wins, as on GitHub. `@org/payments` is the team payments."""
    owner = None
    for pattern, owners in rules:
        if _pattern_matches(pattern, path):
            owner = owners[0].lstrip("@").split("/")[-1]
    return owner


def _team_from_resource(resource: Dict[str, Any], accounts: Dict[str, str]) -> Tuple[Optional[str], Optional[str]]:
    if resource.get("account") in accounts:
        return accounts[resource["account"]], "account"
    for key in TEAM_TAGS:
        value = (resource.get("tags") or {}).get(key)
        # An address names a person, and credit goes to teams.
        if value and "@" not in value:
            return value, "tag"
    return None, None


class Index:
    """Every billable id in every state, pointing at the block that owns it."""

    def __init__(self) -> None:
        self.ids: Dict[str, str] = {}
        self.clusters: Dict[str, str] = {}
        self.blocks: Dict[str, Dict[str, Any]] = {}

    def add_stack(self, stack: Dict[str, Any], state: Dict[str, Any]) -> None:
        sources = Sources(stack["root"])
        top = repo_root(stack["root"])
        rules = load_codeowners(top)
        for resource in state.get("resources", []):
            if resource.get("mode") != "managed":
                continue
            resource_type, name, module = resource["type"], resource["name"], resource.get("module")
            place = sources.locate(module, resource_type, name)
            file, line = place if place else ("", 0)
            key = f"{file}::{resource_type}::{name}" if file else f"{stack.get('name')}::{module}::{resource_type}::{name}"
            team, source = None, None
            if file:
                team = owner_from_codeowners(rules, os.path.relpath(sources.caller(module, file), top).replace(os.sep, "/"))  # CODEOWNERS uses /
                source = "CODEOWNERS" if team else None
            if not team and stack.get("team"):
                team, source = stack["team"], "stack"
            block = self.blocks.setdefault(key, {
                "key": key, "file": file, "line": line, "type": resource_type, "name": name, "stack": stack.get("name"),
                "product": stack.get("product"), "address": (module + "." if module else "") + f"{resource_type}.{name}",
                "instances": 0, "team": team, "team_source": source, "resource_ids": [], "cost_30d": 0.0, "effective_30d": 0.0,
                "prior_30d": 0.0, "last_day": None, "lines": {}, "months": defaultdict(float), "days": defaultdict(float),
                "status": "no_charge" if no_charge(resource_type) else "no_bill_line"})
            block["instances"] += len(resource.get("instances", []))
            if no_charge(resource_type):
                continue
            for instance in resource.get("instances", []):
                attributes = instance.get("attributes") or {}
                for value in identifiers(resource_type, attributes):
                    self.ids.setdefault(_normal(value), key)
                    if value.startswith("arn:"):
                        tail = re.split(r"[:/]", value)[-1]
                        if len(tail) >= 6:
                            self.ids.setdefault(tail.lower(), key)
                if resource_type == "aws_ecs_cluster" and attributes.get("name"):
                    self.clusters[attributes["name"].lower()] = key

    def owner_of(self, resource_id: str) -> Optional[str]:
        value = _normal(resource_id)
        if value in self.ids:
            return self.ids[value]
        task = ECS_TASK.search(resource_id)
        if task and task.group(1).lower() in self.clusters:
            return self.clusters[task.group(1).lower()]
        for part in reversed(re.split(r"[:/]", value)):
            if part in self.ids:
                return self.ids[part]
        return None


def _add_resource(block: Dict[str, Any], resource: Dict[str, Any]) -> None:
    block["status"] = "billed"
    block["cost_30d"] += resource["cost_30d"]
    block["effective_30d"] += resource["effective_30d"]
    block["prior_30d"] += resource["effective_prior_30d"]
    block["resource_ids"].append(resource["id"])
    # The last day the bill shows anything for it: blocks that stop on the same day stopped together.
    if resource.get("last_day") and (not block["last_day"] or resource["last_day"] > block["last_day"]):
        block["last_day"] = resource["last_day"]
    block["service"] = block.get("service") or resource.get("service")
    # FOCUS's ServiceCategory (Compute, Networking, Storage...), the same words on every cloud: what the filter finds a card by.
    block["service_category"] = block.get("service_category") or resource.get("service_category")
    for month, value in resource["months"].items():
        block["months"][month] += value
    for day, value in (resource.get("days") or {}).items():
        block["days"][day] += value
    for line in resource["lines"]:
        merged = block["lines"].setdefault(line["usage_type"], dict(line, quantity=0.0, cost=0.0, effective_cost=0.0, days_billed=0, quantity_prior=0.0, effective_prior=0.0))
        for field in ("quantity", "cost", "effective_cost", "quantity_prior", "effective_prior"):
            merged[field] += line[field]
        merged["days_billed"] = max(merged["days_billed"], line["days_billed"])


def _finish(block: Dict[str, Any], total: float) -> Dict[str, Any]:
    lines = sorted(block["lines"].values(), key=lambda l: -abs(l["effective_cost"]))
    for line in lines:
        line["rate"] = round(line["effective_cost"] / line["quantity"], 8) if line["quantity"] else None
    return dict(block, lines=lines, months=dict(block["months"]), days=dict(block["days"]), resource_ids=block["resource_ids"][:5],
                resources=len(block["resource_ids"]), cost_30d=round(block["cost_30d"], 6), effective_30d=round(block["effective_30d"], 6),
                prior_30d=round(block["prior_30d"], 6), bill_share_pct=round(100 * block["effective_30d"] / total, 2) if total else 0.0,
                monthly_30d=round(sum(l["effective_cost"] for l in lines if l["monthly"]), 6),
                monthly_prior_30d=round(sum(l["effective_prior"] for l in lines if l["monthly"]), 6))


def join(section: Dict[str, Any], index: Index, accounts: Optional[Dict[str, str]] = None) -> Tuple[Dict[str, Any], Dict[str, Dict[str, float]]]:
    """The cost of each block, what couldn't be attached and why, and each team's monthly spend."""
    accounts = accounts or {}
    unattached = []
    matched = 0.0
    months_by_team: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    bills_from = (section.get("window") or {}).get("bills_from") or {}
    for resource in section["resources"]:
        key = index.owner_of(resource["id"])
        team, source = None, None
        if key:
            block = index.blocks[key]
            _add_resource(block, resource)
            # The latest first day of its resources' bills: before it, the block's days are days the bill doesn't show.
            began = bills_from.get(resource.get("account"))
            if began and (not block.get("bill_from") or began > block["bill_from"]):
                block["bill_from"] = began
            matched += resource["effective_30d"]
            team, source = block.get("team"), block.get("team_source")
        else:
            unattached.append({"id": resource["id"], "service": resource.get("service"), "effective_30d": resource["effective_30d"],
                               "reason": "No Terraform block owns this id"})
        if not team:
            team, source = _team_from_resource(resource, accounts)
            if key and team:
                index.blocks[key].update(team=team, team_source=source)
        if team:
            for month, value in resource["months"].items():
                months_by_team[team][month] += value
    without_id = sum(r["effective_cost"] for r in section["without_id"])
    attachable = sum(r["effective_30d"] for r in unattached)
    total = matched + attachable + without_id
    blocks = [_finish(b, total) for b in index.blocks.values()]
    billable = [b for b in blocks if b["status"] != "no_charge"]
    result = {
        "window": section["window"],
        "coverage": {"total_30d": round(total, 6), "attached_30d": round(matched, 6), "unattached_30d": round(attachable, 6), "without_id_30d": round(without_id, 6),
                     "attached_pct": round(100 * matched / total, 1) if total else None, "blocks": len(blocks), "billable_blocks": len(billable),
                     "billed_blocks": sum(1 for b in blocks if b["status"] == "billed")},
        "blocks": sorted(blocks, key=lambda b: -abs(b["effective_30d"])),
        "unattached": sorted(unattached, key=lambda r: -abs(r["effective_30d"]))[:25],
    }
    return result, months_by_team


def ownership(months_by_team: Dict[str, Dict[str, float]], trends: Dict[str, Any]) -> Dict[str, Any]:
    """Team spend per month, with Unowned as the remainder so the lines always sum to the bill."""
    months = trends["months"]
    series = []
    owned = [0.0] * len(months)
    teams = sorted(months_by_team, key=lambda t: -sum(months_by_team[t].values()))
    for team in teams:
        values = [round(months_by_team[team].get(m, 0.0), 4) for m in months]
        owned = [a + b for a, b in zip(owned, values)]
        series.append({"name": team, "values": values, "effective": values})
    rest = [round(t - o, 4) for t, o in zip(trends["total_effective"], owned)]
    series.append({"name": UNOWNED, "values": rest, "effective": rest})
    return {"months": months, "series": series}


def build() -> Dict[str, Any]:
    cfg = config.load()
    document = config.read_json("facts.json")
    if document is None:
        raise SystemExit("No facts yet. Run: python3 devtools.py update")
    index = Index()
    left_out = []
    for stack in cfg.get("stacks", []):
        why = missing(stack)
        if why:
            left_out.append({"name": stack.get("name"), "root": stack.get("root"), "why": why})
            continue
        index.add_stack(stack, read_state(stack))
    result, months_by_team = join(document["facts"]["resources"], index, cfg.get("accounts") or {})
    result["as_of"] = document["as_of"]
    result["left_out"] = left_out
    config.write_json(result, "blocks.json")
    config.write_json(ownership(months_by_team, document["facts"]["trends"]), "ownership.json")
    return result
