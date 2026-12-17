"""
A DIF folder made of sample bills, for testing the package on a system with no cloud sign-ins (CI). Run it with the
package's own Python, with the package's DuckDB on PATH:

    python fixture-home.py <the package's engine folder> <an output folder>

It writes <out>/home, the DIF folder (config.json and two bills), and <out>/stack, a Terraform stack whose state names three
resources on the AWS bill. The AWS bill is in USD; the Azure bill is in CAD with Azure's own USD columns, so the facts convert.
Nothing here is a real bill: every account, resource and amount is made up. Bills in CI are always these, never real ones.
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import date, timedelta

ACCOUNT = "111111111111"
BUCKET = "dif-ci-sample-bucket"
NAT = f"arn:aws:ec2:us-east-1:{ACCOUNT}:natgateway/nat-0c1a2b3c4d5e6f708"
ZONE = "arn:aws:route53:::hostedzone/ZDIFCISAMPLE"
SUBSCRIPTION = "00000000-0000-0000-0000-0000000000c1"
CAD = 1.4
# FOCUS ServiceCategory by service, as AWS's own FOCUS export writes it (read from a real export, 12-16).
CATEGORY = {"AmazonEC2": "Compute", "AWSLambda": "Compute", "AmazonRDS": "Databases", "AmazonS3": "Storage", "AmazonRoute53": "Networking",
            "AmazonCloudFront": "Networking", "AmazonVPC": "Networking"}


def aws_row(day, service, code, usage, cost, resource, unit="Hrs", qty=24.0, category="Usage"):
    return {"billedcost": cost, "billingaccountid": ACCOUNT, "billingcurrency": "USD", "chargecategory": category,
            "chargedescription": usage, "chargefrequency": "Usage-Based", "chargeperiodstart": f"{day} 00:00:00+00",
            "chargeperiodend": f"{day + timedelta(days=1)} 00:00:00+00", "consumedquantity": qty, "pricingquantity": qty,
            "consumedunit": unit, "pricingunit": unit, "effectivecost": cost, "listcost": cost, "listunitprice": round(cost / qty, 6),
            "providername": "AWS", "publishername": "AWS", "regionid": "us-east-1", "resourceid": resource,
            "servicecategory": CATEGORY.get(code, "Other"), "servicename": service,
            "subaccountid": ACCOUNT, "tags": "{}", "x_operation": "", "x_servicecode": code, "x_usagetype": usage}


def azure_row(day, cost_usd):
    cost = round(cost_usd * CAD, 6)
    vm = f"/subscriptions/{SUBSCRIPTION}/resourceGroups/sample/providers/Microsoft.Compute/virtualMachines/sample-vm"
    return {"BilledCost": cost, "BillingAccountId": "1234", "BillingAccountName": "Sample", "BillingCurrency": "CAD",
            "BillingPeriodStart": f"{day.replace(day=1)}T00:00:00Z", "BillingPeriodEnd": f"{day.replace(day=28)}T00:00:00Z",
            "ChargeCategory": "Usage", "ChargeClass": "", "ChargeDescription": "D2s v3", "ChargeFrequency": "Usage-Based",
            "ChargePeriodStart": f"{day}T00:00:00Z", "ChargePeriodEnd": f"{day + timedelta(days=1)}T00:00:00Z",
            "ConsumedQuantity": 24.0, "ConsumedUnit": "Hours", "ContractedCost": cost, "ContractedUnitPrice": round(cost / 24, 6),
            "EffectiveCost": cost, "InvoiceIssuerName": "Microsoft", "ListCost": cost, "ListUnitPrice": round(cost / 24, 6),
            "PricingCategory": "Standard", "PricingQuantity": 24.0, "PricingUnit": "Hours", "ProviderName": "Microsoft",
            "PublisherName": "Microsoft", "RegionId": "canadacentral", "RegionName": "Canada Central", "ResourceId": vm,
            "ResourceName": "sample-vm", "ResourceType": "Virtual machine", "ServiceCategory": "Compute",
            "ServiceName": "Virtual Machines", "SkuId": "sku-1", "SkuPriceId": "price-1", "SubAccountId": f"/subscriptions/{SUBSCRIPTION}",
            "SubAccountName": "Sample", "SubAccountType": "Subscription", "Tags": "{}", "x_BilledCostInUsd": cost_usd,
            "x_EffectiveCostInUsd": cost_usd, "x_ListCostInUsd": cost_usd, "x_ContractedCostInUsd": cost_usd,
            "x_BillingExchangeRate": str(CAD), "x_ResourceGroupName": "sample", "x_SkuMeterCategory": "Virtual Machines",
            "x_SkuMeterSubcategory": "General", "x_SkuMeterName": "D2s v3", "x_SkuDescription": "D2s v3 description"}


def literal(value, sql_type="VARCHAR"):
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)) and sql_type != "VARCHAR":
        return repr(float(value))
    text = "'" + str(value).replace("'", "''") + "'"
    return f"{text}::TIMESTAMPTZ" if sql_type == "TIMESTAMPTZ" else text


DUCKDB = [None]


def duck(sql):
    subprocess.run([DUCKDB[0]], input=sql, check=True, capture_output=True, text=True, encoding="utf-8")


def main():
    engine, out = sys.argv[1], sys.argv[2]
    # The package's own DuckDB, beside its engine; else one on PATH.
    carried = os.path.join(os.path.dirname(os.path.abspath(engine)), "runtime", "bin", "duckdb.exe" if os.name == "nt" else "duckdb")
    DUCKDB[0] = carried if os.path.exists(carried) else (shutil.which("duckdb") or "duckdb")
    home, stack = os.path.join(out, "home"), os.path.join(out, "stack")
    shutil.rmtree(out, ignore_errors=True)
    for folder in (os.path.join(home, "bills", "aws"), os.path.join(home, "bills", "azure"), stack):
        os.makedirs(folder)
    today = date.today()
    days = [today - timedelta(days=n) for n in range(75, 0, -1)]

    rows = []
    for i, day in enumerate(days):
        rows.append(aws_row(day, "Amazon Simple Storage Service", "AmazonS3", "USE1-TimedStorage-ByteHrs", 0.4, BUCKET, "GB-Mo", 12.0))
        # The NAT gateway doubles 15 days ago: a move with no decision, raised in its first week and held until a decision or
        # until the four weeks before it leave the 60 days the facts hold.
        rows.append(aws_row(day, "Amazon Elastic Compute Cloud", "AmazonEC2", "USE1-NatGateway-Hours", 1.08 if i < 60 else 2.16, NAT))
        if day.day == 1:
            rows.append(aws_row(day, "Amazon Route 53", "AmazonRoute53", "HostedZone", 0.5, ZONE, "Count", 1.0, "Usage"))
    with open(os.path.join(engine, "schema", "aws_focusv1.json"), encoding="utf-8") as fh:
        columns = json.load(fh)
    types = {"string": "VARCHAR", "double": "DOUBLE", "timestamp": "TIMESTAMPTZ"}
    create = ", ".join(f"{c['Name']} {types[c['Type']]}" for c in columns)
    values = ",\n".join("(" + ", ".join(literal(r.get(c["Name"]), types[c["Type"]]) for c in columns) + ")" for r in rows)
    target = os.path.join(home, "bills", "aws", "focus.parquet").replace("'", "''")
    duck(f"SET TimeZone='UTC'; CREATE TABLE t ({create}); INSERT INTO t VALUES {values}; COPY t TO '{target}' (FORMAT parquet);")

    az = [azure_row(day, 0.096 * 24) for day in days[-20:]]
    names = list(az[0])
    money = {"BilledCost", "EffectiveCost", "ListCost", "ContractedCost", "x_BilledCostInUsd", "x_EffectiveCostInUsd",
             "x_ListCostInUsd", "x_ContractedCostInUsd"}
    kind = {n: "DECIMAL(38,6)" if n in money else "DOUBLE" if isinstance(az[0][n], float) else "VARCHAR" for n in names}
    create = ", ".join(f'"{n}" {kind[n]}' for n in names)
    values = ",\n".join("(" + ", ".join(literal(r[n], "DOUBLE" if kind[n] != "VARCHAR" else "VARCHAR") for n in names) + ")" for r in az)
    target = os.path.join(home, "bills", "azure", "part_0_0001.parquet").replace("'", "''")
    duck(f"CREATE TABLE t ({create}); INSERT INTO t VALUES {values}; COPY t TO '{target}' (FORMAT parquet);")

    with open(os.path.join(stack, "main.tf"), "w", encoding="utf-8") as fh:
        fh.write(f'resource "aws_s3_bucket" "logs" {{\n  bucket = "{BUCKET}"\n}}\n\n'
                 'resource "aws_nat_gateway" "egress" {\n  subnet_id = "subnet-0sample"\n}\n\n'
                 'resource "aws_route53_zone" "sample" {\n  name = "sample.example"\n}\n')
    provider = 'provider["registry.terraform.io/hashicorp/aws"]'
    state = {"version": 4, "terraform_version": "1.12.2", "serial": 1, "lineage": "dif-ci-sample", "outputs": {}, "resources": [
        {"mode": "managed", "type": "aws_s3_bucket", "name": "logs", "provider": provider,
         "instances": [{"attributes": {"id": BUCKET, "bucket": BUCKET, "arn": f"arn:aws:s3:::{BUCKET}"}}]},
        {"mode": "managed", "type": "aws_nat_gateway", "name": "egress", "provider": provider,
         "instances": [{"attributes": {"id": NAT.rsplit("/", 1)[-1], "subnet_id": "subnet-0sample"}}]},
        {"mode": "managed", "type": "aws_route53_zone", "name": "sample", "provider": provider,
         "instances": [{"attributes": {"id": ZONE.rsplit("/", 1)[-1], "zone_id": ZONE.rsplit("/", 1)[-1], "arn": ZONE}}]},
    ]}
    with open(os.path.join(stack, "terraform.tfstate"), "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)
    with open(os.path.join(home, "config.json"), "w", encoding="utf-8") as fh:
        json.dump({"title": "Cloud spend", "accounts": {},
                   "bills": [{"name": "AWS sample", "folder": "bills/aws"}, {"name": "Azure sample", "folder": "bills/azure"}],
                   "stacks": [{"name": "sample", "root": stack, "state": "terraform.tfstate"}]}, fh, indent=2)
    print(f"sample DIF folder: {home}\nsample stack: {stack}")


if __name__ == "__main__":
    main()
