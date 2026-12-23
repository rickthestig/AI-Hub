# Does my plan pay off?

*Hub 1.256.0. Nothing to update on your computers.*

You pay a fixed price a month for a plan such as Claude Max or ChatGPT Plus. This says what the same work would have cost by use, at the providers' list
prices, so you can see whether the plan is the cheaper way for you.

## Add your plan

1. Open **Status** and press the figure **reported cost**. Below the list is **Does my plan pay off?**
2. Press **Add a plan** and fill in its name, the agent it is for, what you pay in US dollars a month, and the day of the month it renews. For the
   29th to the 31st, pick 28.
3. **Which computers use it?** is **All of them**, unless one is signed in with an API key. That work is paid by use and not by the plan, so choose **Only some**
   and leave that computer out.

**Two plans for the same agent?** Give each its own computers. Otherwise both count the same work, and neither gets a verdict: each says "also counted for" the
other. When both count exactly the same work and renew on the same day, it says what the work is beside what you pay for them together.

On a hub for more than one person you can say whose plan it is. Then only that person's computers count.

## What it says

"Since 4 December: about $412 of work at list prices, 4.1 times what you pay." It counts from the day the plan last renewed, at midnight in the time zone of
Usage and cost. Below it are the last three full periods, compared with what the plan costs now.

While a period runs and has not got there yet, it says how far it is: "About $31 of work for $100 so far, 19 of 31 days gone". That is no verdict: the
rest of the period is still to come.

When the agent reports how much of its limits is left, that is shown too, as it is now. The hub keeps no history of it.

## When it says nothing

The hub gives no figure when it knows too little:

- **A fifth or more of the tokens are of models without a price.** Press **Set a price**. The hub knows the list prices of Claude models only; any other price
  is yours to fill in, once for each model.
- **Nothing was reported for more than half of the days gone, in one stretch.** The hub can't tell a holiday from a computer that did not report.
- **The period is older than the hub keeps token reports** (Settings, Usage and alerts, Prices and settings; 400 days as installed).
- **Another plan counts the same work.** Give each plan its own computers, or say whose it is.

## What is not in the figure

It stands under each plan, always:

- **Runs of board work.** Computers do not report what the board's own runs use, so they are counted as runs and not as dollars. From hub 1.257.0 you can press
  **Count it from now on** ([stop at a price](stop-at-a-price.md#count-all-board-work) says what that changes).
- **Tokens without a price**, when they are fewer than a fifth.
- Work in apps the hub does not hear from, such as a provider's own website. The page can't count what it doesn't know of.

By use you might also have used less, or a cheaper model. The hub gives no advice on what to do and no forecast.

## Who sees it

Owners add, change and remove plans. Everyone who may read Usage and cost sees them, on a hub for more than one person auditors and security admins included. A
person's own page does not show them. **Remove** can be undone for an hour. A plan goes when its person's data is deleted.
