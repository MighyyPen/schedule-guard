# 0007 — Display id length and uniqueness

- **Status:** Accepted — approved by marvel on 2026-10-24
- **Changes:** the field contract's `display_id` format (`docs/data_model.md`, ADR 0005). The
  field name and type are unchanged.

## Context

The approved contract defined `display_id` as `<project>-<6 hex>`: the first 6 hex characters of
a salted SHA-256 of `issue_id`. Before the app was built on it, the stored ids were checked for
uniqueness:

- **6 hex (16.7 million values):** 8 colliding ids among the 29,826 labelled issues, as the
  birthday paradox predicts. The test period happened to have none.
- **8 hex:** 0 collisions on the real data, but 100,000 ids in one project collide (about 1.2
  expected). Stage 7's response-time tests must run at 100,000 issues.
- **10 hex:** about 0.005 expected collisions at 100,000 ids; 0 on the real data.

Two issues sharing a display id would make the app show the wrong issue's explanation.

## Decision

1. **New format:** `display_id` = `<project>-<10 hex>`, e.g. `JBIDE-6f38b9a2c1`
   (`models/display.py`, `DISPLAY_HEX = 10`).
2. **Uniqueness enforced:** storing predictions raises `DisplayIdCollision` if two different
   issues would share a display id. A collision fails the pipeline instead of reaching the app.

## Consequences

- **Re-stored records:** predictions and explanations were re-stored with the new ids (same
  model versions). No result changes: display ids are labels, not inputs.
- **Anonymity unchanged:** ids are still derived from `issue_id` with a fixed salt; Jira keys
  are never shown.

Maintained by Group 11
