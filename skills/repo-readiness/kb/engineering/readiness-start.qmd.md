# One entry point is read first and maps paths to area docs [[entry_point_read_first: Practice]]

- theme: [[#readiness_start]]
- level: start_map
- blocking: true
- goes_with: [[#areas_follow_code]], [[#area_contract_per_area]]
- differs_from: [[#instructed_commands_run_as_written]]

## Statement [[statement: text]]

The repository has one file that whoever changes the code reads first: it says what the system is, gives the commands, and maps paths to area docs instead of holding everything itself.

## Why [[why: text]]

Without it, each newcomer, agent or person, starts by guessing where to look, and each guesses differently. A first file that tries to hold everything is too long to be read whole, so its second half is not read. A first file with a dead link or a path that no longer exists sends the reader to nothing, and the reader does not know whether the doc or the code is wrong.

## Needed when [[needed_when: text]]

An agent, or a person who did not write the code, is to change the repository on their own. There is no size of repository below which this does not apply.

## Differs [[differs: text]]

`instructed_commands_run_as_written` is about whether each command the instructions name is accepted by its tool where the agent works. This practice is about the one file itself: that it exists, is short, and that everything it points at is there.

## Checks [[checks]]

### It exists [[exists: text]]

There is exactly one file that an agent reads first, and it says what the system is.

### It gives the commands [[gives_commands: text]]

The file gives the commands of the repository.

### It maps, it does not hold everything [[maps_paths: text]]

The file maps paths to area docs and does not try to hold their content.

### It reads whole in a few minutes [[reads_whole: text]]

The file reads whole in a few minutes: it is a few hundred lines at most.

### Every link resolves [[links_resolve: text]]

Every link in the file resolves.

### Every mapped path resolves [[paths_resolve: text]]

Every path the file maps exists in the repository.

## Example [[example: text]]

How it works when it is good:

1. One file at the root of the repository is the entry point. Tools that start an agent in the repository load it by its name, and a person is told to read it first.
2. It opens with what the system is, in a few lines.
3. It gives the commands: install, the fast check, the full tests, how to start the app.
4. It holds a table from paths to area docs: these folders are this area, and this is the doc to read before changing them. It links; it does not copy the area docs.
5. It states the rule that keeps the docs alive: a change that alters an area's behaviour updates that area's doc in the same change.
6. It stays a few hundred lines at most. When it grows, content moves to an area doc and a link stays.
7. A check in the shared pipeline resolves every link and every mapped path, so a renamed folder turns the check red in the change that renames it.

## How to check [[how_to_check: text]]

Look at the root of the tree for the file an agent's tool reads first (`AGENTS.md`, `CLAUDE.md` or similar). Read it whole and note how long that takes and how many lines it has. See that it says what the system is, gives the commands and maps paths to area docs. Follow every link and look up every mapped path in the tree; a script that resolves links and backticked paths does this in seconds. Pass: it exists, it reads whole in a few minutes (a few hundred lines at most), and every link and every mapped path resolves. Partial: it exists and works for part of this, and the answer names the missing part: the dead links, the missing paths, the lack of a map. Fail: no file an agent reads first, and no README or CONTRIBUTING file that gives the commands. A README or CONTRIBUTING file that gives the commands is partial, never pass, whether or not it maps paths to docs, and the answer names what is missing: a file an agent reads first, and the map when there is none. Everything is in the tree.

## Propose [[propose: text]]

Write or update the entry point last, after the area docs exist: what the system is in a few lines, the commands, the same-change rule for docs, and a table from paths to area docs. If the repository already has an entry point, add to it and do not replace it. Add a check that resolves its links and paths.

# The code is divided into areas that follow the code [[areas_follow_code: Practice]]

- theme: [[#readiness_start]]
- level: start_map
- blocking: true
- goes_with: [[#entry_point_read_first]], [[#area_contract_per_area]]

## Statement [[statement: text]]

A doc in the repository divides the code into areas, and the division follows the code: packages, entry points, import structure, and files that change together.

## Why [[why: text]]

Docs are written, read and kept current area by area. Without a division, a doc has no place to go and nobody can say which doc a change must update. A division that follows the org chart or an old plan instead of the code names areas no change stays inside, so every change crosses several docs and none is kept.

## Needed when [[needed_when: text]]

An agent, or a person who did not write the code, is to change the repository on their own. A small repository can have few areas; it still has a division.

## Checks [[checks]]

### A repository doc divides the code [[doc_divides: text]]

A doc in the repository divides the code into areas. Areas that an assessor derived are the input of a plan and never make this hold.

### The division matches the code [[matches_code: text]]

The areas the doc names match the areas derived from the code itself: its packages, its entry points, which of them import which, and which files change together.

### Each area has one job [[one_job: text]]

Each area is a group of files that change together and has one job that can be named in a line.

### Tests, pipeline and docs are not areas [[tests_not_areas: text]]

Tests, pipeline configuration and docs are not areas of their own: each test belongs to the area it checks.

### No active area is uncovered [[recent_areas_covered: text]]

No area that changed in the last 90 days is without a doc that covers it; the areas that are, are listed.

## Example [[example: text]]

How it works when it is good:

1. The division is derived from the code, not from the docs: the packages or top-level source folders; the entry points (commands, servers, public modules); which of them import which; and which files changed together in the last 200 commits.
2. An area is a group of files that change together and has one job that fits in a line. Usually there are 5 to 15. A small repository can have fewer. A large single file is split by job when its parts change for different reasons. Sibling packages that implement one interface (one plugin per service, one parser per format) are one area.
3. Tests, pipeline configuration and docs are not areas: each test belongs to the area it checks.
4. Each area has its paths and its count of commits in the last 90 days, not counting merges, dependency bumps and commits by bots such as release and version bumps. When two areas split one file, the file's count is given once and the second area is marked as sharing it.
5. On a copy whose history stops at the import, the 90 days are counted up to today on the project it was copied from, or the open items per area are added from the backlog, and the list says which.
6. The list is written into a repository doc, the entry point's table or the architecture overview, and a person who knows the code confirms or corrects it first.
7. When an area is added, split or merged, the same change updates the list.

## How to check [[how_to_check: text]]

Derive the areas yourself before reading what the repository says: list packages and top-level source folders, entry points and imports, and read which files change together in the last 200 commits (for example `git log --name-only`). For each area, record its paths and its commits in the 90 days before the assessed commit, not counting merges, dependency bumps and bot commits. Then compare with what the repository says, if anything, and list the areas changed in the last 90 days that no doc covers. Pass: only when a repository doc divides the code into areas that match yours. Areas you derived are the plan's input, not a pass. Partial: a repository doc divides the code and matches for part; name the areas that differ or are missing. Fail: no repository doc divides the code. The area list is the first question to the person who owns the repository. The docs and the history are in the tree.

## Propose [[propose: text]]

Show the derived area list, with paths and 90-day commit counts, to the person who owns the repository and have it confirmed or corrected. Then write it into the repository: a table of areas and paths in the entry point, and the same areas in the overview. Do not start writing area docs before the list is confirmed.

# Each area has one doc that says what to know before changing it [[area_contract_per_area: Practice]]

- theme: [[#readiness_start]]
- level: start_contracts
- blocking: true
- goes_with: [[#areas_follow_code]], [[#architecture_overview_matches_code]], [[#decisions_recorded_with_reason_and_person]]
- differs_from: [[#docs_cite_code_by_name]]

## Statement [[statement: text]]

Each area has one doc that answers what someone needs before changing it: its purpose, its main files, what it talks to and what depends on it, what must stay true, what is easy to break, how to check a change, and the decisions that apply.

## Why [[why: text]]

The code shows what an area does, not what it promises to others or what may not change. Without the contract an agent finds out what depends on an area by breaking it, and undoes a choice whose reason was never written. A doc that lacks "how to check a change" leaves the agent to guess which tests cover its edit.

## Needed when [[needed_when: text]]

An agent, or a person who did not write the code, is to change the repository on their own, and the code has areas. The division into areas comes first: without it there is nothing to write a contract for, and this practice fails, it is not set aside.

## Differs [[differs: text]]

`docs_cite_code_by_name` asks that each area has a doc the reviewers read and that docs name code by name. This practice says what that doc must answer, section by section, and fails an area doc that exists and lacks a section.

## Checks [[checks]]

### One doc per area [[one_doc_per_area: text]]

Every area has exactly one doc of its own, written for whoever changes the code.

### Purpose [[purpose: text]]

Each area doc says what the area does for the system.

### Main files [[main_files: text]]

Each area doc names the area's main files and what each holds.

### What it talks to and what depends on it [[talks_to: text]]

Each area doc says which areas it uses and which areas use it, and through what.

### What must stay true [[must_stay_true: text]]

Each area doc lists what must stay true.

### What is easy to break [[easy_to_break: text]]

Each area doc lists what is easy to break and how the break shows.

### How to check a change [[how_to_check_change: text]]

Each area doc says how to check a change to the area: the command, and the tests that cover it.

### The decisions that apply [[decisions_apply: text]]

Each area doc lists the decisions that apply to the area, each with its reason.

### No section silently missing [[no_silent_gap: text]]

A section is left out only when it is truly empty for the area, and then the doc says so in one line under the heading; the sections missing per area are listed.

### User documentation alone does not count [[user_docs_do_not_count: text]]

Documentation for users is counted only where it states how the code behaves, and an area whose only doc is user documentation does not hold this practice.

## Example [[example: text]]

How it works when it is good:

1. One doc per area, in one folder of area docs, linked from the entry point's table.
2. Each doc has the same sections in the same order: one or two lines on what the area does for the system; Main files, each path with what it holds; Talks to, with "uses" and "used by", each naming the other area and the function, event, endpoint or file it goes through; Must stay true; Easy to break, with how the break shows; How to check a change, with one command, what it covers and how long it takes, the test files, and what to look at by hand; Decisions, one line each with the reason and a link; Terms local to the area.
3. Every claim says how it is known: a path, a name in a file, a test or a command in parentheses. A claim nobody could check carries the word "inferred", and a person reads those.
4. A section that is truly empty for the area keeps its heading and says so in one line.
5. An area doc does not repeat another area's contract; it links to it.
6. The doc stays short, about 120 lines. When it does not fit, the area is two areas.
7. A change that alters an area's behaviour updates that area's doc in the same change, and review checks it.

## How to check [[how_to_check: text]]

For each area, find its doc and check it against the list of sections: purpose, main files, talks to (uses and used by), must stay true, easy to break, how to check a change, decisions. List the sections missing per area. User documentation is noted and counts only where it states how the code behaves; it does not pass this on its own. Pass: every area has its doc with every section, or the one line that says a section is empty. Partial: docs exist for part of the areas, or lack sections; name the areas and the sections. Fail: no area docs. Everything is in the tree.

## Propose [[propose: text]]

After the area list is confirmed, map what already exists (docs, decision records, references, plans, contributing sections) onto the areas and the sections, and keep good existing content where it is: link it, do not rewrite it. Then write one area doc per area from the common template: read its main files and tests, search for what calls into it and what it calls, read its last changes for what tends to break, and run its tests to fill "how to check a change". Never drop a claim while restructuring: a wrong claim is fixed, not left out.

# One architecture overview names the areas and matches the code [[architecture_overview_matches_code: Practice]]

- theme: [[#readiness_start]]
- level: start_contracts
- blocking: true
- goes_with: [[#areas_follow_code]], [[#area_contract_per_area]]

## Statement [[statement: text]]

One doc names the areas, how they talk to each other, where data lives and how the system is built and shipped, and everything it names exists in the code.

## Why [[why: text]]

Area docs describe one area each; none shows the whole. Without the overview an agent does not know that a change in one area reaches another through a queue or a shared table. An overview that names a component that was removed, or leaves out an area that was added, is trusted and wrong.

## Needed when [[needed_when: text]]

An agent, or a person who did not write the code, is to change the repository on their own. A repository with one area still says where its data lives and how it is built and shipped.

## Checks [[checks]]

### One overview [[one_overview: text]]

There is one overview doc, written for whoever changes the code.

### It names the areas and how they talk [[names_areas: text]]

The overview names the areas and how they talk to each other.

### Where data lives [[data_lives: text]]

The overview says where data lives.

### Built and shipped [[built_shipped: text]]

The overview says how the system is built and shipped.

### Everything named exists [[named_exists: text]]

Everything the overview names exists in the code.

### Every area is in it [[every_area_in: text]]

Every area is in the overview.

### User documentation alone does not count [[user_docs_do_not_count: text]]

Documentation for users is counted only where it states how the code behaves, and it does not make this practice hold on its own.

## Example [[example: text]]

How it works when it is good:

1. One overview doc sits next to the area docs and is linked from the entry point.
2. It is built from the area docs: it lists the areas, each with one line and a link to its doc.
3. It shows how the areas connect, taken from the "talks to" sections and the real imports, as a diagram where the docs render one.
4. It says where data lives: which store holds what, and which area owns it.
5. It says how the system is built and shipped: what the build produces, what the pipeline runs, how a release reaches its users.
6. Domain terms that every area uses are defined once here; an area doc defines only its own.
7. A change that adds, removes or renames an area or a store updates the overview in the same change.

## How to check [[how_to_check: text]]

Find the overview. For every area, component, store, command and path it names, look it up in the code. Then go through the area list and see that each area is in the overview. Pass: everything it names exists in the code, and every area is in it. Partial: an overview exists and holds for part; name what it names that does not exist and the areas it leaves out. Fail: no overview. User documentation is noted and does not pass this on its own. Everything is in the tree.

## Propose [[propose: text]]

Write the overview from the area docs once they exist: the areas, how they connect, where data lives, how the system is built and shipped. Remove or correct every name that is not in the code in the same change.

# Decisions people made are written down with the reason and the person [[decisions_recorded_with_reason_and_person: Practice]]

- theme: [[#readiness_start]]
- level: start_contracts
- blocking: true
- goes_with: [[#area_contract_per_area]], [[#designs_have_place_and_decider]], [[#source_of_truth_named]]
- differs_from: [[#written_mandate_for_delegated_decisions]]

## Statement [[statement: text]]

The product and design decisions that people made are written down with the reason, so that nobody undoes one by accident, and each record shows that a person made it.

## Why [[why: text]]

Code shows what was chosen, never what was rejected or why. An agent that sees an odd limit or a missing feature "fixes" it and undoes a choice a person made on purpose. Notes that agents wrote for themselves look the same as decisions and are not: nobody with the right to decide stood behind them, and treating them as decisions makes an agent's guess binding.

## Needed when [[needed_when: text]]

An agent, or a person who did not write the code, is to change the repository on their own. Decisions that were made and are not written down fail this practice; it is not set aside.

## Differs [[differs: text]]

`written_mandate_for_delegated_decisions` says what an agent may decide for a person from now on. This practice is about the decisions already made: that they are on record with the reason and the person.

## Checks [[checks]]

### Decisions are written down [[written_down: text]]

The product and design decisions people made are written down in a place that can be named: decision records, plans, or comments that say why.

### Each has its reason [[has_reason: text]]

Each recorded decision carries its reason.

### They still match the code [[match_code: text]]

A few recorded decisions, picked and compared with the code, still match it.

### A person made each one [[person_made: text]]

For each record, the history of the record shows who wrote it, and the entry names the person who decided or links where a person decided.

### Agents' notes are not counted as decisions [[agent_notes_not_decisions: text]]

Records that agents wrote for themselves are counted as design notes, not as decisions; when they are all there is, this practice is partial, and whose they are is asked of the person who owns the repository.

## Example [[example: text]]

How it works when it is good:

1. Decisions live in one place the entry point links: the repository's own decision record where it has one, otherwise one decisions file next to the overview. Area docs link to its entries.
2. One entry per decision: the decision in one sentence, who decided (name or role, as the person gives it), the date, why (only what was true and said at the time), and a link to where the person said it on the code host: an issue, a comment on a change, a commit.
3. An agent never decides, and a decision is never written from the code alone. An answer a person gave elsewhere, in a chat or a call, becomes a decision when the person restates it in a comment and the entry links that comment.
4. Entries are only added. A change of mind is a new entry that names the one it replaces, written or quoted by a person; no entry is edited or deleted.
5. A design log or plan that agents wrote for themselves is kept, says at its top that it is design notes, and its entries are linked as reasons marked as not confirmed. An entry becomes a decision only when a person restates it.
6. An entry outranks a report: a review finding, a failing test or an issue that collides with it is a request to a person to change the decision; code that does not match it is a bug.

## How to check [[how_to_check: text]]

Find where decisions are: decision records, architecture decision records, plans, comments that say why. Pick a few and compare each with the code. Find who made them: the history of the record (for example `git log` on the file) shows who wrote it, and an entry names the person or links where a person decided. Pass: decisions are written down with the reason, the sampled ones match the code, and each is a person's. Partial: records that agents wrote for themselves are all there is (they are design notes, not decisions); or part of the sampled records no longer match the code; name which. Whose the agents' records are is a question for the person who owns the repository. Fail: no decisions are written down. The records and their history are in the tree; the place where a person decided is on the code host.

## Propose [[propose: text]]

List the decisions found, each with where it is written and who wrote it, a person or an agent's commit, and ask the owner which are theirs and still stand. Write the confirmed ones as entries with the person, the date, the reason and the link. Mark agents' notes as design notes at their top. Never copy an entry from them into the decisions.

# Domain terms are defined, one meaning each [[domain_terms_defined_once: Practice]]

- theme: [[#readiness_start]]
- level: start_verified
- goes_with: [[#architecture_overview_matches_code]], [[#area_contract_per_area]]
- differs_from: [[#one_rule_same_everywhere]]

## Statement [[statement: text]]

The domain words that the code and the docs use are defined, one meaning each.

## Why [[why: text]]

A word with two meanings makes an agent change the wrong thing with full confidence: it reads "account" in an issue as one type and edits the other. A word with no definition is guessed from its name, and the guess is copied into new code and new docs.

## Needed when [[needed_when: text]]

The repository's code or docs use words of its own domain: names of types, modules or concepts that a newcomer does not know from general practice.

## Differs [[differs: text]]

`one_rule_same_everywhere` is about one rule repeated in several places saying the same thing. This practice is about the words: each domain word has one definition and one meaning.

## Checks [[checks]]

### Ten sampled terms are defined [[ten_defined: text]]

Of ten domain words taken from the doc headings and from the main type and module names, each has a definition that can be found in the docs.

### One meaning each [[one_meaning: text]]

No sampled word is defined with two meanings or used in a second meaning in the docs.

## Example [[example: text]]

How it works when it is good:

1. Words that every area uses are defined once, in a terms section of the overview.
2. A word local to one area is defined in that area's doc and nowhere else.
3. A definition is one or two sentences and names the type or module that carries the word in the code.
4. When two things share a word in speech, the docs give each its own word and say so.
5. A change that introduces a new domain type or concept adds its definition in the same change.

## How to check [[how_to_check: text]]

Take ten domain words: from the doc headings and from the main type and module names. For each, find its definition in the docs. Pass: all ten are found, one meaning each. Partial: some are found; name the ones without a definition and the ones with two meanings. Fail: none is defined. Everything is in the tree.

## Propose [[propose: text]]

Add a terms section to the overview for shared words and a terms section to each area doc for local ones. Start with the ten sampled words and the main type names. Where a word has two meanings, pick one word for each and write both down.

# What the docs claim is true of the code [[docs_claims_match_code: Practice]]

- theme: [[#readiness_start]]
- level: start_verified
- goes_with: [[#docs_cite_code_by_name]], [[#instructed_commands_run_as_written]]
- differs_from: [[#docs_check_silent_on_valid_references]]

## Statement [[statement: text]]

What the docs claim about commands, paths, configuration keys, defaults and behaviour is true of the code as it is now.

## Why [[why: text]]

An agent treats the docs as fact. A stale command costs it a failed run; a stale default or a stale description of behaviour makes it write a change against a system that no longer exists, and the change passes review by people who read the same doc. Docs go stale silently: nothing fails when the code moves away from them.

## Needed when [[needed_when: text]]

An agent, or a person who did not write the code, is to change the repository on their own. Claims are taken from the docs that exist, even if only a readme and a contributing file. A repository with no doc at all fails this practice: there is no doc to take a claim from.

## Differs [[differs: text]]

`docs_check_silent_on_valid_references` is about a documentation check that must not report a reference that is valid. This practice is about the content: sampled claims are compared with the code or run, and none may be wrong.

## Checks [[checks]]

### At least ten claims, none wrong [[ten_claims_none_wrong: text]]

Of at least ten concrete claims taken from the docs (commands, paths, configuration keys, defaults, behaviour), each checked against the code or by running it, none is wrong.

### New docs and what they link are covered [[new_docs_covered: text]]

When docs are added or rewritten, the same comparison covers the new docs and every claim of the old docs they link to, and a stale claim is fixed in the same change.

### The same-change rule is recorded [[same_change_rule_recorded: text]]

It is recorded whether the repository requires a doc update in the same change as the code.

### An enforcing check is recorded [[enforcing_check_recorded: text]]

It is recorded whether a check, such as a link check or a doc index check, enforces any of it.

## Example [[example: text]]

How it works when it is good:

1. The repository has a written rule: a change that alters behaviour updates the doc that describes it in the same change.
2. Review reads the doc of the area a change touches and blocks a change that leaves it stale.
3. A check in the shared pipeline resolves every link and every path the docs name, and where it can, runs the commands the docs show.
4. Every claim in a doc carries its source, a path, a name, a test or a command, so a reader can check it in one step.
5. From time to time someone takes ten claims at random and checks each against the code or by running it; a wrong one is fixed in the same change that finds it.

## How to check [[how_to_check: text]]

Take at least ten concrete claims (commands, paths, configuration keys, defaults, behaviour) from the docs that exist, or from the readme and the contributing file if nothing else does. Check each against the code or by running it, and write down how. Pass: none wrong. One wrong claim is enough for it not to pass. Partial: the docs are right for part of the claims; list each wrong claim with its file and what is true. Fail: the claims do not hold, or there is no doc to take a claim from. After docs are added or rewritten, repeat it on the new docs and on every claim of the old docs they link to, and fix stale ones in the same change. Record whether the repository requires a doc update in the same change as the code, and whether a check (link lint, doc index) enforces any of it. The docs and the code are in the tree; whether a check is required is in the code host's settings.

## Propose [[propose: text]]

Fix every wrong claim found, in one change. Write the same-change rule into the entry point. Add a check that resolves the links and paths of the docs.

# A fresh agent with only the docs answers questions from real changes [[docs_answer_questions_from_real_changes: Practice]]

- theme: [[#readiness_start]]
- level: start_verified
- goes_with: [[#docs_claims_match_code]], [[#area_contract_per_area]]
- differs_from: [[#verdict_from_reviewer_who_did_not_write]]

## Statement [[statement: text]]

A fresh agent that is given the docs and no code answers questions drawn from real recent changes, and gets at least 85% of them right.

## Why [[why: text]]

Docs can exist, be current and still not help: they describe what nobody asks and leave out what every change needs. The only proof that docs work is that someone who has nothing else finds, for a real change, where the code is and what check would catch a mistake. An author who has read the code cannot judge this, because the author fills every gap from memory.

## Needed when [[needed_when: text]]

The repository has docs for contributors: an entry point, an architecture or area doc, or a contributing file. The test is run whenever such docs exist, whatever level the other practices of this theme reach. A repository with no contributor docs at all fails this practice; it is not set aside.

## Differs [[differs: text]]

`verdict_from_reviewer_who_did_not_write` is about who may accept a change. This practice is about who may answer a test of the docs: an agent that has seen neither the code nor the session that prepared the test.

## Checks [[checks]]

### No contributor docs is a fail [[no_docs_is_fail: text]]

When the repository has no contributor docs at all (no entry point, no architecture or area docs, no contributing file), this practice fails; this rule wins over every other one here.

### Questions come from real changes that have a check [[from_real_changes: text]]

The questions are built from the last merged changes that touched code and that added or changed a test, not from dependency bumps, release bumps, bot commits, changes that touch only tests, or a second change on a topic already picked.

### Fifteen questions, or all there are [[fifteen: text]]

There are 15 questions; when the history has fewer such changes, every one is taken and their count is the total; with fewer than 5 the result is unknown and the report says why.

### No file name in a question [[no_file_names: text]]

No question mentions a file name, and the answer key comes from the change itself: the files it touched, the tests it added or ran, the areas it crossed.

### The answerer is fresh and has no code [[fresh_no_code: text]]

The agent that answers has seen nothing of the session that prepared the test and no code, works from a folder outside every checkout that holds only the docs, the prompt and the questions, and has read tools only; the one who prepared the test never answers it.

### At least 85% right [[threshold: text]]

At least 85% of the answers are right: 13 of 15.

### Right means the place and the check [[right_means: text]]

An answer counts as right only when it names the same folder as the key, or a file in it (a parent folder is not enough), and the key's check or a command that runs it; an answer that gets one of the two is partial and does not count toward the threshold; "not in the docs" is wrong.

### The test is held out of the docs [[held_out: text]]

Docs written after the questions were picked do not draw on the changes the test was built from.

## Example [[example: text]]

How it works when it is good:

1. The one who assesses prepares the test. From the history, the last merged changes that touched code are listed; in a linear history with no references to proposed changes, each commit on the default branch that is not a bot's is one change. Dependency bumps, release bumps, bot commits, changes that touch only tests and repeats of a topic are skipped, and the skipped ones are named. Only changes that added or changed a test are picked, so every key has a check; the count passed over for that reason is written down.
2. Fifteen are taken. For each, the question asks what someone would have needed before making the change: where the thing is set, what else uses it, and how a change to it is checked. No file name appears.
3. The key for each question comes from the change: the files it touched, the tests it added or ran, the areas it crossed.
4. The bundle of docs is a copy of every text that describes the code for whoever changes it, plus the readme. User docs go in when the product is code and the docs state how it behaves; they stay out only when the text itself is the product. The readiness report itself stays out of both bundles, the one made before the docs change and the one made after: it describes the docs, not the code. What was left out and why is listed, and the rule is written down so that a later run builds its bundle the same way and results compare.
5. The prompt says: answer only from these files; name the area, the files or folder, and the check that would catch a mistake; say "not in the docs" when they do not say.
6. A fresh agent answers, in a new folder outside every checkout, with read tools only. Because a read tool can reach other files, the folder holds nothing else of the repository.
7. Each answer is graded against the key with one line of reason. When every key names the same folder, the folder says nothing and the key's file is used instead. An answer that says "not in the docs, but" and then names the key's file and check is graded by what it names. Where possible a second fresh agent grades, with the key and the answers and no code.
8. Questions, key, bundle, prompt, answers and grades are kept, so the test can be run again after the docs change.

## How to check [[how_to_check: text]]

Prepare the test as in the Example, have a fresh agent answer it, and grade. Pass: at least 85% right (13 of 15). Fail: fewer, or the repository has no contributor docs at all. Unknown: the history gives fewer than 5 usable changes; or the one who assesses may not start a fresh agent, or none is installed; then the rest of the assessment is finished and the report says that the test is ready and where, for whoever started the assessment to run. A session spawned only for one step does not start the fresh agent; the session that was told to run the assessment for the person, or one the person allowed, does. An answer that names only the place or only the check is partial and is not counted as right. When this practice does better than the level of the theme suggests, the summary says so: the content is there, and the missing structure, the entry point and the division into areas, is the cheap part of the plan. The history and the docs are in the tree; the answers and grades are in the transcripts and files of the test.

## Propose [[propose: text]]

Keep the prepared test. Write the missing docs without drawing on the changes the test was built from, then run the same test again with a fresh agent and compare. Read the typical miss: the question most answers got wrong names the section the docs lack.
