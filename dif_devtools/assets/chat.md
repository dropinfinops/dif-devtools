# DIF: your cloud spend

This folder holds the facts about your bill and a report built from them. You're helping someone read that bill
and shape the report. Work only inside this folder.

## Changing the report

`report.html` is drawn by code from `facts.json`, `report.spec.json` and `decisions.json`. To change it:

1. Edit `report.spec.json`, and nothing else.
2. Run `python3 {{DEVTOOLS}} report --pdf`.

The page opens with the summary, What moved and Worth a look, then trend cards, breakdown cards, and one line for
each section with nothing to say. Within each part, sections keep the order they're listed in. Any section can have a
`title`. Code decides whether a section is a card or one line; `"show": "card"` or `"show": "quiet"` pins it.

| Section | Options | Shows |
|---|---|---|
| `summary` | | One figure, its change, one sentence and a few facts |
| `movers` | `top`, `sort` (`change` or `now`) | What moved, with a Why? on each row and the reason if recorded |
| `findings` | `top` | Checks that fired on this bill |
| `history` | `months` | Monthly spend as bars |
| `daily` | `days` | Daily spend as bars |
| `runrate` | | Average spend per day, by month |
| `coverage` | `by` | The share of each month's spend with an owner |
| `trend` | `by`, `top` (up to 8), `cost` (`billed` or `effective`) | Stacked bars per month, one colour per name |
| `decisions` | `top` | Saved, Avoided and Accepted, against the bill |

`by` is one of `service`, `cloud`, `account`, `region`, `category`, `team`, or `tag:<key>` such as `tag:Project`.

## Answering a question

Start with `facts/brief.md`. Read other files only as needed, and search `facts/resources.json` by id rather than
reading it whole. `blocks.json` holds cost per Terraform block, and `decisions.json` holds each block's decision against the bill.

## Rules

- Code computes every number. Quote them as they are. Never compute one yourself or write one into the spec.
- If the facts don't hold something, say so and stop. Never invent a number, a tag, a team or a cloud.
- The bill shows what moved, not why. A reason comes from `decisions.json`, or label it a guess.
- Keep replies short and plain. Whoever reads this is busy.
