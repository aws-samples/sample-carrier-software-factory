# Review calibration

What the AI review must know about this system that the code does not say. The review reads
this file from the target branch on every run. It is a gate path: a rule lands only through a
merge request a person approves.

Each entry has its reason and the case it came from (a merge request, an override, an
incident). A rule whose code is gone is flagged by the factory's diagnose and removed.

## Trust boundaries

Where untrusted input enters and what is trusted behind it. A security finding must cross one
of these, or show a new one.

- <entry point>: <who can reach it, what is checked there> (<source: path or test>)

## Do not report

Patterns the review has flagged that are correct here.

- <pattern>: <why it is correct in this repository>. Case: <link to the merge request or
  override comment>.

## Always report

Places where a change is riskier than it looks.

- <place>: <what goes wrong>. Case: <link>.
