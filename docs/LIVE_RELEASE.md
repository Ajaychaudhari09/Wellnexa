# WellNexa production releases

`release/wellnexa-live` is the production source branch. Start changes on a separate branch, open a pull request into this release branch, and wait for Verify WellNexa to pass before merging. GitHub does not see uncommitted laptop changes. Do not push environment files, database exports, or real patient records.

Vercel builds the frontend from the release branch. Render builds the normal backend from the same branch after CI checks pass. These builds finish independently; maintain API compatibility during a rollout. Check the live frontend and the backend `/ready` and `/api/status` after a release. For local source parity, run `git pull --ff-only` in the clean WellNexa-Live-Release checkout; do not reset a working copy with local changes.

Local Admin and classroom accounts are intentionally separate from normal production. This workflow only releases code; it never copies or synchronizes data or credentials.
