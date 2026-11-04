# The option not taken

Every decision is a fork: what the bill says now, against the option not taken. Nobody types the second number. DIF works
it out, in this order:

1. **The setting your edit replaced.** Change `type = "gp2"` to `"gp3"` and the option not taken is gp2, at what the bill
   shows for it now. That's from the bill, so it isn't an estimate.
2. **The other option DIF showed at the block.** Hover on a block and DIF shows its other option, priced at your own
   usage: "Same usage on Claude Sonnet 4.5: ~$1.57 a month, against $0.52 on Claude Haiku 4.5." Decide there and that's
   the option not taken. It's a list price, so it's always marked `~` as an estimate.
3. **Saved:** the bill before the decision.
4. **Otherwise none.** The row shows the bill only, and the decision can't be Avoided, because there's nothing to have avoided.

## Same usage, the other price

DIF reprices each of the block's bill lines by the ratio of the two list prices. A line costing $1.10 at a list price of
$1.10 that would list at $3.30 on the other option becomes $3.30. Two things follow:

- **Your own discount carries over.** If you pay half of list, the other option is priced at half of its list too.
- **It moves with your usage.** Each day the option not taken is today's bill at the other option's price, so the gap
  grows and shrinks with what you use, and it's never a flat guess.

A line with no counterpart costs the same either way, unless the other option includes it for free. A price the list
doesn't hold, or holds twice, leaves the option unpriced rather than guessed.

## Which swaps DIF knows

The table the code reads is `dif_devtools/assets/alternatives.json`. AWS only for now.

| Swap | Matched on | Priced from | Notes |
|---|---|---|---|
| Claude model | the bill's service, such as Claude Haiku 4.5 (Amazon Bedrock Edition) | `AmazonBedrockFoundationModels`, same usage type, the other model's name | Haiku 4.5 shows Sonnet 4.5; Sonnet shows Haiku; Opus shows Sonnet |
| EBS volume type | a `VolumeUsage.gp2` or `VolumeUsage.gp3` usage type | `AmazonEC2`, the usage type with the other type | gp3's separate IOPS and throughput lines cost nothing on gp2 |
| Lambda architecture | a `Lambda-GB-Second` usage type, with or without `-ARM` | `AWSLambda`, the other architecture's usage type | first price tier |

## What a price list can't price

Some changes change how much you use, not the price of using it. The bill before and after shows those; a list price
would mislead:

- **A newer instance type.** c8gn.large lists at $0.1185 an hour against $0.1134 for c6in.large in us-east-1. The saving
  comes from running fewer or smaller instances, and only the bill shows that.
- **A runtime upgrade,** such as Python 3.12 to 3.14 on Lambda. Lambda's price doesn't depend on the runtime; a faster
  runtime bills fewer milliseconds.

For these, Saved is the bill before against the bill after, as for any other change.

## When prices are read

During Update, the one step that already reaches the cloud, with the first export's AWS profile. That profile needs
`pricing:GetProducts`. Each price is kept in `~/.dif/prices.json` with the day it was read, and read again after 30 days.
Hovering, deciding and the report read that file and never the network. If the price list can't be reached, Update says
so and goes on; the option stays unpriced until it can be read.
