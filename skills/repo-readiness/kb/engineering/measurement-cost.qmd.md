# A benchmark used to judge agent runs gives the same result twice [[factory_benchmark_has_no_flaky_tests: Practice]]

- theme: [[#measurement_cost]]

## Statement [[statement: text]]

A benchmark used to judge agents, or the tooling around them, has tests that give the same result when run again, and it cannot be influenced by the agent it grades.

## Why [[why: text]]

A benchmark decides whether a tool or a rule is adopted. If its tests change their answer between runs, the difference between two runs is noise. If its own files are graded as part of the work, or its tests demand names only the original author could have chosen, a correct solution scores zero. The decision made from it is then wrong, and nobody can grade again to find out.

## Needed when [[needed_when: text]]

Agents, or a tool for them, are evaluated on a benchmark.

## Checks [[checks]]

### Same result again [[same_result_again: text]]

The benchmark's tests give the same result when run again without changes.

### Can be graded again [[can_grade_again: text]]

The benchmark keeps the inputs needed to grade again.

### Its files stay out of the tree [[files_out_of_tree: text]]

The benchmark's own files stay out of the tree under test.

### The agent cannot release a hold [[agent_cannot_release_hold: text]]

The agent under test cannot release a hold that is meant for a person.

## Example [[example: text]]

How it works when it is good:

1. A task is a real closed issue. Each task has the issue text, the commit the work starts from, and tests that tell a fix from no fix.
2. The tests are proved first. Before a task is admitted, its tests are run several times on the starting commit and on the known fix. A test that changes its answer with nothing changed is repaired or the task is dropped.
3. The tests grade behaviour. They check what the issue asked for, through the interfaces that existed before the fix. They do not import names that only the original fix introduced, so a correct solution with other names passes.
4. The harness lives outside. The files that run and grade a task are kept outside the tree the agent works in, and the grader collects only the task's own tests, not the whole repository.
5. Each run is kept. For every run the benchmark stores the starting commit and the diff the agent produced. Grading can be done again later, with better tests, without running the agent again.
6. Holds hold. Where a task includes a step that waits for a person, the harness plays the person. The account of the agent under test has no right to release that hold.
7. A run cleans up. Work copies and branches of a run are removed when it ends, and the benchmark checks that none are left.
8. The noise is stated. The same configuration is run more than once, and results are reported with the spread between those runs.

## How to check [[how_to_check: text]]

Run the benchmark's tests again without changes. Check that graded trees contain no harness files.

## Propose [[propose: text]]

Fix flaky tests; store the starting commit and the diff of each run; keep harness files apart from the tree.
