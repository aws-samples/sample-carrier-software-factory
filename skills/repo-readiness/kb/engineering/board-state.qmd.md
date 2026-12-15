# A kept copy of code-host state is compared with the code host on a timer [[factory_state_copy_reconciled_with_code_host: Practice]]

- theme: [[#board_state]]
- differs_from: [[#state_mark_only_while_true]], [[#one_acting_agent_per_item]]

## Statement [[statement: text]]

Everything the tooling around the agents keeps as a copy of the code host's state, cached lists, its page of work, the agents' records of work, is compared with the code host on a timer.

## Why [[why: text]]

Agents and people's screens act on copies, while people close and reshuffle issues on the code host. An agent works on a limited number of items at a time, and each claimed item takes one of its places. A copy that is never compared keeps a merged change as open and a closed issue as claimed for days: an agent's place is held by work that no longer exists, and a counter disagrees with its own list. A failed read that empties the copy makes everything vanish, and a lost answer read as "no" creates the same thing twice.

## Needed when [[needed_when: text]]

Agents and people's screens act on cached lists of the code host's items, and people close or reshuffle issues while agents run.

## Differs [[differs: text]]

`one_acting_agent_per_item` is about the rule for the agent: one acts on an item at a time, on a state read fresh. This practice is about the tooling's own copy of the code host's state and how it is kept true.

`state_mark_only_while_true` is about the mark on the item itself and how long it may stay. This practice is about the tooling's cached copy of the code host's state.

## Checks [[checks]]

### Compared on a timer [[compared_on_timer: text]]

Cached lists, the page of work and agents' work records are compared with the code host on a timer.

### A closed item frees its place [[closed_frees_slot: text]]

An item closed on the code host frees the place it held in an agent's list of work.

### A failed read marks the copy stale [[failed_read_stale: text]]

A failed read marks the copy stale and never overwrites it.

### A lost answer is unknown [[lost_answer_unknown: text]]

A lost answer to a write is "unknown", not "no".

### Pages open from a current cache [[page_from_cache: text]]

A page opens from a cache kept current by events.

### Reading is bounded by open items [[bounded_by_open: text]]

A page that shows agents' work reads in time bounded by the open items, not by the whole history.

## Example [[example: text]]

How it works when it is good:

1. The truth is named. Whether an issue is open, who holds it, whether a change merged: the code host decides. Each copy the tooling keeps records when it was last read from there.
2. Events keep the copy current. The tooling receives the code host's events, issues, changes, comments, runs of the checks, and updates its copies as they arrive. A page opens from the copy at once and does not query the code host on each click.
3. A timer catches what events missed. At start, and then on a fixed interval of minutes, a reconcile job reads the open items from the code host and compares them with every copy: the cached lists, the page of work, each agent's record of claimed work.
4. Differences are repaired toward the code host. An item closed there is closed in the copy and frees the place of the agent that held it. A change merged there is marked merged, whoever merged it; no single writer is the only source of "merged".
5. A failed read changes nothing. When the code host cannot be read, the copy is kept as it is and marked stale, with its age shown on the page. It is never replaced by an empty or partial result.
6. Every cache has an age limit. Past it, the copy is shown as stale and agents are told to read the code host directly before they act.
7. A write with no answer is unknown. When a create or update call ends in an error page or a timeout, the result is recorded as "unknown". The tooling then reads the code host to see whether the thing exists before it tries again or reports failure.
8. Reading stays cheap. The page of agents' work reads from a summary of the open items that is kept up to date as entries arrive. It does not fold the whole history on each request, so its time does not grow with the age of the set-up.

## How to check [[how_to_check: text]]

Compare cache dates and open items with the code host. Compare a counter with its list. Read the reconcile interval and what a failed read does to the copy. Time a cold click. In a disposable copy only: close an issue that a stopped agent holds and wait one period, and test a create call that ends with an error page.

## Propose [[propose: text]]

Reconcile at start and on a fixed interval of minutes, with an age limit on every cache. Do not rely on one writer as the only source of "merged". Send unknown outcomes down their own path. Feed the cache from code-host events, including runs of the checks.
