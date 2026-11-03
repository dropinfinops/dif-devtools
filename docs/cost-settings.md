# Which settings count as cost settings

**cost = what exists × how much × what rate × how long**

Every bill line is those four terms. This page says which Terraform setting moves which term, so DIF can tell a cost edit from any other
edit. An edited cost setting is one of the two things that make DIF offer to record a decision. The other is a block at 1% of the bill or more.
AWS first, for the types on our real stacks, the Lap 1 webapp and the most common compute and storage. The table the code reads is
`dif_devtools/assets/cost_settings.json`, and a test keeps it matching this page.

| Term | Means | Change it and |
|---|---|---|
| **What exists** | Whether the thing is there, and how many copies run | a copy starts or stops billing |
| **How much** | The size of each one | the quantity on the bill line moves |
| **What rate** | Which price applies | the same quantity bills at a different price |
| **How long** | How long it stays, or how long it's kept | the time billed moves |

`count` and `for_each` are **what exists** on every resource. "The block" means the block itself bills for existing, so adding one counts.

| Resource | What exists | How much | What rate | How long |
|---|---|---|---|---|
| `aws_instance` | the block | `volume_size` | `instance_type`, `volume_type` | · |
| `aws_ebs_volume` | the block | `size`, `iops`, `throughput` | `type` | · |
| `aws_db_instance` | the block, `multi_az` | `allocated_storage`, `iops` | `instance_class`, `storage_type` | `backup_retention_period` |
| `aws_elasticache_cluster` | the block, `num_cache_nodes` | · | `node_type` | · |
| `aws_elasticache_replication_group` | the block, `num_cache_clusters`, `num_node_groups`, `replicas_per_node_group` | · | `node_type` | · |
| `aws_ecs_service` | `desired_count` | · | `launch_type`, `capacity_provider` | · |
| `aws_ecs_task_definition` | · | `cpu`, `memory`, `size_in_gib` | `cpu_architecture` | · |
| `aws_lambda_function` | · | `memory_size` | `architectures` | · |
| `aws_lambda_provisioned_concurrency_config` | · | `provisioned_concurrent_executions` | · | · |
| `aws_dynamodb_table` | · | `read_capacity`, `write_capacity` | `billing_mode`, `table_class` | · |
| `aws_s3_bucket_lifecycle_configuration` | · | · | `storage_class` | `days`, `noncurrent_days` |
| `aws_cloudwatch_log_group` | · | · | `log_group_class` | `retention_in_days` |
| `aws_cloudfront_distribution` | · | · | `price_class` | · |
| `aws_lb` | the block | · | `load_balancer_type` | · |
| `aws_nat_gateway` | the block | · | · | · |
| `aws_eip` | the block | · | · | · |
| `aws_route53_zone` | the block | · | · | · |
| `aws_kms_key` | the block | · | · | · |
| `aws_secretsmanager_secret` | the block | · | · | · |
| `aws_bedrock_inference_profile` | · | · | `copy_from` | · |

`cpu` and `memory` on a task definition move cost that bills on the service: the task definition never bills by itself. The same goes for
a lifecycle rule and the bucket it acts on. So a block that shows no cost can still have a cost setting, and recording stays available on it.

**What counts as edited:** the setting's value differs from the last commit. A new block counts if it has a cost setting or bills for
existing. A comment, a tag or a name doesn't count. Once committed, the edit no longer counts.

## What this can't see yet

- **Values set elsewhere.** `instance_class = var.db_tier` looks unchanged when the variable or a `.tfvars` file changes, and so does a value
  from `locals`. The Lap 1 webapp does both: its database class is a variable and its Fargate size is a local. Those blocks should clear 1% of
  the bill anyway, and "record this" always works in chat.
- **Module inputs.** A setting passed in from the calling module changes outside the block.
- **Traffic.** Requests, bytes and tokens have no setting: NAT data processed, load balancer capacity units, S3 requests, Lambda
  requests and run time, on-demand DynamoDB requests, log ingestion, data transfer and model tokens. Only the bill shows these.
- **Azure and GCP.** Not mapped yet.

## Sources, read 2026-11-02

Pricing pages for [Fargate](https://aws.amazon.com/fargate/pricing/), [RDS for PostgreSQL](https://aws.amazon.com/rds/postgresql/pricing/),
[ElastiCache](https://aws.amazon.com/elasticache/pricing/), [Lambda](https://aws.amazon.com/lambda/pricing/),
[DynamoDB](https://aws.amazon.com/dynamodb/pricing/), [S3](https://aws.amazon.com/s3/pricing/), [EBS](https://aws.amazon.com/ebs/pricing/),
[CloudWatch](https://aws.amazon.com/cloudwatch/pricing/), [load balancers](https://aws.amazon.com/elasticloadbalancing/pricing/),
[VPC, for NAT and public IPv4](https://aws.amazon.com/vpc/pricing/), [Route 53](https://aws.amazon.com/route53/pricing/),
[KMS](https://aws.amazon.com/kms/pricing/) and [Secrets Manager](https://aws.amazon.com/secrets-manager/pricing/). CloudFront's
[`PriceClass`](https://docs.aws.amazon.com/cloudfront/latest/APIReference/API_DistributionConfig.html). Setting names are from the
[Terraform AWS provider](https://registry.terraform.io/providers/hashicorp/aws/latest/docs). ElastiCache's replicas billing as nodes is inferred
from AWS's worked example, not stated. `aws_bedrock_inference_profile` is inferred from our own bill, where each model bills at its own rate.
