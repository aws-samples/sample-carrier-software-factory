# When something goes wrong

<!-- reading page -->

**Work in:** nothing; this page is for reading, and each entry says where its fix is done · **Before you start:** nothing

These are the failures a newcomer met first, in the first GitHub run. Each one says what you see,
why it happens and what to do. The words in `code` are the product's own, as it prints them. When
your failure is not here, ask your agent what is wrong with the factory: the start chat of
[Install, a new project](../03-new-project/) can read the gateway's own check.

## The install line fails on an old Python

**What you see:** `uv tool install` stops while it builds `carrier`, with an error about the
Python it found: a build requirement such as `setuptools>=77` needs Python 3.9 or newer.

**Why:** the machine's own `python3` is older than 3.9 (Amazon Linux 2 has 3.7), and an install
line without `--python 3.12` builds `carrier` with it.

**What to do:** use the one line as the README and page 03 write it, with `--python 3.12`:

<!-- held-by: README.md -->
```bash
uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory@<tag>#subdirectory=carrier" && carrier skill
```

- `<tag>`: the release, as page 03 Step 1 says.

`uv` fetches that Python itself. You should see `Installed 1 executable: carrier`, and then
`carrier skill` ends without an error (the first time, it says that it added `~/.carrier/skills`
to the skill paths of your own Kiro Crew, as page 03 Step 1 says). The factory also needs the machine's own `python3`, 3.9 or newer: when
`python3 --version` prints less than 3.9, follow the box "A `python3`, 3.9 or newer" of
[Before you start](../02-before-you-start/#the-machine).

**Where it happens:** [Install, a new project](../03-new-project/#step-1-ask-for-a-factory-gateway), Step 1.

## The factory gateway is not signed in to Kiro

**What you see:** the last line of `carrier install` names `agent_not_ready` among other
problems, or the factory gateway's Setup page (the row **Setup** in Settings of its dashboard)
shows the problem `Kiro Crew's agent engine is not installed or not signed in, so no crew can run.`

**Why:** the factory gateway has its own copy of Kiro Crew, and it needs a Kiro sign-in of its
own. Right after an install it has none yet; that is the empty gateway's normal state, and the
install says `The gateway is installed and empty: it has no repository and no Kiro sign-in yet.`

**What to do:** sign it in as the box "Kiro is signed in on this machine" of
[Before you start](../02-before-you-start/#kiro-crew) says. `<name>` below is the factory
gateway's name: `carrier` alone, in your terminal, lists the factory gateways of the machine,
one line each that starts with the name, and with one gateway on the machine you may leave
`<name>` out.

With a Kiro API key in your own gateway's `~/.kiro/crew/.env` (the box says how), run
`carrier kiro-key <name>` in your own terminal. It copies that `KIRO_API_KEY` line into the
`.env` of the factory gateway's home and restarts the factory gateway; it never prints the key.
Without that line it changes nothing and says to sign the factory gateway in on its own
dashboard (`carrier open <name>` opens it in your browser): Settings, then Agent Harness, then Kiro Agent, then Kiro sign-in, and then
`carrier restart <name>`. Then run `carrier check <name>`: it no longer names `agent_not_ready`.

**Where it happens:** [Install, a new project](../03-new-project/#step-1-ask-for-a-factory-gateway), Step 1, at the end of the install.

## The gateway finds no git after the install

**What you see:** the last line of `carrier install` names `git_missing` among its problems, or
the Setup page shows `No git program was found on this machine.`, while `git --version` in your
terminal prints `git version 2.31` or newer.

**Why:** the factory gateway was started from inside your agent's sandbox. There the machine's
`git`, which belongs to root, reads as owned by another user (uid 65534), and the gateway does
not take it as safe. Started again from your own terminal, it does. In the first GitHub run the
problem went away when the gateway started again.

**What to do:** on a Linux server without user services the install no longer starts the
gateway from the sandbox: it ends with "the factory gateway could not be started from this
shell", and you run the `carrier install --home <home>` the agent gives in your own terminal. A
gateway an earlier release started there still runs in the sandbox: run
`carrier restart <name> --force` in your own terminal, then `carrier check <name>`. Without
`--force` the restart refuses, because your terminal cannot ask that gateway what runs; on a new
factory no crew runs yet, so nothing is lost. Both cases are in
[Install, a new project](../03-new-project/#step-1-ask-for-a-factory-gateway), Step 1, "If it went
wrong". When the restart fixed it, the check no longer names `git_missing`. When it still names
`git_missing`, do what the Setup page says under that problem, `Install git 2.31 or newer (macOS:
...), restart the gateway and check again.`: install git as the box "`git` 2.31 or newer, `curl`
and `unzip`" of [Before you start](../02-before-you-start/#the-machine) says, run
`carrier restart <name>` again and then `carrier check <name>`. The gateway looks for git in
`/opt/homebrew/bin`, `/usr/local/bin` and `/usr/bin` first, then in other folders and on its path,
and takes the first one that passes its checks. When the new git and the second restart do not
clear it either, ask your agent what is wrong with the factory, as the top of this page says. A git
older than 2.31 gives another problem, `git_too_old`, and the same box sets it right.

**Where it happens:** [Install, a new project](../03-new-project/#step-1-ask-for-a-factory-gateway), Step 1.

## A push to GitHub is refused for the `workflow` right

**What you see:** on an existing repository, before it changes anything, the agent of
readiness (its work that makes an existing repository ready for the factory) quotes
`push-rights: the gh sign-in for github.com lacks the workflow scope`, and the command
`gh auth refresh -h github.com -s workflow`. In Step 10 of a new project no such check runs: the
rules pull request adds `.github/workflows/factory.yml`, the agent pushes it with your own `gh`
sign-in, and GitHub refuses that push late, after the agent's work is done.

**Why:** the change adds or edits a file under `.github/workflows/`, and GitHub lets a sign-in
push such a file only with the `workflow` right. A `gh auth login` without `-s workflow` does not
have it.

**What to do:** run `gh auth refresh -h github.com -s workflow` in your own terminal, check that
`gh auth status` lists `workflow` among the token scopes, and tell the agent to start again. The
box "The code host's program" of [Before you start](../02-before-you-start/#the-machine) gives
the sign-in with that right from the start.

**Where it happens:** [Install, a new project](../03-new-project/#step-10-approve-the-factory-rules),
Step 10, when the rules pull request is pushed; and on [an existing repository](../04-existing-repository/),
before readiness makes its first change.

## A readiness pull request is closed when the branch under it is deleted

**What you see:** on GitHub, readiness's docs pull request shows **Closed**, not merged, right
after its checks pull request merged. Its own branch, the docs branch, is still there.

**Why:** the docs pull request was opened onto the checks branch. On GitHub a pull request whose
base branch is deleted is closed, and a merge that deletes its branch (by `gh`, or by the
repository's "Automatically delete head branches") deletes that base.

**What to do:** ask the agent to open the docs branch again as a new pull request into the
default branch, and to bring the default branch into it first. You should see a new open pull
request of the docs branch whose base is the default branch, with its checks running. A readiness of this release opens
it into the default branch from the start, so this happens only with a pull request an older one
opened.

**Where it happens:** [an existing repository](../04-existing-repository/), when readiness opens
its two pull requests.

## The gateway does not run after a stop or a reboot

**What you see:** after a stop or a reboot, the factory gateway's dashboard does not open in your
browser, and no crew works. On that machine the install printed
`this machine has no user services (...): the factory gateway runs as a process of its own and is not started again after a reboot; start it with: ...`. `carrier start <name>` runs that same command for you.

**Why:** on a Linux machine with no systemd user services, the factory gateway is a process of
its own, with no login service that starts it again. A reboot, or a stop, leaves it stopped.

**What to do:** run `carrier start <name>` in your own terminal after each stop or reboot. It
starts the gateway again: `carrier` alone then lists `<name>: runs, port <port>, ...`, the
dashboard opens again, and the factory goes on where it was.

**Where it happens:** [Install, a new project](../03-new-project/#step-1-ask-for-a-factory-gateway),
Step 1, where the install prints that line; and after any reboot of that machine.

## What you have now

- For each failure above, what you see, why, and what to do.
- Where each one happens on [Install, a new project](../03-new-project/) and
  [an existing repository](../04-existing-repository/), and for four of them the box of
  [Before you start](../02-before-you-start/) that sets it right.
