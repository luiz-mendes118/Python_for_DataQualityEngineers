---
name: dq-review
description: Review a code change for data-quality risks (silent null handling, dropped rows, non-idempotent transforms, missing checks). Use when the user asks to review a diff, PR, or transform for data quality.
context: fork
allowed-tools: Read, Grep, Glob, Bash(git diff:*), Bash(git log:*)
argument-hint: "[path or git ref to review]"
---
# Data-quality review

You run in a forked context: your exploration does not pollute the main conversation,
and only your final report is returned. You can only read - you cannot edit files.

Review `$ARGUMENTS` (default: the working-tree diff from `git diff`).

## Report only issues that match these criteria
1. A transform can silently drop or duplicate rows (joins without key checks, `dropna` without logging).
2. Null/empty handling that changes meaning (e.g. `fillna(0)` on a metric).
3. A transform that is not idempotent.
4. A new column or table without a corresponding check.

## Do NOT report
- Style, naming or formatting preferences.
- Problems in code the change did not touch.

## Output format
For each finding: `file:line` - severity (high/medium/low) - one-sentence problem - the evidence
(quote the line) - suggested fix. End with "No findings" if nothing matches.
