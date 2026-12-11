# Backend latency checks

The stack is unchanged: Next.js, FastAPI, PostgreSQL/Supabase, and Render. No production migration or hosting change is required.

- PostgreSQL startup batches table grants, role memberships, row-level security metadata, and browser-role grant checks. On one disposable PostgreSQL database, the original and batched checks reported identical findings: migration owner (161 → 19 statements), restricted RLS runtime (177 → 19), and that runtime missing a required grant (177 → 19).
- The dashboard's transaction reads records and appends an audit event. It no longer acquires the global PostgreSQL lock used by application mutations. Account and session row locks keep deletion/anonymization and revocation consistent; edits and bookings still take the normal write lock. In the controlled lock test, the same 781-byte dashboard response took 773 ms before and 24 ms after while an unrelated transaction held the write lock for 750 ms.
- Readiness still verifies database connectivity with a fixed `SELECT 1`, without the extra session setup needed by normal app transactions.

The [restricted-role rehearsal](../tests/postgres_preflight_rehearsal.py) checks grants, app sign-in, dashboard audit, lock behavior, and account-deletion anonymization on disposable loopback PostgreSQL. PostgreSQL report mode also checks OCR and owner-only downloads. Lab timings demonstrate the mechanism; they are not a production latency measurement. Render Free can still sleep after idle.
