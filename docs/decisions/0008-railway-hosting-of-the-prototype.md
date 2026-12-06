# 0008 — Hosting the read-only prototype on Railway

- **Status:** Accepted — approved by Blessing on 2026-11-03
- **Changes:** adds a hosting target to the stack (CLAUDE.md §3, §13 "Database"). The research
  pipeline, its local MongoDB and every result are unchanged. The app code is unchanged
  (prototype frozen, CLAUDE.md §8).

## Context

Blessing asked to deploy the project on a separate Railway account (Afenifere Yusuff's,
project `talented-rebirth`, whose MongoDB service already existed, empty). CLAUDE.md fixes the stack,
keeps the database local (§13), and allows a cloud database only in the UK/EU. It requires
authentication and an IP allow-list for database access (§11). The group's data-governance
statement is still owed.

## Decision

1. **App only:** Railway runs the Streamlit app (`Dockerfile`) and a MongoDB holding only the
   read-only collections the app needs. The pipeline, raw dataset and training stay local.
2. **Minimal data copy:** the test-split `predictions` (71,688), all `explanations` (17,922,
   all test split), `models` (12) and `feature_importance` (108). Documents are copied
   unchanged, so displayed = stored still holds. No raw issues, changelogs, comments or labels
   leave the machine.
3. **Read-only by the database:** the app connects as `sg_app` with the `read` role only, as
   locally (`db/app_user.py`). The root login is used only to load the data.
4. **No public access, at any point:** no public domain for the app and no TCP proxy for the
   database. The data was loaded over Railway's SSH access (a key registered for this account
   only), into the container's own MongoDB. Both services are reachable only on Railway's
   private network or over SSH, which stands in for the IP allow-list.
5. **Region:** the account's default, **US West (`sfo`)**, at Blessing's choice. This is outside
   the UK/EU that CLAUDE.md §13 names for cloud databases. The data is anonymised (ADR 0007),
   derived from a CC BY 4.0 public dataset, and holds no personal data (§11).
6. **Index builds on a small volume:** the volume is 500 MB (434 MB usable), below MongoDB's
   500 MB free-space minimum for index builds. The minimum was lowered to 100 MB only while the
   7 indexes were built, then set back to 500 MB.

## Consequences

- **Viewing:** at first the app had no public URL and was reached over SSH port forwarding
  (tested 2026-11-03).
- **Amended 2026-11-04 (Blessing):** the app now has a public Railway domain,
  https://app-production-f93b.up.railway.app, so it can be opened without setup. Anyone with
  the link can view it. It shows only anonymised, aggregated outputs (ADR 0007), the app is
  read-only by database role, and the database itself stays private (no TCP proxy). Checked on
  the public link: risk list 50 rows plus limitations notice; `JBIDE-876959185a` shows 20%, Yes,
  2020-01-13.
- **Two copies of the outputs:** the local database stays the source of truth. The Railway copy
  is refreshed only by repeating the load. On 2026-11-03 it was checked against the local
  database: 89,730 documents, byte-identical BSON, 0 differences. The deployed issue page for
  `JBIDE-876959185a` showed the same values as the hand-check list (20%, Yes, 2020-01-13).
- **Cost and ownership:** the Railway account's owner pays for and controls the deployment.
- **Data governance:** the group's statement must cover this copy (where it is stored, who can
  reach it, when it is deleted).

Maintained by Group 11
