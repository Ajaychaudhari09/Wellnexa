'use client';

import { useState } from 'react';
import { Activity, ClipboardList, Clock3, Download, LockKeyhole, ShieldCheck, UsersRound } from 'lucide-react';
import { AdminPortal } from './care';
import { Alert, api, Card, Confirm, DialogForm, downloadStaffAudit, Empty, Field, Form, PageHead, Pill, Row, State, title, useLoad, when } from './ui';

const PAGE_SIZE = 25;
const ID = (value: string) => encodeURIComponent(value);
type Page = {items: any[]; offset: number; limit: number; has_more?: boolean};
type Filter = Record<string,string>;
type Target = {operation: 'revoke' | 'revokeAll' | 'lock' | 'unlock' | 'reset' | 'role'; item: any};

function query(values: Filter, pagination?: {offset: number; limit: number}) {
  const params = new URLSearchParams();
  for (const key of Object.keys(values)) if (values[key]?.trim()) params.set(key, values[key].trim());
  if (pagination) { params.set('offset', String(pagination.offset)); params.set('limit', String(pagination.limit)); }
  return params.toString();
}

function Pagination({ data, setOffset }: {data: Page; setOffset: (n: number) => void}) {
  const canGoNext = data.has_more ?? data.items.length === data.limit;
  return <div className="action-row">
    <button type="button" className="button secondary small" disabled={data.offset <= 0}
      onClick={() => setOffset(Math.max(0,data.offset - data.limit))}>Previous</button>
    <span className="muted" role="status">Page {Math.floor(data.offset / data.limit) + 1}</span>
    <button type="button" className="button secondary small" disabled={!canGoNext}
      onClick={() => setOffset(data.offset + data.limit)}>Next</button>
  </div>;
}

function Overview({version}: {version: number}) {
  const data = useLoad('/admin/overview', version);
  return <>
    <PageHead title="Staff overview" description="Read-only totals for this private staff console." />
    <Card title="Accounts and access" note="Active sessions are valid sessions, not a count of people currently online.">
      <State state={data}>{(counts: any) => <>
        <Row Icon={UsersRound} title="Patients" note={counts.users_by_role.patient} />
        <Row Icon={UsersRound} title="Clinicians" note={counts.users_by_role.doctor} />
        <Row Icon={ShieldCheck} title="Staff accounts" note={counts.users_by_role.admin} />
        <Row Icon={ShieldCheck} title="Clinician review status" note={`${counts.verified_doctors} verified · ${counts.pending_doctors} pending`} />
        <Row Icon={LockKeyhole} title="Active sessions" note={counts.active_sessions} />
        <Row Icon={ClipboardList} title="Audit events" note={counts.audit_events} />
        <Row Icon={Activity} title="Reviewed knowledge sources" note={counts.rag_source_count} />
        <Row Icon={Activity} title="Local intent classifier" note={title(counts.ml_status)} />
      </>}</State>
    </Card>
  </>;
}

function UserFilters({apply}: {apply: (f: Filter) => void}) {
  return <Form label="Apply filters" onSave={(v: Filter) => apply(v)}>
    <div className="form-grid">
      <Field name="q" label="Search account name or email" type="search" maxLength={120} />
      <Field name="role" label="Account role" options={[['','Any role'],['patient','Patient'],['doctor','Doctor'],['admin','Admin']]} />
      <Field name="verified" label="Email verification" options={[['','Any status'],['true','Verified'],['false','Not verified']]} />
      <Field name="locked" label="Access lock" options={[['','Any status'],['true','Locked'],['false','Not locked']]} />
    </div>
  </Form>;
}

function AuditFilters({apply}: {apply:(f:Filter)=>void}) {
  return <Form label="Apply filters" onSave={(v: Filter) => {
    if (v.start && v.end && v.start > v.end) throw new Error('The end date must be on or after the start date.');
    apply({action:v.action,category:v.category,subject:v.subject,
      from_ts:v.start ? String(Date.parse(v.start + 'T00:00:00Z') / 1000) : '',
      to_ts:v.end ? String(Date.parse(v.end + 'T23:59:59Z') / 1000) : ''});
  }}>
    <div className="form-grid">
      <Field name="action" label="Action" maxLength={60} />
      <Field name="category" label="Category" maxLength={60} />
      <Field name="subject" label="Subject ID" maxLength={64} />
      <Field name="start" label="From date (UTC)" type="date" />
      <Field name="end" label="Through date (UTC)" type="date" />
    </div>
  </Form>;
}

