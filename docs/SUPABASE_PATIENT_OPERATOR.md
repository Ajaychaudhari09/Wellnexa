# Local patient operator for a Supabase deployment

The local Admin Console still manages only its local database. This optional **workstation command** manages live patient access through a separate named PostgreSQL login. It neither publishes admin routes nor gives the web frontend access to Supabase credentials. The public synthetic doctors are virtual booking profiles and remain outside account management.

The command looks up only one exact patient email. It can inspect verification/access status, deactivate, reactivate, or revoke existing sessions. Changes require a reason code and typed confirmation. Deactivation and revocation invalidate sessions; reactivation does not restore them. Each action records the named login and a reason code in a private audit table. No records can be browsed or exported through this operator, and it cannot delete accounts, change global quotas, or approve doctors.

## Before any production cutover

Rehearse against a disposable PostgreSQL/Supabase database, take a restorable backup, then apply migration `0006_patient_operator` with the **migration owner**, never the app login. Coordinate deployment of matching backend code because the application checks the Alembic revision. An old backend must not restart on this newer schema. Keep the hosted admin route disabled.

A Supabase operator who already has authority should provision a **named** PostgreSQL login with a unique password using the approved secret workflow. Do not reuse the Supabase owner, service role, or app runtime login. The named role must have no direct table access, elevated role memberships or rights, and no access to the separate doctor reviewer role. Create the group and grant access privately with the database owner (replace `named_patient_operator` with the actual caller role):

```sql
CREATE ROLE wellnexa_patient_operator NOLOGIN;
GRANT USAGE ON SCHEMA wellnexa_ops TO wellnexa_patient_operator;
GRANT EXECUTE ON FUNCTION wellnexa_ops.patient_access(text,text,text) TO wellnexa_patient_operator;
GRANT wellnexa_patient_operator TO named_patient_operator;
```

Inspect the role's effective privileges, including inherited PUBLIC grants, before handing over access. Keep the runtime login’s existing `SELECT` on users, but it must **not** be able to update `public.users.operator_disabled` or execute the private operator function. Do not add the private schema to Supabase’s exposed schemas. Use the direct or **session-mode** TLS endpoint with `sslmode=verify-full` and an expected project reference; only supply the connection in local secret storage. Rotate or revoke operator access if the workstation is no longer trusted.

Set `WELLNEXA_EXPECTED_SUPABASE_PROJECT` to the approved project reference and `WELLNEXA_PATIENT_OPERATOR_URL` to the private named connection. Examples:

```text
python -m backend.operator_patients inspect qa-patient@example.invalid
python -m backend.operator_patients deactivate qa-patient@example.invalid --reason security
python -m backend.operator_patients reactivate qa-patient@example.invalid --reason support_request
python -m backend.operator_patients revoke_sessions qa-patient@example.invalid --reason security
```

For rollout verification, use only disposable test accounts. Confirm that a real signed-in test session is revoked, new sign-in is refused while deactivated, and only a fresh sign-in works after reactivation. Do not use a real person's account to test a mutation.
