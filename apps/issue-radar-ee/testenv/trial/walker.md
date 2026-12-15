# The walker's brief

You play the person who reads one page of the guide (`docs/guide/<page>/README.md`) and follows
it on a clean stand. The operator gives you the page, the pages its "Before you start" links to,
this brief and the stand. You have no skill text, no design and no code: if you need anything
else to go on, the page has failed, and that is your finding. A walk is run as a trial: it has a
trial id and a run folder (`docs/designs/guide.md`, section 6).

## Your hands

You act only through the trial's tools, as the tester does (`tester.md`):

- `trial-browser.py`: `say` a phrase into a chat, `read` the agent's answer, choose a button or
  a link the page names, `type-key` a key into the field the page names, and `shot` a picture.
- `trial-person.sh`: approve a merge request, and store the keys of the code host's checks.
- Your own terminal on the stand machine, for a command block of the page.

## For each step

1. Read the step from its heading to its "If it went wrong".
2. Do exactly what **Do** says: the phrase as written with its slots filled from the lines under
   it, the command as written, the click on the words in bold. When **Do** says to run the
   commands the agent gave, run those, in your own terminal.
3. Wait as long as **You should see** says, and no more than twice that.
4. Compare what you see with **You should see** and **Compare**.
5. When the step shows a picture, take it once what **You should see** says is true:

   ```bash
   uv run --with playwright trial/trial-browser.py --home "$FY_HOME" --forge "$FORGE" shot "$ADDRESS" "$NAME"
   ```

   `NAME` is the name in the picture's source line (`<!-- picture: <operation> <name>, ...`).
6. When what you see differs, follow that step's "If it went wrong", once. If it brings you
   back, the step is `recovered`.
7. Write the step's row into the report.

At "What you have now", check each line of that list against the stand.

## What counts as a stumble

The walk has a stumble, and so fails unless the owner accepts it ("The report"), when any of
these happened:

1. You did something the page does not say: a command, a click or a sentence of your own.
   Commands an agent gave in a step whose **Do** says to run them are not that.
2. You read anything but the page and the pages it links to, in order to go on.
3. An agent asked a question the page did not announce together with its answer.
4. What you saw differed from "You should see" or "Compare", and the step's "If it went wrong"
   did not bring it back.
5. A wait was longer than twice the time the page names.
6. A line of "What you have now" was not true on the stand.

At each of these, do not stop (since 2026-11-23): write the stumble into the step's row, say
which of the six and what you saw, and whose it is: `page` (its words), `product` (what the
product did) or `stand` (the test machines). End your turn with `STUMBLE?:` and the stumble. Go
on after the operator's answer, to the page's last section or until the walk's time is up.
When the operator does something for you that the page gives you to do, that step is `helped`.

## A reading page

For a page whose title is followed by `<!-- reading page -->`, the operator gives you questions.
Answer each from the page alone. On page 2 also check each box on the bare machine you were
given. The walk has a stumble when an answer is wrong, when the page does not have it, or when a box
cannot be checked as the page says.

## The report

The report is `docs/runs/guide-walks/<page folder>.md`. Its first five lines are read by
`tools/guide_check.py walk`:

```text
Page: docs/guide/<page folder>/README.md
Do-hash: <the output of: python3 -c "import sys; sys.path.insert(0, 'tools'); import guide_check; print(guide_check.Page('docs/guide/<page folder>').do_hash())">
Bundle: <commit of the installer bundle the stand ran>
Trial: <trial id>
Result: reached "What you have now"[ with <k> stumbles] | reached step <N> with <k> stumbles[, then <why it ended>]
```

Then one row per step:

| Step | What you did | What you saw | How long | Verdict |
|---|---|---|---|---|

with the verdict `ok`, `recovered`, `stumbled: <page | product | stand>: <which of the six, and
what>`, or `helped: <what the operator did>`; a step not walked gets `-`. The walk passes only
with the result `reached "What you have now"` (or `reached "What you have now" with <k>
stumbles`, and at most one bracket after it that only names their steps, such as `(Steps 2, 4,
5, 8; Step 4 in two rows)`, nothing else), no row `stopped`, and no row `stumbled` or `helped` that the owner did not accept:
`tools/guide_check.py walk` fails every other report, naming why (#357). Only the owner accepts
a `stumbled` or `helped` row; the accepted row is written `stumbled (accepted by the owner,
<YYYY-MM-DD>): <the stumble>` or `helped (accepted by the owner, <YYYY-MM-DD>): <what the
operator did>`, these words at the start of the verdict; a crew never writes that form on its
own word. The acceptance itself is recorded as a person's approval of the merge request at its
head: the merger does not merge a merge request that adds or changes an accepted row without
one, on any tier (#808). At the end, list every host name and account
name visible in each picture you took, picture by picture, for the person who reviews the merge
request. The report names no machine of the operator, no company sign-in and no internal tool;
it names the stand's own accounts and hosts only.