function StaffPage({page,change,version,user}: any) {
  const [filters,setFilters] = useState<Filter>({});
  const [offset,setOffset] = useState(0);
  const [target,setTarget] = useState<Target|null>(null);
  const [exporting,setExporting] = useState(false);
  const [exportError,setExportError] = useState('');
  const path = {users:'/admin/users/query',sessions:'/admin/sessions',audit:'/admin/audit/query'}[page as 'users'|'sessions'|'audit'];
  const data = useLoad(path + '?' + query(filters,{offset,limit:PAGE_SIZE}),version);
  function apply(next: Filter) { setOffset(0);setFilters(next);setExportError(''); }
  const config = {
    users:['Users and roles','Search user identities and manage access without reading health records.'],
    sessions:['Active sessions','Revoke individual sessions. Active does not mean the user is online now.'],
    audit:['Audit trail','Filter recorded activity by exact action, category, subject, or date.'],
  }[page as 'users'|'sessions'|'audit'];

  async function exportAudit(format: 'csv' | 'json') {
    if (exporting) return;
    setExporting(true);setExportError('');
    try {
      await downloadStaffAudit(format,query(filters));
    } catch (err) { setExportError((err as Error).message); }
    finally { setExporting(false); }
  }

  function actionText(target: Target) {
    return {
      revoke:['Revoke this session','The selected session will be signed out.'],
      revokeAll:['Revoke all sessions','This account will be signed out on its devices.'],
      lock:['Lock account','The account will be blocked from signing in.'],
      unlock:['Unlock account','Existing credentials and authenticator requirements stay in place.'],
      reset:['Reset failed sign-in counter','This clears the failure counter and its temporary sign-in lock. It does not remove a staff suspension or change the password.'],
      role:['Change account role','The account’s existing sessions will be revoked.'],
    }[target.operation];
  }
  function save(target: Target) {
    const item = ID(target.item.id);
    if(target.operation === 'revoke') return api('/admin/sessions/' + item + '/revoke','POST');
    if(target.operation === 'revokeAll') return api('/admin/users/' + item + '/revoke-all-sessions','POST');
    if(target.operation === 'reset') return api('/admin/users/' + item,'PATCH',{reset_failed_logins:true});
    return api('/admin/users/' + item,'PATCH',{locked:target.operation === 'lock'});
  }

  return <>
    <PageHead title={config[0]} description={config[1]} />
    {page === 'users' && <Card title="Find accounts"><UserFilters apply={apply}/></Card>}
    {page === 'audit' && <Card title="Filter audit trail">
      <AuditFilters apply={apply}/>
      <div className="action-row">
        <button type="button" className="button secondary small" disabled={exporting} onClick={() => exportAudit('csv')}><Download size={16}/>Export CSV</button>
        <button type="button" className="button secondary small" disabled={exporting} onClick={() => exportAudit('json')}><Download size={16}/>Export JSON</button>
      </div>
      {exporting && <p role="status">Preparing a capped audit export…</p>}
      {exportError && <Alert danger>{exportError}</Alert>}
    </Card>}
    <Card title={config[0]}>
      <State state={data}>{(result: Page) => <>
        {result.items.length === 0 && <Empty>No results on this page.</Empty>}
        {page === 'users' && result.items.map(item => <Row key={item.id} Icon={UsersRound} title={item.name || item.email}
          note={item.email + ' · ' + (item.email_verified ? 'Email verified' : 'Email not verified')}>
          <Pill value={item.role}/>
          {item.locked && <Pill value="locked"/>}
          {item.role !== 'admin' && item.id !== user?.id && <>
            <button type="button" className="button secondary small" onClick={() => setTarget({operation:item.locked ? 'unlock':'lock',item})}>{item.locked ? 'Unlock':'Lock'}</button>
            <button type="button" className="button secondary small" onClick={() => setTarget({operation:'reset',item})}>Reset failures</button>
            <button type="button" className="button secondary small" onClick={() => setTarget({operation:'revokeAll',item})}>Revoke sessions</button>
          </>}
          {item.role !== 'doctor' && item.id !== user?.id && <button type="button" className="button secondary small" onClick={() => setTarget({operation:'role',item})}>Change role</button>}
        </Row>)}
        {page === 'sessions' && result.items.map(item => <Row key={item.id} Icon={Clock3} title={item.email || 'Account'}
          note={`${title(item.role)} · Expires ${when(item.expires)}`}>
          <Pill value={item.revoked ? 'revoked' : item.expires * 1000 <= Date.now() ? 'expired' : 'active'}/>
          {!item.revoked && item.expires * 1000 > Date.now() && item.role !== 'admin' && <button type="button" className="button secondary small" onClick={() => setTarget({operation:'revoke',item})}>Revoke</button>}
        </Row>)}
        {page === 'audit' && result.items.map(item => <Row key={item.id} Icon={ClipboardList}
          title={title(item.action) + ' · ' + title(item.category)}
          note={when(item.time) + ' · Actor ' + (item.actor || 'anonymous') + (item.subject ? ' · Subject ' + item.subject : '')}/>)}
        <Pagination data={result} setOffset={setOffset}/>
      </>}</State>
    </Card>
    {target?.operation === 'role' && <DialogForm title={'Change role for ' + target.item.name} label="Change role" close={() => setTarget(null)} onDone={change}
      onSave={(values: any) => api('/admin/users/' + ID(target.item.id) + '/role','PATCH',values)}>
      <p>{actionText(target)[1]}</p>
      <Field label="Role" name="role" options={['patient','admin']} defaultValue={target.item.role}/>
    </DialogForm>}
    {target && target.operation !== 'role' && <Confirm title={actionText(target)[0] + '?'} label={actionText(target)[0]}
      close={() => setTarget(null)} onDone={change} onSave={() => save(target)}>
      <p>{actionText(target)[1]}</p><p>{target.item.email}</p>
    </Confirm>}
  </>;
}

export function StaffConsole(props: any) {
  if (props.page === 'staff-overview') return <Overview version={props.version}/>;
  if (props.page === 'verifications' || props.page === 'knowledge') return <AdminPortal {...props}/>;
  return <StaffPage key={props.page} {...props}/>;
}
