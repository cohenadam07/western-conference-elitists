---
name: read-savant-numbers
description: How to read and present any number from the WCE (wcehoops.com) connector correctly - percentiles and their pools, low samples, stats that were not tracked, data dates, page links, and team names shared by an NBA and a college team. Use before answering any question with WCE Savant numbers.
---

# Reading WCE Savant numbers

Every WCE Savant (NBA, NFL, college basketball, college football, UFC, International, Coaching, GM, Draft) answers in percentiles. These rules keep an answer true to the card a fan would see on wcehoops.com.

## The rules

1. **A percentile always has a pool.** "92nd percentile" means nothing alone. Say who it is against, in the words the tool gives: "92nd percentile among NBA guards", "vs D1 bigs", "within EuroLeague 2025-26". Each result names its pool; copy it.
2. **Never compare percentiles across pools.** A CBB percentile (vs D1 at the same position) and an NBA percentile (vs the league) are different yardsticks. So are two International competitions. Compare raw values with their units instead, or say the comparison can't be made.
3. **Never average percentiles** as if they were values.
4. **Low sample is a flag, not a footnote.** Low sample means below the stat's stabilization (settle) point. Say it plainly ("on 41 attempts, too few to trust yet") and lean on the stats that have settled.
5. **Not tracked is not zero.** A stat a season did not track is listed as not tracked. Say so; never write 0 or fill it from memory.
6. **Give the data date.** Every result says when its data runs through. Put it in the answer ("through Dec 15, 2026"), especially for a season in progress.
7. **Link the page.** Every result links the matching wcehoops.com page. End the answer with it so the reader can check the card.
8. **Ask which team when a name is shared.** Oklahoma (Thunder or Sooners), Memphis, Utah, Houston, Indiana, Miami, Charlotte, Denver, Portland, Washington, Minnesota, Milwaukee and others are both an NBA team and a D1 college team. If the person or the conversation hasn't made the league clear, ask before answering.
9. **Never guess a number.** If no tool returns it, say which tool or table would have to hold it and why it doesn't.
10. **Check before sending.** Run the `check-numbers` skill on the finished answer.

## Presenting an answer

- Lead with the verdict in one sentence, then the 3 to 6 numbers that carry it, each with value, percentile and pool.
- Round as a person would: true shooting to three decimals (.626), percentages to one (34.9%), EPA to three.
- Season format is two years: 2025-26. College football seasons are single years.
- Keep the WCE name for each product: NBA Savant, NFL Savant, CBB Savant, CFB Savant, UFC Savant, International Savant, NBA Coaching Savant, NBA GM Savant, NBA Draft Savant.

For what each Savant measures and how its pools work, read `references/savants.md`.
