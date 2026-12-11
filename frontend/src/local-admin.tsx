'use client';

import React, { useState } from 'react';
import { Activity, FileText, RefreshCw, Search, ShieldCheck, UsersRound } from 'lucide-react';
import { Add, api, Card, Confirm, DialogForm, Empty, Field, Modal, PageHead, Pill, Row, State, title, useLoad, when } from './ui';
import './local-admin.css';

type Account = {
  id: string;
  name: string;
  email: string;
  role: 'admin' | 'doctor' | 'patient';
  registration: string | null;
  verified: boolean | number;
  active: boolean;
  nexa_limit: number | null;
  protected?: boolean;
  usage?: {sign_ins: number; nexa_questions: number; last_active: number | null};
};
type AuditEvent = {id: number | string; action: string; category: string; time: number; actor: string | null; subject: string | null};
type Source = {id: string; url: string; title: string; publisher: string; approver: string};
type Counts = {current_accounts: number; registrations: number; sign_ins: number; signed_in_users: number};
type Operations = {window_days: number; documents: {total: number; queued: number; running: number; finished: number};
  activity: {uploads: number; confirmations: number; retries: number; failed_sign_ins: number; refresh_reuse: number; nexa_questions: number}};
type Dialog = {kind: 'manage' | 'approve' | 'access' | 'limits' | 'revoke' | 'delete' | 'role'; account: Account}
  | {kind: 'remove'; source: Source} | {kind: 'source'};

const PAGES: Record<string,[string,string]> = {
  users: ['User management','Manage access and usage limits without opening patient records.'],
  operations: ['Operations','Review account activity, document processing and security events.'],
  verifications: ['Doctor verifications','Verify a clinician’s identity and council registration before granting access.'],
  knowledge: ['Knowledge sources','Manage the reviewed public material used by Nexa.'],
  audit: ['Audit log','Review administrative and account activity. Patient health content is not displayed.'],
};
const PAGE_SIZE = 20;
const number = (value: number) => value.toLocaleString('en-IN');
const userPath = (account: Account) => '/admin/users/' + encodeURIComponent(account.id);

function Metrics({items}: {items: [string, number][]}) {
  return <dl className="admin-metrics">{items.map(([label, value]) => <div className="admin-metric" key={label}>
    <dt>{label}</dt><dd>{number(value)}</dd>
  </div>)}</dl>;
}

function AccountDirectory({items, manage}: {items: Account[]; manage: (account: Account) => void}) {
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('all');
  const [role, setRole] = useState('all');
  const [batch, setBatch] = useState(0);
  const term = query.trim().toLocaleLowerCase();
  const matches = items.filter(item => (!term || (item.name + ' ' + item.email).toLocaleLowerCase().includes(term)) &&
    (status === 'all' || (status === 'active') === item.active) && (role === 'all' || role === item.role));
  const last = Math.max(0, Math.ceil(matches.length / PAGE_SIZE) - 1);
  const activeBatch = Math.min(batch, last);
  const start = activeBatch * PAGE_SIZE;
  return <>
    <Metrics items={[
      ['Total accounts',items.length], ['Active',items.filter(item => item.active).length], ['Deactivated',items.filter(item => !item.active).length],
    ]}/>
    <Card title="Accounts" className="admin-table-card">
      <div className="admin-controls">
        <Field label="Search accounts" type="search" placeholder="Name or email" value={query}
          onChange={(event: React.ChangeEvent<HTMLInputElement>) => {setQuery(event.target.value);setBatch(0);}}/>
        <Field label="Account status" options={ [['all','All statuses'],['active','Active'],['deactivated','Deactivated']] } value={status}
          onChange={(event: React.ChangeEvent<HTMLSelectElement>) => {setStatus(event.target.value);setBatch(0);}}/>
        <Field label="Account role" options={ [['all','All roles'],['patient','Patient'],['doctor','Doctor'],['admin','Admin']] } value={role}
          onChange={(event: React.ChangeEvent<HTMLSelectElement>) => {setRole(event.target.value);setBatch(0);}}/>
      </div>
      {matches.length ? <>
        <table role="table" className="admin-table" aria-label="Accounts">
          <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Account</th><th role="columnheader" scope="col">Role</th><th role="columnheader" scope="col">Status</th><th role="columnheader" scope="col">Nexa limit</th><th role="columnheader" scope="col">7-day usage</th><th role="columnheader" scope="col">Actions</th></tr></thead>
          <tbody role="rowgroup">{matches.slice(start, start + PAGE_SIZE).map(item => <tr role="row" key={item.id}>
            <th role="rowheader" scope="row"><strong>{item.name}</strong><span className="admin-account-email">{item.email}</span></th>
            <td role="cell" data-label="Role">{title(item.role)}</td>
            <td role="cell" data-label="Status"><Pill value={item.active ? 'active' : 'deactivated'}/></td>
            <td role="cell" data-label="Nexa limit">{item.role !== 'patient' ? '—' : item.nexa_limit == null ? 'Default' : item.nexa_limit + ' / 5 min'}</td>
            <td role="cell" data-label="7-day usage">{item.usage ? <>
              <span className="admin-usage">{number(item.usage.sign_ins)} {item.usage.sign_ins === 1 ? 'sign-in' : 'sign-ins'}</span>
              <span className="admin-usage">{number(item.usage.nexa_questions)} Nexa {item.usage.nexa_questions === 1 ? 'question' : 'questions'}</span>
            </> : 'Unavailable'}</td>
            <td role="cell" className="admin-table-actions"><button type="button" className="button secondary small" aria-label={'Manage ' + item.name + ' (' + item.email + ')'}
              onClick={() => manage(item)}>Manage</button></td>
          </tr>)}</tbody>
        </table>
        <div className="admin-pagination">
          <p role="status">Showing {number(start + 1)}–{number(Math.min(start + PAGE_SIZE,matches.length))} of {number(matches.length)} accounts</p>
          {last > 0 && <div className="action-row"><button type="button" className="button secondary small" disabled={activeBatch === 0} onClick={() => setBatch(activeBatch - 1)}>Previous</button>
            <button type="button" className="button secondary small" disabled={activeBatch === last} onClick={() => setBatch(activeBatch + 1)}>Next</button></div>}
        </div>
      </> : <Empty Icon={Search}>No accounts match these filters.</Empty>}
    </Card>
  </>;
}

