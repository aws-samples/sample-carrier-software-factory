# The number of agent runs started at once fits the host's memory and the model service's quota [[parallel_runs_fit_capacity: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#self_tasking_agent_has_fixed_limits]]

## Statement [[statement: text]]

The number of agent runs started at once fits the host's memory and the model service's quota.

## Why [[why: text]]

A coordinator that starts as many runs as it has tasks finds the limit by hitting it. On the host, runs queue for memory, so a round of "parallel" reviewers takes as long as running them in a row, or sessions are recycled in the middle of work. At the model service, too many calls at once are throttled and every run slows down or fails.

## Needed when [[needed_when: text]]

Agents work in the repository, and a coordinator starts several reviewers or sub-agents at once on one host or one model service. A single agent that starts no others does not need this practice.

## Differs [[differs: text]]

`self_tasking_agent_has_fixed_limits` is limits an agent cannot raise. This practice is that a round of parallel runs fits the capacity there is.

## Checks [[checks]]

### Capacity read first [[capacity_read_first: text]]

Capacity is read before runs are started.

### A round starts together [[round_starts_together: text]]

Runs started as one round start together and are not queued for memory.

### Throttled jobs run in a row [[throttled_jobs_in_row: text]]

Heavy model jobs in the shared pipeline run one after another when the service throttles.

## Example [[example: text]]

How it works when it is good:

1. What a run costs is known. The host's configuration says roughly how much memory one agent run takes, and the model service's quota for calls at once is written next to it.
2. Capacity is read before a round. Before it starts a round, the coordinator reads free memory and load on the host and how many runs are already live.
3. The round is sized to fit. The number of runs is the smaller of what the tasks need and what fits. When fewer fit than wanted, the coordinator chooses fewer, larger reviewers or a lighter model, and says so.
4. A round starts as one. The runs of one round start together, so their results are of the same state and none waits in a queue while the others finish.
5. The start times are kept. For each run the time it was asked for and the time it started are recorded. A gap between the two is the sign of a round that did not fit.
6. In the shared pipeline, heavy model jobs take turns. Jobs that call the model service heavily share one lock, so they run one after another when the service throttles, and a throttled call waits and repeats instead of failing the job.
7. The numbers are corrected. When runs queue or calls are throttled, the written cost of a run and the round size are changed.

## How to check [[how_to_check: text]]

Compare dispatch and start times of the runs of a round. Compare throttled runs with the number of agents running at that time.

## Propose [[propose: text]]

Check resources before starting runs. Use fewer, larger reviewers or a lighter model.

# An agent that creates its own follow-up work has limits it cannot raise [[self_tasking_agent_has_fixed_limits: Practice]]

- theme: [[#where_agents_work]]
- differs_from: [[#parallel_runs_fit_capacity]]

## Statement [[statement: text]]

An agent that creates its own follow-up work has limits it cannot raise.

## Why [[why: text]]

An agent that works toward a goal and files its own tasks always finds more to do. Each finding becomes an item, each item a change, each change new findings. Without a fixed end and fixed limits the number of open items, parallel workers and the spend grow until a person stops the work by hand, and most of what was produced is beside the goal.

## Needed when [[needed_when: text]]

Agents work in the repository, and an agent works toward a goal and files its own tasks. An agent that only takes items people filed does not need this practice.

## Differs [[differs: text]]

`parallel_runs_fit_capacity` is that a round of parallel runs fits the capacity of the host and the model service. This practice is limits the agent cannot raise.

## Checks [[checks]]

### Done-check written first [[done_check_first: text]]

A done-check is written before the agent starts.

### Findings beyond it are parked [[findings_parked: text]]

Findings beyond the done-check are parked, not worked.

### Limits exist [[limits_exist: text]]

Limits on parallel workers and on spend exist.

### Agent cannot raise them [[agent_cannot_raise: text]]

The agent cannot raise those limits.

## Example [[example: text]]

How it works when it is good:

1. The end is written first. Before the agent starts, the goal has a done-check: a short list of things that can be observed, with the date it was written. The agent does not edit it.
2. Work is measured against it. Every task the agent files for itself names the line of the done-check it serves.
3. Other findings are parked. What the agent finds that serves no line goes to a parked list, one line each, and is not worked. A person reads that list.
4. Hard limits are set outside the agent. The largest number of workers at once, of open changes for the goal, and the spend for the goal are written in a configuration the agent has no right to change.
5. The limits are enforced by the runtime. The thing that starts workers and pays for calls refuses at the limit. A rule in the agent's text alone is not a limit.
6. Raising a limit is a person's act. The agent can ask, with what it has used and what the next part would cost. Only a person changes the number.
7. Drift is watched. A small daily count is kept: items opened against items closed, changes per goal, live workers against the limit. When opened outruns closed for a set number of days, the run stops and reports.

## How to check [[how_to_check: text]]

Find the done-check and its date against the start of the work. Find the written limits on parallel workers and spend, and who may change them. Then count issues opened against closed per day, changes per day per goal, and live workers against the limit.

## Propose [[propose: text]]

A fixed done-check, a parked list, hard limits, drift signals.

## Recommended [[recommended: text]]

Cap how many times each writing command may run in one agent run, in the job's definition and not in the agent's text.

Have the writing command take its target from the event that started the run, so the agent cannot point it at another item.
