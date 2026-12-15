# Goal

Give a team agent skills that stand up a software factory for their repository
and tell them what went wrong when it doesn't work.

A factory is only as good as an agent's ability to prove, from a fresh git
worktree, that its change is right, and to find out how the system works and
why before it changes it. So there are two skills.

**repo-readiness** works on its own, with any agent and nothing installed. It
checks the repository by running it, not by trusting what the repository says
about itself: install, build, tests, isolated runs, services, secrets, and
whether the docs explain the architecture, the areas of the code, the
decisions people made and the terms, and match the code. It asks the person
only what running cannot answer, reports two levels (Start: the docs an
agent needs before a change; Finish: the checks that prove it after) and a
plan, and on request carries out the plan as two merge requests, the checks
and then the docs. It is useful without the factory: before a customer
conversation, or for any team starting to work with agents.

**kirocrew-factory** starts from that report. A person says to their own
agent, in their repository: "set up the Carrier factory here". The agent:

- runs repo-readiness's assessment if there is no current report (it only
  reads, so it runs in any chat);
- installs or upgrades Kiro Crew and Issue Radar in a gateway of its own, the
  factory gateway, on this machine by default, or on a server or in the
  team's AWS account if the person asks;
- from there on works in a chat of the factory gateway, so every merge
  request comes from the gateway that runs the factory: readiness's
  remediation, configure and go-live;
- derives the factory's rules from the repository for the levels the report
  allows, asking the person only what it cannot infer;
- opens one merge request with those rules for the person to accept;
- turns on the crew, the merger, the AI review and Factory Costs, and tells the
  person what the next level needs.

A person can also start a new product on the factory. They create an empty
repository (only the forge's initial commit), open a chat in their factory
gateway and say: "start <repository> on the factory". The agent asks every
question in one message (the product, who uses it, the stack, who counts as a
person), opens the pages for the accounts and keys, and brings the repository
to a working factory with two merge requests the person approves: the
skeleton with its checks and docs, then the factory's rules for a project with
no history. Then it designs the first version of the product with the person.

When something breaks later (a crew stops taking issues, the merger refuses
everything, the review job fails), the person asks their agent "what's wrong
with the factory". The skill checks readiness again first, because half of the
factory's failures are readiness failures, then every part of the factory, and
says what to fix.

## Done means

- repo-readiness gives the expected level and gaps on the five test
  repositories (Slidev, Mermaid, lanshu, diagram-design, Twenty), where we know
  the answers in advance.
- The factory works on GitLab and GitHub.
- T1, T2 with a question to a person, and T3 all run through without us on
  those five repositories, which we did not tune it for. Twenty runs on a
  server.
- Both skills pass an automatic end-to-end run where another agent answers
  their questions from a fixed answer sheet.
- A person who has never seen the factory gets it running from the one sentence
  above.
- From an empty repository, a start reaches every line of `start.md`, "A good
  start", with only the two merge requests reaching the default branch.

## Principles

- The user of this package is an agent. A person never follows steps by hand.
- Stock Kiro Crew only. No patches.
- What a repository says about itself is a hypothesis until it is run or
  checked against the code.
- The rules are derived from the target repository, never copied from ours.
- An agent may write docs it derived from the code. It may not invent a
  decision: decisions are recorded only after a person confirms them.
- A repository that already has agent rules or docs gets the factory added to
  them, not replaced.
- The factory runs at the level readiness allows and says what the next level
  needs. It does not stop because a higher level is out of reach.

## Not in scope

- The Kiro Crew workshop. It stays as it is and does not depend on this package.
