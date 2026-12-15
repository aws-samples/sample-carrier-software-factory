# The factory's own numbers are computed on a schedule from the code host's data [[factory_numbers_computed_on_schedule: Practice]]

- theme: [[#measurement_cost]]
- goes_with: [[#spend_recorded_per_issue_and_crew]]

## Statement [[statement: text]]

The numbers that describe the factory's work are computed on a schedule from the code host's data, the same way each time.

## Why [[why: text]]

A factory's rules, prompts and checks change every day, and each change is meant to make it faster or safer. With no standing numbers, nobody knows whether it did. A number from a one-off script answers one question once, cannot be compared with next week, and the first guess about what is slow is often wrong.

## Needed when [[needed_when: text]]

The factory has merged changes for more than a few weeks, and its rules, prompts or checks are still being changed.

## Checks [[checks]]

### Computed on a schedule [[computed_on_schedule: text]]

Rounds per change, hours to merge, the person's actions, time per job and idle stops are computed on a schedule from the code host's data.

### No one-off script [[no_one_off: text]]

None of these numbers comes from a one-off script.

### One goal metric [[one_goal_metric: text]]

One goal metric is written down, and each process change reports its effect on it.

### Test volume has a limit [[test_volume_limit: text]]

The ratio of test lines to product lines changed per week is measured against a written limit.

## Example [[example: text]]

How it works when it is good:

1. The source is the code host. Everything is derived from what the code host already records: changes, their commits, runs of the checks and their jobs, comments, approvals, merges, and the history of marks on issues. No number depends on what an agent remembers.
2. A job computes them. A scheduled job, kept in the repository and reviewed like other code, reads that data after each merge or once a day and writes the numbers with the items behind them: rounds of review per change, hours from first push to merge, how often a person acted, time per job, turns that ended while work could still move.
3. Anyone can ask for last week. The numbers are shown on a page with the median for the last week and the week before, and each number opens the list of changes it was computed from.
4. One goal. The team writes down the one metric the factory is steered by, for example merged changes per day that needed no rework, and why that one. Other numbers explain it; they do not compete with it.
5. A process change names its effect. A change to rules, prompts or checks says in its description which number it is meant to move, and the number is read again a week after the merge.
6. Slow things are split before they are tuned. Before anyone tunes a slow job, its time is split into phases, waiting, set-up, the model's run, the tests, so that the work goes to the phase that costs most.
7. Test volume is watched. A weekly job records the lines of test and of product code changed, and opens one issue when the ratio passes the written limit.
8. The events are read every day. A daily reading of the factory's events lists three things: where a person stepped in, work that was done twice, and work that waited.

## How to check [[how_to_check: text]]

Ask for last week's medians and the items behind them. If they come from a one-off script, the practice does not hold.

## Propose [[propose: text]]

Compute the numbers after each merge and show them. Split a slow job into phases before tuning it. A weekly job records test growth and opens one issue above a limit. A daily job reads the factory's events for: a person stepped in, work done twice, work that waited.

# A crew wakes on the event that concerns it, not on the next poll [[crew_wakes_on_its_event: Practice]]

- theme: [[#measurement_cost]]
- differs_from: [[#wake_message_built_from_current_state]]
- goes_with: [[#crew_woken_only_for_scoped_item]]

## Statement [[statement: text]]

A crew is woken by the event that concerns it, not by the next poll.

## Why [[why: text]]

A wake is a message that starts a crew's turn, and a turn is one run of the model. A crew that polls on a timer pays for a model turn each time it finds nothing, and with a large context each such turn is costly. Most of a quiet day's spend then goes to crews saying "nothing to take". The timer also sets the delay: an event waits for the next poll, however urgent.

## Needed when [[needed_when: text]]

Crews are started by the factory without a person asking, and each start costs a model turn.

## Differs [[differs: text]]

`wake_message_built_from_current_state` is about the wake message being current. This practice is about what wakes a crew and what an idle wake costs.

## Checks [[checks]]

### Woken by the event [[woken_by_event: text]]

A crew wakes on the event that concerns it, not on the next poll.

### Idle spend is measured [[idle_spend_measured: text]]

The spend of a crew with nothing to take is measured per day, and a written limit for it exists.

### Scheduled checks are code [[scheduled_checks_are_code: text]]

A scheduled check runs as code and calls a model only on a hit.

## Example [[example: text]]

How it works when it is good:

1. Events come to a router. The code host sends the factory its events: an issue created or marked, a comment, a run of the checks finished, a review posted, a change merged. A small program with no model in it receives them.
2. The router knows who cares. It holds, for each crew, the items the crew has claimed and the scope the crew takes. For each event it works out which crew, if any, the event concerns.
3. Only that crew wakes. The crew gets a short message naming the event and the item. Crews the event does not concern are not woken and spend nothing.
4. Polling is a script. Anything that still has to look on a timer, such as "is there untriaged work", runs as a script that reads the code host. It starts a model turn only when it has found something to do, and passes what it found.
5. The fallback is slow and small. A timer remains in case an event is lost. Its interval is long, and the wake it sends carries a small context: the crew's open items and nothing else.
6. Idle spend is a number with a limit. Per crew and per day the factory records the spend of wakes that ended with nothing done. A written limit exists, and crossing it raises an alert.
7. The delay is measured. The time from an event to the crew's wake is recorded, so a router that fell back to the timer shows at once.

## How to check [[how_to_check: text]]

Take a day with no new issues and read the spend per crew. Read the interval of the timer that wakes a crew, and the context size per wake. Measure the time from an event to the wake. List the scheduled jobs with their interval and whether each wake calls a model.

## Propose [[propose: text]]

Wake crews by code-host events through a router that uses no model. Shrink the context of an idle wake. Lengthen the fallback timer. Move polling into a script.

# Every unit of spend is recorded against the right issue and crew [[spend_recorded_per_issue_and_crew: Practice]]

- theme: [[#measurement_cost]]
- goes_with: [[#factory_numbers_computed_on_schedule]]

## Statement [[statement: text]]

Every unit of spend, the review jobs in the checks included, is recorded against the issue and the crew it was spent for.

## Why [[why: text]]

Crews and scheduled jobs run unattended for days. When spend is attributed by guesswork, a large part lands on the wrong issue or on none, the cost per issue shown to others is wrong, and adding up several machines counts the same reviews several times. With no limit, an overspend is found by a person who happens to look.

## Needed when [[needed_when: text]]

Crews and scheduled jobs run unattended for days, more than one installation works on one repository, or the cost per issue is shown to others.

## Checks [[checks]]

### Recorded against issue and crew [[against_issue_and_crew: text]]

Every unit of spend, review jobs in the checks included, is recorded against the right issue and crew.

### Counted once [[counted_once: text]]

Spend is counted once across all machines.

### Records are kept [[records_kept: text]]

Spend records are kept after the artifacts of the checks expire.

### A daily limit alerts [[daily_limit_alerts: text]]

A daily limit raises an alert.

## Example [[example: text]]

How it works when it is good:

1. Spend is written where it happens. Each model call writes a record at the moment it ends: how much, which crew or job, which issue, which change. The issue comes from what the turn was started for, not from issue names found in the text.
2. Failure is recorded too. A call that fails or is cut off still writes what it used.
3. Work with no issue has its own buckets. Idle wakes, triage and the merger's passes are recorded under named purposes, so "no issue" is not one large unexplained sum.
4. Review jobs carry their identity. A review that runs inside the checks records its spend with the change and the issue it reviewed and with the identifier of its run.
5. One store. The records of every installation and of the checks are collected in one place and kept there. They do not live only in artifacts that expire.
6. One count. Each record has a unique identifier, so a review seen by two installations is counted once when the totals are made.
7. The totals agree. The page that shows cost gives the total, the sum per issue and the sum per crew from the same records, and the three agree.
8. A limit speaks first. A daily report per crew goes to the person, and a threshold on the day's spend raises an alert without anyone having to look.

## How to check [[how_to_check: text]]

Compare the total spend with the sum per issue. Look for a large "no issue" bucket. Add the cost shown by two installations and compare it with the total of the checks. Ask how the last overspend was noticed.

## Propose [[propose: text]]

Attribute by records written during a turn, not by mentions in the text. Save usage on failure too. Collect all records in one place and count the part from the checks once. A daily report per crew and an alert on a threshold.
