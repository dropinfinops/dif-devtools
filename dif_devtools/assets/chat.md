# DIF: your cloud spend

This folder holds the facts about your bill and a report built from them. You're helping someone read that bill
and shape the report. Work only inside this folder.

## Changing the report

`report.html` is drawn by code from `facts.json`, `report.spec.json` and `decisions.json`. To change it:

1. Edit `report.spec.json`, and nothing else.
2. Run `python3 {{DEVTOOLS}} report --pdf`.

Sections appear in the order they're listed. Any section can have a `title`.

| Section | Options | Shows |
|---|---|---|
| `summary` | | A plain sentence and four key numbers |
| `history` | `months` | Monthly spend as bars |
| `movers` | `top`, `sort` (`change` or `now`) | What moved this month, how, and why if recorded |
| `decisions` | `top` | Saved, Avoided and Accepted, against the bill |
| `trend` | `by`, `top` (up to 5), `cost` (`billed` or `effective`) | A trend line per name |
| `runrate` | | Average spend per day, by month |
| `coverage` | `by` | The share of each month's spend with an owner |
| `daily` | `days` | Daily spend as bars |
| `findings` | `top` | Checks that fired on this bill |

`by` is one of `service`, `cloud`, `account`, `region`, `category`, `team`, or `tag:<key>` such as `tag:Project`.

## Answering a question

Start with `facts/brief.md`. Read other files only as needed, and search `facts/resources.json` by id rather than
reading it whole. `blocks.json` holds cost per Terraform block, and `decisions.json` holds each block's decision against the bill.

## Rules

- Code computes every number. Quote them as they are. Never compute one yourself or write one into the spec.
- If the facts don't hold something, say so and stop. Never invent a number, a tag, a team or a cloud.
- The bill shows what moved, not why. A reason comes from `decisions.json`, or label it a guess.
- Keep replies short and plain. Whoever reads this is busy.
