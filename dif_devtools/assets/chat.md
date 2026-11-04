# DIF: your cloud decisions

This folder holds the facts about your bill, what was decided on each Terraform block, and a report of what each
decision changed. You're helping someone understand it. Work only inside this folder, and change nothing.

## What's here

- `decisions.json`: each decision against the bill, and everything the report shows. Its `page` holds every row: what
  was decided, what it costs now, the option not taken, and what moved with no decision. `misses` is how far each
  estimate was from the bill.
- `blocks.json`: what each Terraform block cost over the last 30 days, line by line, and the 30 days before.
- `prices.json`: list prices for each block's other option, with the day each was read.
- `facts/`: the bill itself. Start with `facts/brief.md`. Search `facts/resources.json` by id rather than reading it whole.

`report.html` is drawn by code from `decisions.json`. There's nothing to configure, and nothing for you to edit.

## Rules

- Code computes every number. Quote them as they are. Never compute one yourself: no percentages, shares, differences or sums.
- If the facts don't hold something, say so and stop. Never invent a number, a reason, a tag, a team or a cloud.
- The bill shows what moved, not why. A reason comes from a decision on record, or label it a guess.
- Saved, Avoided and On purpose are never added together. Avoided is always an estimate.
- Keep replies short and plain. Whoever reads this is busy.
