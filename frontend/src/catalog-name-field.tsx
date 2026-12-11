'use client';

import { useEffect, useState } from 'react';
import { SuggestionField } from './suggestion-field';
import { catalogMatches, medicineBuckets } from './catalog-names.mjs';

const medicineLists = new Map<string, Promise<string[]>>();
const lazyCatalog: Record<string, () => Promise<{default: string[]}>> = {
  india: () => import('./rx-catalog/india-nlem-2022.json'),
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
  const [value, setValue] = useState(defaultValue);
  const [searching, setSearching] = useState(false);
  const [medicines, setMedicines] = useState<string[]>([]);
  const [resolved, setResolved] = useState<{key: string; unavailable: boolean} | null>(null);
  const bucketKey = kind === 'medicine' && searching && value.trim().length >= 2 ? ['india', ...medicineBuckets(value)].join(',') : '';
  useEffect(() => {
    if (!bucketKey) return;
    let active = true;
    Promise.allSettled(bucketKey.split(',').map(loadList)).then(results => {
      if (!active) return;
      const lists = results.flatMap(result => result.status === 'fulfilled' ? [result.value] : []);
      setMedicines(lists.flat());
      setResolved({key: bucketKey, unavailable: !lists.length});
    });
    return () => { active = false; };
  }, [bucketKey]);
  const loading = Boolean(bucketKey && resolved?.key !== bucketKey);
  const unavailable = Boolean(bucketKey && resolved?.key === bucketKey && resolved.unavailable);
  const matches = searching && !loading && !unavailable && (kind === 'lab' || bucketKey) ? catalogMatches(kind, value, medicines) : [];
  const status = loading ? 'Searching catalog…' : unavailable ? 'Catalog unavailable. You can still type the name.' :
    'No catalog match. You can keep the name as written.';
  return <SuggestionField {...props} value={value} items={matches} nameFor={match => match.label}
    listLabel={kind === 'lab' ? 'Lab test suggestions' : 'Matching generic medicine names'}
    onEdit={setValue} onSearch={setSearching} onSelect={match => setValue(match.value)}
    loading={loading} status={searching && value.trim().length >= 2 ? status : undefined}>
    {kind === 'medicine' && <small>Generic names from <a href="https://nppa.gov.in/en/nlem2022" target="_blank" rel="noreferrer">India’s essential medicines list</a> and <a href="https://www.nlm.nih.gov/research/umls/rxnorm/overview.html" target="_blank" rel="noreferrer">NLM RxNorm</a>. Verify the exact medicine and enter the dose as prescribed.</small>}
  </SuggestionField>;
}
