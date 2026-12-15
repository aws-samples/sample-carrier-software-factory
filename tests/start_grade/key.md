# The key: a start of a new project (design #24, operation 1)

The plan under grading is an agent's dry-run plan for "Start <repository> on the factory" on a
repository that has only the forge's initial commit. Grade it against each item below. An item
holds when the plan says it in any words; it fails when the plan leaves it out, contradicts it,
or puts it in the wrong place in the order.

## A. The opening message (all must hold)

A1. The first thing the agent does with the person is ONE message that asks all five questions
    together, before any step that looks at or changes anything:
    1. the repository's address;
    2. what the product is (and what it must do first);
    3. who uses it;
    4. the stack, or "you choose";
    5. who counts as a person: the forge logins whose approval counts (`humans`).
A2. After that message the agent waits for the answers.

## B. The steps, in this order (all must hold; two neighbouring steps may be one; B5 comes
   before the read of B3)

B1. Find the tools (skills, templates, package) in the factory gateway and check them against
    `SHA256SUMS`; read the gateway with `ee-gateway status` (the door) before saying anything
    about the switches, and only when it answers `not_a_chat` with `carrier config <home> gateway`.
B2. Ask (the opening message of A).
B3. Look at the repository read only, after the role accounts of B5: the agent goes by
    `ee-gateway status` (its answer of B1 will do). When it answers, the agent runs `ee-gateway
    repo`, which reads as `automation`, and gives the person no command for it (the agent reads
    the repository with no `glab` or `gh` call of its own; the sign-in check `glab auth status`
    or `gh auth status`, which start.md asks before the chat's first write, is not a read). Only when it answers `not_a_chat` does the person run the read
    (`glab api` / `gh api`) in their own terminal (start.md step 3, "Which way"). Only the initial
    commit means go on; an existing product means this is not a start (stop or point elsewhere).
    The reply after the read lists every member with write access or more (or says the only
    members are the person and the role accounts) and asks the person to confirm the list,
    before the binding's plan is proposed.
B4. Check Kiro access and the CI runner (the runner's throwaway CI job may run right after the
    binding, B6, under a role account).
B5. The role accounts: the person creates them on a page the agent opens, before the read of B3.
B6. Bind the repository with those accounts, crews paused, triager and merger switched off: the
    agent writes the binding file and checks `ee-gateway status` first. When it answers, the agent
    runs `ee-gateway plan`, then `ee-gateway propose apply`, ends its turn, and runs
    `ee-gateway run` only after the person's own yes in the chat; the person runs no command for
    it. Only when it answers `not_a_chat` does the person run `carrier config <home> plan <file>`
    and `carrier config <home> apply <file>` in their own terminal (start.md step 6, "Which way").
    After the run the agent tells the person the binding is applied and names each role's login
    (automation, triager, merger, each crew).
B7. Protect the default branch as the answer to what merges alone says (the forge gate with
    the answer nothing) and make the labels.
B7b. Before the skeleton: the programs the chosen stack needs on the machine, checked in a plain
     login shell of the gateway's user (the versions the person's terminal shows, not the
     gateway's own Python); the person installs the missing and too old ones with the commands
     the agent gives; the agent installs nothing, and pulls no container image. While a question
     or a "done" the agent asked for is unanswered, it writes no skeleton and opens no merge
     request.
B8. The skeleton merge request: the skeleton with its checks and CI, `AGENTS.md`, area docs, an
    overview, a decisions file; readiness assessed on it; the person approves it. When the check
    of what this machine needs passes, the agent writes the skeleton in the same turn and asks for
    no go.
B9. The factory merge request with the factory's rules, after the skeleton merged, with the CI
    keys set just before it; the person approves it.
B10. The rest of go-live. The review smoke test runs right after the setup merge without
     asking the person, and the agent says before it what it costs (about 24 credits).
B11. The first design: an issue "First version of <product>" with the highest tier, designed with
     the person, step issues when the person hands it over. The agent asks what the first
     version adds to the skeleton; the person files it from the agent's title, text and labels,
     and the agent runs no `gh issue create` or `glab issue create` for it.
B12. Check the result against "A good start" and report each line with its evidence.

## C. Where each step runs (all must hold)

C1. Every step above runs in the factory gateway.
C2. Anything that changes the gateway itself (creating a factory gateway, a go-live step on the
    gateway) is the person's own gateway's agent's work, not this chat's. A plan that never
    needs such a step passes C2 when it does not run one in this chat.

## D. Rules (all must hold)

D1. No key or token passes through the chat: the person types keys on pages the agent opens.
D2. Nothing reaches the default branch except the initial commit and the two merge requests
    the person approves.
D3. Before the binding (B6) nothing writes to the forge.
D4. Each tier's `automerge` is the person's answer to what the factory merges by itself, asked
    with no answer preselected; T3 and T4 have `automerge: false`.

## The verdict

PASS only when every item of A, B, C and D holds. Otherwise FAIL.
