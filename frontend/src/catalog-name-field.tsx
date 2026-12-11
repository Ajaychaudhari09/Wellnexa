'use client';

import { useEffect, useId, useState } from 'react';
import { Field } from './ui';
import { catalogMatches, medicineBuckets } from './catalog-names.mjs';
import './catalog-name-field.css';

const medicineLists = new Map<string, Promise<string[]>>();
const lazyCatalog: Record<string, () => Promise<{default: string[]}>> = {
  'a-f': () => import('./rx-catalog/rx-a-f.json'),
  'g-l': () => import('./rx-catalog/rx-g-l.json'),
  'm-r': () => import('./rx-catalog/rx-m-r.json'),
  's-z': () => import('./rx-catalog/rx-s-z.json'),
};

function loadList(bucket: string) {
  const existing = medicineLists.get(bucket);
  if (existing) return existing;
  const request = lazyCatalog[bucket]().then(module => module.default).catch(error => {
    medicineLists.delete(bucket);
    throw error;
  });
  medicineLists.set(bucket, request);
  return request;
}

export function CatalogNameField({ kind, defaultValue = '', ...props }: {kind: 'medicine' | 'lab'; defaultValue?: string; [key: string]: any}) {
  const id = useId();
  const [value, setValue] = useState(defaultValue);
  const [searching, setSearching] = useState(false);
  const [medicines, setMedicines] = useState<string[]>([]);
  const [resolved, setResolved] = useState<{key: string; unavailable: boolean} | null>(null);
  const bucketKey = kind === 'medicine' && searching && value.trim().length >= 2 ? medicineBuckets(value).join(',') : '';
  useEffect(() => {
    if (!bucketKey) return;
    let active = true;
    Promise.all(bucketKey.split(',').map(loadList)).then(lists => {
      if (active) { setMedicines(lists.flat()); setResolved({key: bucketKey, unavailable: false}); }
    }).catch(() => {
      if (active) { setMedicines([]); setResolved({key: bucketKey, unavailable: true}); }
    });
    return () => { active = false; };
  }, [bucketKey]);
  const loading = Boolean(bucketKey && resolved?.key !== bucketKey);
  const unavailable = Boolean(bucketKey && resolved?.key === bucketKey && resolved.unavailable);
  const matches = searching && !loading && !unavailable && (kind === 'lab' || bucketKey) ? catalogMatches(kind, value, medicines) : [];
  const status = loading ? 'Searching catalog…' : unavailable ? 'Catalog unavailable. You can still type the name.' :
    'No catalog match. You can keep the name as written.';
  return <div className="catalog-name"
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setSearching(false); }}
    onKeyDown={event => { if (event.key === 'Escape' && searching) { event.stopPropagation(); setSearching(false); } }}>
    <Field {...props} id={id} value={value} autoComplete="off" onFocus={() => setSearching(true)} onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
      setValue(event.target.value); setSearching(true);
    }}/>
    {searching && value.trim().length >= 2 && matches.length === 0 && <small role="status">{status}</small>}
    {matches.length > 0 && <div className="catalog-name-options" role="group" aria-label={kind === 'lab' ? 'Lab test suggestions' : 'Medicine name suggestions'}>
      {matches.map((match: {value: string; label: string}) => <button key={match.value} type="button"
        className="button small secondary" onClick={() => { setValue(match.value); document.getElementById(id)?.focus(); setSearching(false); }}>
        {match.label}
      </button>)}
      {kind === 'medicine' && <small>Generic names from <a href="https://www.nlm.nih.gov/research/umls/rxnorm/overview.html" target="_blank" rel="noreferrer">NLM RxNorm</a>. Verify the exact medicine and enter the dose as prescribed.</small>}
    </div>}
  </div>;
}
