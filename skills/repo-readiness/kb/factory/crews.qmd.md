# A periodic wake message is built from the current settings and work list [[wake_message_built_from_current_state: Practice]]

- theme: [[#crews]]
- differs_from: [[#crew_wakes_on_its_event]], [[#crew_woken_only_for_scoped_item]], [[#every_tier_has_a_crew]]

## Statement [[statement: text]]

What a crew is told when it wakes is true at that moment: the message is built from the current settings and the current work list.

## Why [[why: text]]

A crew acts on what its wake message says. A message composed hours ago names a scope the crew no longer has and lists merged changes as open, and the crew spends a turn on each. A signal that fires on the wrong event, a "conflict" that is only a pipeline still running, a "reply" that is the crew's own note, costs a turn every time and teaches the crew to ignore signals.

## Needed when [[needed_when: text]]

A crew's wake carries a message that names its scope or its open work, or the factory sends signals named after events, such as a conflict, a reply or a merge.

## Differs [[differs: text]]

`crew_wakes_on_its_event` is about what wakes a crew and what an idle wake costs. `crew_woken_only_for_scoped_item` is whether a wake should have been sent at all. `every_tier_has_a_crew` is work that matches no crew. This practice is what the wake says, and it refuses a crew scope that matches no work.

## Checks [[checks]]

### Built from current state [[built_from_current: text]]

A periodic wake message is built from the current settings and work list.

### Permissions follow the settings [[permissions_follow: text]]

A crew's permissions follow the current settings: after a change of settings, the crew's next call is checked against the new ones.

### A signal fires on the real event [[signal_on_real_event: text]]

A wake signal fires only on the real event it names.

### An impossible scope is refused [[impossible_scope_refused: text]]

A setting that can match no work is refused when saved.

### No reply wake for the crew's own note [[no_wake_for_own_note: text]]

A "requester replied" wake is not sent for a note written by the crew's own account.

### Merged means closed by it [[merged_means_closed: text]]

A "merged" wake is sent only for the change that closes the crew's item, not for one that mentions it.

### The triager reads current rules [[triager_reads_current_rules: text]]

The triager reads its rules from the default branch at each wake, names the commit, and does nothing when it cannot read them.

## Example [[example: text]]

How it works when it is good:

1. Composed when sent. The wake message is put together at the moment of sending from three live readings: the crew's settings as saved now, the crew's open items as the code host shows them now, and the event that caused the wake. No part is a text stored at launch.
2. The standing brief is separate. The wake does not carry the crew's standing brief, its long instruction. It carries only what changed.
3. Permissions are computed on use. What a crew may write, for example which marks it may set, is derived from the current settings each time a call is checked. A scope change takes effect on the next call with no restart.
4. Each signal has one source. "Conflict" is sent only when the code host's own conflict field says so; "checks running" and "not ready" are different states and send no conflict. "The requester replied" is sent only for a note by an account other than the crew's. "Merged" is sent only when the merged change closes the crew's item.
5. A scope is validated wherever it is saved. Every way to save a crew's scope, a page, a command, a settings file, runs the same check: can this scope match any item the triager can produce. A scope that cannot is refused with the reason.
6. The triager starts from the rules. At each wake the triager reads its rules from the default branch, writes the commit it read into its record, and only then sorts. When it cannot read the rules, or cannot write the tier it decided, it does nothing and reports that; it does not mark the issues as waiting for a person.
7. The message can be audited. Each wake message is kept with the readings it was built from, so a wrong wake can be traced to a wrong reading.

## How to check [[how_to_check: text]]

Read the last wake messages of a crew after its scope changed or its change merged: do they name the current scope and the open work. Compare each "conflict" wake with the code host's own conflict field. Read whether a saved scope is validated. In a disposable copy only: change a crew's scope, add a tier, and read the next wake message.

## Propose [[propose: text]]

Compose the message at send time, or compose it again when its inputs moved. Compute derived permissions on every call. Map only the code host's conflict fields to the conflict signal. Run the same validation on every way to save a scope.

# A crew's turn ends only when its item waits on something [[crew_turn_ends_only_on_a_wait: Practice]]

- theme: [[#crews]]

## Statement [[statement: text]]

A crew's turn ends only when its item waits on the checks, a review or a person.

## Why [[why: text]]

A crew that does one step and stops is idle until the next timer, so half of its time is waiting for itself. A crew whose context was reset and that never got its brief back goes on working without its rules: it stops recording and takes work outside its scope, and nothing shows it.

## Needed when [[needed_when: text]]

Crews run for days in one session and are woken by an idle timer.

## Checks [[checks]]

### A turn ends on a wait [[turn_ends_on_wait: text]]

A crew's turn ends only when its item waits on the checks, a review or a person.

### Instructions are given again once [[instructions_again_once: text]]

A crew that lost its instructions gets them again once.

### Work without records is flagged [[unrecorded_work_flagged: text]]

A crew that works without recording is flagged.

## Example [[example: text]]

How it works when it is good:

1. The brief says when to stop. The crew's standing instruction names the only reasons to end a turn: the item waits for the checks to finish, for a review, or for a person. "I finished one step" is not among them.
2. The wake says it again. Each wake message ends with the same rule in one line, so it is in front of the crew on every turn.
3. The crew states its wait. A turn ends with a record: which item, what it waits on, what will move it. A turn that ends with no such record is counted as an idle stop.
4. Idle stops are measured. A tool of the factory reads the records and reports, per crew, the turns that ended while the top item could still move and the idle time that followed.
5. The brief is tracked. The factory knows whether the crew's current context holds the brief: it counts the brief as present only if it was sent after the last reset of the context.
6. Missing means send once. On the first wake after a reset the brief is sent again, once. It is not sent again on later wakes.
7. Silence is a signal. Each working turn writes to the shared record of work. A crew with a written number of working turns and no record (for example three) is flagged to the person, because a crew that stopped recording has usually lost its rules.

## How to check [[how_to_check: text]]

Count the turns that ended while the top item could still move, and the idle time after them. Count the record writes per day per crew.

## Propose [[propose: text]]

Say in the brief and in the wake message when a turn may end. Keep a tool that reports idle stops. Count the brief as present only after the last context reset; flag a crew after a written number of working turns with no record (for example three).

# An issue parked on a question is picked up again once the person answers [[parked_issue_resumes_on_answer: Practice]]

- theme: [[#crews]]
- differs_from: [[#engineering:question_does_not_wait_through_night]], [[#engineering:person_only_stop_is_in_their_list]]

## Statement [[statement: text]]

An issue that a crew parked on a question to a person is picked up again by itself once the person answers. The waiting mark is cleared by the person, or by an agent on the person's explicit word.

## Why [[why: text]]

A crew may ask and move on. If nothing brings the issue back, the answer sits unread for hours, or for good, and the person learns that answering is not enough: they must also nudge. If an agent clears the waiting mark on its own, the question was never really asked.

## Needed when [[needed_when: text]]

Crews may ask a person and skip the issue until the answer comes.

## Differs [[differs: text]]

`person_only_stop_is_in_their_list` is about the stop reaching the person, with the one action that moves it. This practice is about the issue returning to work by itself after the person answers.

`question_does_not_wait_through_night` is about how long the answer takes and what the agent builds meanwhile. This practice is about what the factory does after the answer: the parked issue is picked up again.

## Checks [[checks]]

### Picked up by itself [[picked_up_by_itself: text]]

An issue parked on a question to a person is picked up again by itself once the person answers.

### The mark is cleared by the person or on their word [[only_person_clears: text]]

The waiting mark is cleared by the person, or by an agent on the person's explicit word. No agent clears it on its own.

### Every note by a person is read [[every_person_note_read: text]]

Each cycle the crew reads every note a person wrote on its item and its change, not only the notes of automated accounts.

## Example [[example: text]]

How it works when it is good:

1. Parking is a state. A crew that needs an answer writes its question on the issue, sets the mark "waits for a person", and records the item as "awaiting reply". That is different from "skipped": an awaiting item is still the crew's.
2. The person answers where the question is. They reply on the issue and remove the mark, or tell the agent in their own chat to remove it. They do not have to open any other page or tell the crew.
3. The signal is the person's act. Removal of the mark by an account that is not an automated one, or a new note by such an account on a parked item, is the event that brings the item back. Removal of the mark by the agent of the person's chat, on the person's explicit word, counts the same.
4. The event wakes the crew. The crew that parked the item is woken with the answer in the message, and the item returns to the top of its list.
5. The fallback reads the code host. On each cycle the crew also reads its awaiting items straight from the code host, not from a cache, so an answer is found even if the event was lost.
6. Every note counts. On each cycle the crew reads all new notes on its item and its change, by people as well as by reviews and the merger. A person's question on a change is answered on that cycle.
7. No agent clears the mark on its own. The accounts of crews and scheduled jobs have no right to remove the waiting mark, and the rule "wait for the answer" is in the text sent on every turn. The agent of the person's chat removes it only after the person's explicit yes, and that removal is recorded as the person's. Who cleared each mark, the person, an agent on the person's word, or an automated account on its own, is counted.

## How to check [[how_to_check: text]]

Read the record of work for "skipped" against "awaiting reply". Count who cleared each waiting mark: the person, an agent on the person's explicit word, or an automated account on its own. Count the parked issues that later closed by a merged change. In a disposable copy only: park a test issue, answer it without opening the factory's board, and time the pickup.

## Propose [[propose: text]]

Treat removal of the "waits for a person" mark by an account that is not automated, or by the agent of the person's chat on the person's explicit word, as the signal. Read open issues from the code host on each cycle, not from a cache. Put the wait-for-answer rule where it is sent on every turn.

# A crew is woken for an item only after the item carries the crew's scope mark [[crew_woken_only_for_scoped_item: Practice]]

- theme: [[#crews]]
- differs_from: [[#wake_message_built_from_current_state]]
- goes_with: [[#crew_wakes_on_its_event]]

## Statement [[statement: text]]

A crew is woken for an item only once the item carries the mark that puts it in the crew's scope, matched exactly, and a wake for an item already handled costs no turn.

## Why [[why: text]]

An issue is usually created first and marked a little later. A wake that fires on creation reaches the crew before the item is in its scope, the crew answers "not mine", and a turn is spent. A mark matched by prefix wakes the crew for a look-alike. A wake that arrives after the crew already handled the item on its timer pays for the same work twice.

## Needed when [[needed_when: text]]

Crews wake on tracker events, and the scope mark is added after the issue is created.

## Differs [[differs: text]]

`wake_message_built_from_current_state` is what the wake message says. This practice is whether the wake should have been sent.

## Checks [[checks]]

### Fires on the mark [[fires_on_mark: text]]

The wake fires on the mark being added, not on the issue being created.

### Exact match [[exact_match: text]]

The mark is matched exactly, not by prefix.

### No turn for handled items [[no_turn_for_handled: text]]

A wake for items already handled since the event costs no turn.

## Example [[example: text]]

How it works when it is good:

1. The trigger is the mark. The rule that wakes a crew listens for "this mark was added to an item", not for "an item was created". An item created without the mark wakes nobody.
2. Created with the mark also counts. When an item is created already carrying the mark, that is treated as the mark being added, so nothing is missed.
3. The comparison is whole. The mark's name is compared as a whole string with the crew's scope. A mark that merely begins with the same letters does not match.
4. The state is read again at delivery. Just before the wake is delivered, the router reads the item once more: is it still open, does it still carry the mark, has the crew already recorded it as handled since the event.
5. Stale wakes are dropped. If the item is closed, lost the mark or was handled, the wake is dropped before any model is called, and the drop is logged with its reason.
6. The timer and the event do not double. When the crew's own periodic sweep picked the item up first, the later event for the same item is one of the dropped ones.
7. The crew's answers are a measure. Wakes that a crew answered with "not in scope" or "already handled" are counted. The number should be near zero, and each one names a rule to fix.

## How to check [[how_to_check: text]]

Count the wakes a crew answered "not in scope" or "already handled". Compare the wake times with the times the mark was added.

## Propose [[propose: text]]

Fire on the mark being added, with an exact match. Drop wakes for items handled since the event.

# The person's own chat can make narrow tracker and branch writes after one approval [[person_chat_can_delegate_narrow_writes: Practice]]

- theme: [[#crews]]
- differs_from: [[#engineering:approval_bound_to_exact_content]]

## Statement [[statement: text]]

From their own chat with an agent, the person can have a routine write done, an issue filed or edited, a tier set, a branch pushed, after at most one approval.

## Why [[why: text]]

Each safety rule is sensible alone: the chat's agent is read-only, some marks count only when the person sets them, approvals time out. Together they can leave the person typing every routine command by hand, in the factory that was meant to take that work. A person in that position starts looking for ways around the rules, which is the worst outcome for safety.

## Needed when [[needed_when: text]]

Agents in the person's chat run under a read-only identity, and some marks count only when the person sets them.

## Differs [[differs: text]]

`approval_bound_to_exact_content` is about the safety of one approval: the person sees the whole action and exactly that runs. This practice is about the safety rules together still letting a person hand a routine write to an agent from their own chat.

## Checks [[checks]]

### Routine writes after one approval [[routine_writes: text]]

From the person's chat an agent can edit an issue text, file an issue with marks, set a tier and push a branch that is not the default, after at most one approval.

### The hard acts stay refused [[hard_acts_refused: text]]

Approvals, merges and pushes to protected branches stay refused.

### The request appears where it was asked [[request_in_chat: text]]

The approval request appears in the chat that asked.

### A mark set on the person's word counts as the person's [[mark_counts_as_persons: text]]

A mark that an agent sets or clears from the person's chat after the person's explicit yes is recorded as set or cleared by the person, the waiting mark included, and every rule that asks whether a person set or cleared a mark accepts it. An approval of a change and the lifting of a review block are not marks and are never done this way.

## Example [[example: text]]

How it works when it is good:

1. Two lists. The factory writes down which writes are routine for the person's chat: file an issue, edit an issue's text, set marks and a tier, push a branch that is not protected. And which are never delegated: approving a change, lifting a review block, merging, pushing to a protected branch, changing the rules of the gates.
2. The chat has a role for the first list. An agent in the person's own chat acts under a role that may make the routine writes on the person's behalf. Crews do not have this role.
3. The agent shows before it writes. It states what it is about to do in full, the issue's title, text and marks, or the branch and the commits, and asks.
4. The request is in the same chat. The approval request appears in the conversation that asked, not on another page, and it waits as long as the person is in the chat.
5. One yes covers the stated act. The person's approval covers exactly what was shown. Several writes of the same kind that were shown together need one approval, not one each.
6. The record shows who did what. The record of each such write shows that the person approved it in the chat and that an agent carried it out. A mark that the agent sets or clears this way, after the person's explicit yes, is recorded as set or cleared by the person, so every rule that asks "did a person set this" accepts it. That includes the mark "waits for a person". An approval of a change and the lifting of a review block are not marks: they stay the person's own act.
7. The second list is refused whatever is asked. For those acts the agent says that the rule exists, who owns it, and what the person can do themselves.
8. The chain is tested as a whole. From an ordinary chat each routine write is tried end to end, and the count of refusals and of commands the person had to type is the result.

## How to check [[how_to_check: text]]

Read the role that the agent in the person's chat acts under, and the log of refused writes. Read how a mark set or cleared from the chat is recorded, and whether a rule that asks for the person's act accepts it. In a disposable copy only: from an ordinary chat of the person try each routine write, and count the refusals and the commands the person typed by hand.

## Propose [[propose: text]]

Give the person's chat an operator role for those writes. Record a mark set or cleared on the person's explicit yes as the person's. Review the chain of safety rules end to end.

# Each cycle's entry in the record of work shows that cycle's own result [[ledger_entry_shows_own_cycle: Practice]]

- theme: [[#crews]]

## Statement [[statement: text]]

In the record of what crews did, each cycle's entry shows that cycle's own result.

## Why [[why: text]]

People read the record to see what idle crews are doing. When repeated entries are joined to save space and the joined entry keeps the oldest text, the record shows a count from days ago as if it were current, and a blocked cycle disappears inside a row that says "nothing to do". The person then trusts a picture that is wrong.

## Needed when [[needed_when: text]]

People read the record of work to see what idle crews did, and the record joins repeated entries.

## Checks [[checks]]

### A blocked cycle has its own entry [[blocked_has_entry: text]]

A blocked or failed cycle has its own entry.

### A joined entry shows the newest [[joined_shows_newest: text]]

A joined entry shows the newest text, cycle and count.

## Example [[example: text]]

How it works when it is good:

1. Every cycle writes an entry. At the end of each cycle the crew records its kind (did work, nothing to do, blocked, failed), a short text and the numbers it saw, such as how many items are open.
2. Only equals are joined. The record may fold a run of entries into one row only when they are consecutive, from the same crew and of the same kind.
3. Other kinds break the run. A blocked or failed cycle is never folded into a run of "nothing to do". It gets its own row, and the run after it starts a new row.
4. The row shows the latest. A folded row displays the text and the numbers of its newest entry, with the time of the first and of the last and the number of cycles it covers.
5. Nothing is lost by folding. The single entries stay stored, and the row opens to show them.
6. A changed number is visible. When the numbers inside a run differ, for example the count of open items moved, the row shows the newest and the range.
7. The record is checked against the crew. On a sample of cycles, the crew's own replies are compared with the record's rows; a row that says something the crew did not say in its last cycle is a defect.

## How to check [[how_to_check: text]]

Compare the record's entries with the crew's replies for the same cycles. Look for one entry that covers many cycles with old counts.

## Propose [[propose: text]]

Never join entries of different kinds. When joining, show the newest with a time range.

# After a long stop a crew's first turn checks its open work again before it acts [[first_turn_after_long_stop_rechecks: Practice]]

- theme: [[#crews]]
- differs_from: [[#engineering:one_acting_agent_per_item]]

## Statement [[statement: text]]

After a stop longer than a written time, a crew's first turn reads its open changes, branches, access and test instances again before it acts.

## Why [[why: text]]

A crew stopped for days wakes with a picture of the world from before the stop. Meanwhile changes merged, branches were rebased, tokens were replaced, test instances were removed. A crew that continues from its old picture pushes to a branch that moved or works on an item that is closed. When the person has no way to tell all crews what changed, they paste the same text into each one.

## Needed when [[needed_when: text]]

Crews are stopped for days while merges, rebases and changes of tokens go on.

## Differs [[differs: text]]

`one_acting_agent_per_item` is about one acting agent per item and the fresh read before each action. This practice is about the first turn after days of standing still, which reads all of a crew's open work again.

## Checks [[checks]]

### The first turn reads again [[first_turn_rereads: text]]

After a stop longer than a written time, the first turn re-reads the crew's open changes, branches, access and test instances.

### One message to all crews [[message_to_all: text]]

The person can send one message to all crews from their chat.

## Example [[example: text]]

How it works when it is good:

1. The factory knows how long. Each crew's last turn has a time. At the first wake after a stop, the factory compares it with now.
2. Past the limit, the wake is different. When the gap is longer than the written time, the wake message opens with: you were stopped for this long; before anything else, check again.
3. The check is a list. The message names what to read from the code host: each of the crew's items (open or closed), each of its changes (open, merged, closed, conflicting), each of its branches against the default branch.
4. Access is tried. The crew makes one harmless read with each credential it uses and reports any that no longer works, before it attempts a write.
5. The environment is tried. Test instances and work copies the crew relied on are checked for existence. What is gone is rebuilt or reported.
6. The crew writes what it found. Its first record after the stop lists what changed while it stood: items closed by others, changes merged, branches to update, access lost. Only then does it choose work.
7. The person can tell everyone at once. From their chat the person can send one message that every crew receives on its next wake, for example "the automation token was replaced, read it again".

## How to check [[how_to_check: text]]

After a stop, read each crew's first turn. Read whether the person's chat has a tool that sends one message to all crews. In a disposable copy only: try such a message.

## Propose [[propose: text]]

Add a "you were stopped for N days, check again" step to the first wake. Give the person's chat a tool that sends one message to all crews.
