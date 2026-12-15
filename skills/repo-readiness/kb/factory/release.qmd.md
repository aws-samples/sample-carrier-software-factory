# A merged fix to the factory's tooling reaches every running installation [[tooling_fix_reaches_installations: Practice]]

- theme: [[#release]]
- goes_with: [[#engineering:version_from_tag]]
- differs_from: [[#merger_runs_installed_pinned_copy]], [[#one_merger_copy_after_change]]

## Statement [[statement: text]]

A merged fix to the factory's tooling reaches every running installation, and each installation shows its version.

## Why [[why: text]]

An installation is one running copy of the factory on a machine. The factory's tools run from an installed copy, not from the repository. A fix that is merged and not installed changes nothing: the fault goes on for hours, and the people watching believe it is fixed because the change is merged.

## Needed when [[needed_when: text]]

The factory's tools and the code that decides when a crew starts run from an installed copy.

## Differs [[differs: text]]

`merger_runs_installed_pinned_copy` is about which copy of the merger runs: an installed, pinned one. This practice is about the copy that runs being the fixed one: a merged fix reaches every installation.

`one_merger_copy_after_change` is about exactly one copy of the merger existing after it is changed or replaced. This practice is about the copy that runs being the fixed one: a merged fix reaches every installation.

## Checks [[checks]]

### Shows its version [[shows_version: text]]

Each installation shows the version of the factory it runs.

### Time to install is measured [[time_to_install: text]]

The time from the merge of a tooling fix to its install is measured.

## Example [[example: text]]

How it works when it is good:

1. Two copies. The factory's tooling exists as source in a repository and as an installed copy on each machine where a factory runs. Only the installed copy does the work.
2. Each installation says what it runs. The installed copy carries the version and the commit it was built from, and shows them where a person looks first: on its status page and at the start of its log.
3. A tooling merge makes an upgrade due. A merge does not change a running installation: the upgrade is a separate, deliberate act. When a change to the tooling is merged, every running installation that does not hold it is listed as behind, and a person or an agent outside the crews runs the upgrade of each on purpose. The list, not somebody's memory, says which upgrades are owed.
4. The upgrade is run at a safe moment. Each installation takes the new version between pieces of work, not in the middle of one, and keeps the old version until the new one has started.
5. The proof is the shown version. After the upgrade the installation shows the new version. A fix counts as delivered when every installation shows a version that holds it, not when the change is merged.
6. The delay is a number. For each tooling fix the time from merge to the last install is recorded. A fix that is merged and not installed after a set time raises an alert that names the installations still behind.
7. A fault report names the version. Anyone who reports a fault in the tooling gives the version shown by the installation, so a fault that is already fixed in a later version is seen at once.

## How to check [[how_to_check: text]]

Compare the installed version of each installation with the merged changes.

## Propose [[propose: text]]

After a tooling merge, list the installations that are behind and upgrade each on purpose, as a separate act. Show the installed version.
