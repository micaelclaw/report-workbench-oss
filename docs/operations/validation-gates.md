# Validation Gates

The public workflow treats generated reports as incomplete until all relevant
gates pass.

## Structural Gate

`validate-hwpx` checks that an HWPX package can be opened and that required XML
entries parse. Generated reports should not move forward when this gate fails.

## Candidate Gate

Imported assistant responses are candidates, not final edits. They must preserve:

- enough source-content detail for review
- timestamped issue lines when issues exist
- paired `관련 기준:` lines for each timestamped issue
- quoted source evidence
- no invented timestamps

## Quality And History Gates

`quality-review` and `history-review` compare candidates against basic density,
format, and prior style-profile expectations. These gates are meant to focus
human review; they do not replace it.

## Submission Gate

`final-submit-check` blocks submission when the generated report is missing,
structurally invalid, lacks a passing weekly gate, or still has unresolved
capture items.