export function AdminPortal({page, user, change, version}: {page:string; user?: {id:string}; change:()=>void; version:number}) {
  const forUsers = page === 'users' || page === 'verifications';
  const users = useLoad(forUsers ? '/admin/users' : null, version, true);
  const activity = useLoad(page === 'operations' ? '/admin/account-activity' : null, version, true);
  const operations = useLoad(page === 'operations' ? '/admin/operations' : null, version, true);
  const audit = useLoad(page === 'audit' ? '/admin/audit' : null, version, true);
  const knowledge = useLoad(page === 'knowledge' ? '/admin/knowledge' : null, version, true);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [feedback, setFeedback] = useState('');
  const [auditCount, setAuditCount] = useState(50);
  const close = () => setDialog(null);
  const done = (message: string) => {setFeedback(message);change();};
  const open = (target: Dialog) => {setFeedback('');setDialog(target);};
  const [heading, description] = PAGES[page] ?? PAGES.users;
  const selected = dialog && 'account' in dialog ? dialog.account : null;
  return <div className="local-admin">
    <PageHead title={heading} description={description}>
      <button type="button" className="button secondary" onClick={() => {setFeedback('');change();}}>
        <RefreshCw size={16} aria-hidden="true"/>Refresh
      </button>
      {page === 'knowledge' && <Add onClick={() => open({kind:'source'})}>Add source</Add>}
    </PageHead>
    <p className="muted">Local database only. This console does not manage accounts on the live website.</p>
    {feedback && <p className="admin-feedback" role="status">{feedback}</p>}
    {page === 'users' && <State state={users}>{(items: Account[]) => <AccountDirectory items={items} manage={account => open({kind:'manage',account})}/>}</State>}
    {page === 'verifications' && <Card title="Verification queue">
      <State state={users}>{(items: Account[]) => {
        const pending = items.filter(item => item.role === 'doctor' && item.active && !item.verified);
        return pending.length ? pending.map(account => <Row key={account.id} Icon={ShieldCheck} title={account.name}
          note={account.email + (account.registration ? ' · Registration ' + account.registration : '')}>
          <Pill value="pending"/><button type="button" className="button primary small" onClick={() => open({kind:'approve',account})}>Verify doctor</button>
        </Row>) : <Empty Icon={ShieldCheck}>No active clinician accounts are awaiting verification.</Empty>;
      }}</State>
    </Card>}
    {page === 'operations' && <>
      <Card title="Account activity" note="Last 7 days, except current accounts. Sign-ins exclude signup, session refresh and demo shortcuts.">
        <State state={activity}>{(c: Counts) => <Metrics items={[
          ['Current accounts',c.current_accounts],['Registrations',c.registrations],['Successful sign-ins',c.sign_ins],['Distinct accounts signed in',c.signed_in_users],
        ]}/>}</State>
      </Card>
      <State state={operations}>{(data: Operations) => <>
        <Card title="Document processing" note="Current job and document counts only. Files and extracted text are not shown.">
          <Metrics items={ [['Documents',data.documents.total],['Queued',data.documents.queued],['Running',data.documents.running],['Finished',data.documents.finished]] }/>
        </Card>
        <Card title={'Usage and security · last ' + data.window_days + ' days'}>
          <Metrics items={[
            ['Document uploads',data.activity.uploads], ['Review confirmations',data.activity.confirmations], ['OCR retries',data.activity.retries],
            ['Failed sign-ins',data.activity.failed_sign_ins], ['Session replay events',data.activity.refresh_reuse], ['Nexa questions',data.activity.nexa_questions],
          ]}/>
        </Card>
      </>}</State>
    </>}
    {page === 'audit' && <Card title="Recent activity" note="Up to 500 newest events. Account IDs are shown instead of clinical details.">
      <State state={audit}>{(items: AuditEvent[]) => items.length ? <>
        <table role="table" className="admin-table admin-audit" aria-label="Audit events">
          <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Event</th><th role="columnheader" scope="col">Time</th><th role="columnheader" scope="col">Actor ID</th><th role="columnheader" scope="col">Subject ID</th></tr></thead>
          <tbody role="rowgroup">{items.slice(0,auditCount).map(item => <tr role="row" key={item.id}>
            <th role="rowheader" scope="row">{title(item.action)} · {title(item.category)}</th><td role="cell" data-label="Time">{when(item.time)}</td>
            <td role="cell" data-label="Actor ID">{item.actor ? <code>{item.actor}</code> : 'Anonymous'}</td>
            <td role="cell" data-label="Subject ID">{item.subject ? <code>{item.subject}</code> : '—'}</td>
          </tr>)}</tbody>
        </table>
        {items.length > auditCount && <div className="admin-pagination"><p>Showing {auditCount} of {items.length} events</p>
          <button type="button" className="button secondary small" onClick={() => setAuditCount(auditCount + 50)}>Show more events</button></div>}
      </> : <Empty Icon={Activity}>No activity recorded yet.</Empty>}</State>
    </Card>}
    {page === 'knowledge' && <Card title="Reviewed sources">
      <State state={knowledge}>{(items: Source[]) => items.length ? items.map(source => <Row key={source.id} Icon={FileText}
        title={<a href={source.url} target="_blank" rel="noreferrer">{source.title}</a>} note={source.publisher + ' · Approved by ' + source.approver}>
        <button type="button" className="button small secondary" onClick={() => open({kind:'remove',source})}>Remove</button>
      </Row>) : <Empty Icon={FileText}>No sources have been added.</Empty>}</State>
    </Card>}

    {dialog?.kind === 'manage' && selected && <Modal title={'Manage ' + selected.name} close={close}>
      <p className="muted admin-account-email">{selected.email} · {title(selected.role)} · {selected.active ? 'Active' : 'Deactivated'}</p>
      {selected.usage && <dl className="admin-account-activity">
        <div><dt>Sign-ins · last 7 days</dt><dd>{number(selected.usage.sign_ins)}</dd></div>
        <div><dt>Nexa questions · last 7 days</dt><dd>{number(selected.usage.nexa_questions)}</dd></div>
        <div><dt>Last recorded activity</dt><dd>{selected.usage.last_active ? when(selected.usage.last_active) : 'None recorded'}</dd></div>
      </dl>}
      {!selected.active && selected.protected && <p className="muted">Permanent deletion is unavailable for this protected account.</p>}
      {selected.role === 'admin' || selected.id === user?.id ? <p>This account is protected from changes in User management.</p> :
        <div className="admin-manage-actions">
          <button type="button" className="button secondary" onClick={() => open({kind:'access',account:selected})}>{selected.active ? 'Deactivate account' : 'Reactivate account'}</button>
          <button type="button" className="button secondary" onClick={() => open({kind:'revoke',account:selected})}>Revoke sessions</button>
          {selected.role === 'patient' && <>
            <button type="button" className="button secondary" onClick={() => open({kind:'limits',account:selected})}>Set Nexa limit</button>
            <button type="button" className="button secondary" onClick={() => open({kind:'role',account:selected})}>Change role</button>
          </>}
          {selected.role === 'doctor' && selected.active && !selected.verified &&
            <button type="button" className="button secondary" onClick={() => open({kind:'approve',account:selected})}>Verify doctor</button>}
          {!selected.active && !selected.protected && <button type="button" className="button admin-danger" onClick={() => open({kind:'delete',account:selected})}>Permanently delete account</button>}
        </div>}
    </Modal>}
    {dialog?.kind === 'access' && selected && <Confirm title={(selected.active ? 'Deactivate ' : 'Reactivate ') + selected.name + '?'}
      label={selected.active ? 'Deactivate account' : 'Reactivate account'} close={close}
      onDone={() => done(selected.active ? 'Account deactivated and sessions revoked.' : 'Account reactivated. The user can sign in again.')}
      onSave={() => api(userPath(selected) + '/access','PATCH',{active:!selected.active})}>
      {selected.active ? 'This signs the user out and blocks new sign-ins until you reactivate the account. It does not delete records.' :
        'This restores the ability to sign in. The user’s previous sessions stay revoked.'}
    </Confirm>}
    {dialog?.kind === 'revoke' && selected && <Confirm title={'Revoke sessions for ' + selected.name + '?'} label="Revoke sessions" close={close}
      onSave={async () => {const result = await api(userPath(selected) + '/revoke-sessions','POST');done(result.revoked + (result.revoked === 1 ? ' session revoked.' : ' sessions revoked.'));}}>
      This signs the user out of all sessions without deactivating the account.
    </Confirm>}
    {dialog?.kind === 'limits' && selected && <DialogForm title={'Nexa limit for ' + selected.name} label="Save limit" close={close}
      onDone={() => done('Nexa limit updated.')} onSave={(values: {limit:string}) =>
        api(userPath(selected) + '/limits','PATCH',{nexa_limit:values.limit === '' ? null : Number(values.limit)})}>
      <Field label="Questions per 5 minutes" name="limit" type="number" min="1" max="20" step="1"
        defaultValue={selected.nexa_limit ?? ''} hint="Enter 1–20, or leave blank to restore the default (20)."/>
    </DialogForm>}
    {dialog?.kind === 'delete' && selected && <DialogForm title={'Permanently delete ' + selected.name + '?'} label="Permanently delete account"
      close={close} onDone={() => done('Account permanently deleted.')} onSave={(values: {confirmation:string}) => {
        if (values.confirmation !== 'DELETE ACCOUNT') throw new Error('Type DELETE ACCOUNT exactly to continue.');
        return api(userPath(selected),'DELETE',{confirmation:values.confirmation});
      }}>
      <p>This cannot be undone. The server checks that the account is deactivated and eligible for deletion.</p>
      <Field label="Type DELETE ACCOUNT" name="confirmation" pattern="DELETE ACCOUNT" autoComplete="off" required/>
    </DialogForm>}
    {dialog?.kind === 'approve' && selected && <Confirm title={'Verify ' + selected.name + '?'} label="Verify doctor" close={close}
      onDone={() => done('Clinician verified.')} onSave={() => api(userPath(selected) + '/approve','POST')}>
      Confirm you checked the clinician’s identity and registration with the relevant authority.
    </Confirm>}
    {dialog?.kind === 'role' && selected && <DialogForm title={'Change role for ' + selected.name} label="Change role" close={close}
      onDone={() => done('Account role updated and sessions revoked.')} onSave={(values: {role:string}) => api(userPath(selected) + '/role','PATCH',values)}>
      <Field label="Role" name="role" options={['patient','admin']} defaultValue={selected.role}/>
      <p>Admin roles require a separate eligible staff account with an authenticator. Do not use a patient account for staff work.</p>
    </DialogForm>}
    {dialog?.kind === 'source' && <DialogForm title="Add reviewed source" label="Approve source" close={close} onDone={() => done('Source approved.')}
      onSave={(values: any) => api('/admin/knowledge','POST',values)}>
      <Field label="Title" name="title" required maxLength={200}/><Field label="Publisher" name="publisher" required maxLength={200}/>
      <Field label="Source URL" name="url" type="url" required/><Field label="Licence or permission" name="license" required maxLength={200}/>
      <Field label="Reviewed summary" name="summary" area minLength={30} required/>
      <p className="muted">Use a reputable public health source, and confirm this summary accurately reflects it.</p>
    </DialogForm>}
    {dialog?.kind === 'remove' && <Confirm title="Remove knowledge source?" label="Remove source" close={close} onDone={() => done('Source removed.')}
      onSave={() => api('/admin/knowledge/' + encodeURIComponent(dialog.source.id),'DELETE')}>
      Nexa will no longer retrieve this source for new questions.
    </Confirm>}
  </div>;
}
