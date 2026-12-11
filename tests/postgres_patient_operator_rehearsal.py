"""Run once against a fresh disposable loopback DB migrated to head."""
import os
from urllib.parse import urlsplit

import psycopg
from sqlalchemy import create_engine

from backend import store
from backend.operator_patients import perform

url = os.environ["WELLNEXA_OPERATOR_REHEARSAL_URL"]
uri = urlsplit(url)
assert uri.scheme == "postgresql" and uri.hostname == "127.0.0.1"
assert uri.path == "/wellnexa_pg_test_operator" and not uri.query
patient = "a" * 32
doctor = "b" * 32
email = "synthetic-patient@example.invalid"


def denial(conn, query, state, params=()):
    try:
        with conn.transaction():
            conn.execute(query, params)
    except psycopg.Error as exc:
        assert exc.sqlstate == state, (query, exc.sqlstate)
    else:
        raise AssertionError(f"Unexpected authorization: {query}")


with psycopg.connect(url, autocommit=True) as owner:
    owner.execute("CREATE ROLE wellnexa_patient_operator NOLOGIN")
    for role in ("qa_named_operator", "qa_runtime", "anon", "authenticated", "service_role"):
        owner.execute(psycopg.sql.SQL("CREATE ROLE {} LOGIN").format(psycopg.sql.Identifier(role)))
    owner.execute("GRANT USAGE ON SCHEMA wellnexa_ops TO wellnexa_patient_operator")
    owner.execute("GRANT EXECUTE ON FUNCTION wellnexa_ops.patient_access(text,text,text) TO wellnexa_patient_operator")
    owner.execute("GRANT wellnexa_patient_operator TO qa_named_operator")
    owner.execute("GRANT SELECT,INSERT ON public.users TO qa_runtime")
    owner.execute("GRANT UPDATE(failures) ON public.users TO qa_runtime")
    owner.execute("INSERT INTO users(id,email,name,role,password,email_verified) VALUES (%s,%s,'QA Patient','patient','not-a-login-hash',1),(%s,'synthetic-doctor@example.invalid','QA Doctor','doctor','not-a-login-hash',1)", (patient,email,doctor))
    owner.execute("INSERT INTO sessions(id,user_id,expires) VALUES ('patient-session',%s,9000000000),('doctor-session',%s,9000000000)", (patient,doctor))
    with psycopg.connect(url, user="qa_named_operator", autocommit=True) as op:
        denial(op,"SELECT password FROM public.users","42501")
        denial(op,"SELECT * FROM wellnexa_ops.patient_access_audit","42501")
        denial(op,"UPDATE public.users SET operator_disabled = false","42501")
        denial(op,"SELECT * FROM wellnexa_ops.patient_access(%s,'deactivate','security')","22023",("synthetic-doctor@example.invalid",))
        assert perform(op,email,"inspect")[:3] == (patient,False,True)
        assert perform(op,email,"deactivate","security")[:3] == (patient,True,True)
        store.PRODUCTION = True
        runtime = create_engine(f"postgresql+psycopg://qa_runtime@127.0.0.1:{uri.port or 5432}/wellnexa_pg_test_operator")
        try:
            with runtime.connect() as sql:
                db = store._PgConn(sql)
                assert not store.account_active(db, patient)
                fetched = db.execute("SELECT * FROM users WHERE id=?", (patient,)).fetchone()
                assert not store.account_active(db, patient, user_row=fetched)
            assert owner.execute("SELECT revoked FROM public.sessions WHERE id='patient-session'").fetchone() == (1,)
            assert owner.execute("SELECT revoked FROM public.sessions WHERE id='doctor-session'").fetchone() == (0,)
            assert perform(op,email,"reactivate","support_request")[:3] == (patient,False,True)
            with runtime.connect() as sql:
                assert store.account_active(store._PgConn(sql),patient)
            assert owner.execute("SELECT revoked FROM public.sessions WHERE id='patient-session'").fetchone() == (1,)
            owner.execute("INSERT INTO sessions(id,user_id,expires) VALUES ('fresh-session',%s,9000000000)",(patient,))
            assert perform(op,email,"revoke_sessions","policy")[:3] == (patient,False,True)
            assert owner.execute("SELECT revoked FROM public.sessions WHERE id='fresh-session'").fetchone() == (1,)
        finally:
            runtime.dispose()
            store.PRODUCTION = False
    for role in ("qa_runtime","anon","authenticated","service_role"):
        with psycopg.connect(url,user=role,autocommit=True) as unauth:
            denial(unauth,"SELECT * FROM wellnexa_ops.patient_access(%s,'inspect',NULL)","42501",(email,))
    with psycopg.connect(url,user="qa_runtime",autocommit=True) as rt:
        denial(rt,"UPDATE public.users SET operator_disabled=false","42501")
    assert owner.execute("SELECT operator_name,action FROM wellnexa_ops.patient_access_audit ORDER BY id").fetchall() == [
        ("qa_named_operator","inspect"),("qa_named_operator","deactivate"),("qa_named_operator","reactivate"),
        ("qa_named_operator","revoke_sessions"),
    ]
print("PASS: real PostgreSQL migration, named privileges, patient scope, access enforcement, session revocation, and audit")
