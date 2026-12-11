'use client';

import { useState } from 'react';
import { SuggestionField } from './suggestion-field';
import { textMatches } from './wellness-catalog.mjs';

const findTools = [
  ['overview', 'Overview', 'dashboard home statistics'],
  ['records', 'Health records', 'blood lab report ocr test scan timeline'],
  ['medicines', 'Medicines', 'prescription schedule dose refill tablet'],
  ['care', 'Doctors & visits', 'appointment booking doctor'],
  ['reminders', 'Reminders', 'notification alert'],
  ['nutrition', 'Food & nutrition', 'meal diet nutrients barcode'],
  ['fitness', 'Fitness & lifestyle', 'water sleep activity exercise steps weight'],
  ['wellness', 'Mental wellness', 'mood stress journal reflection'],
  ['preventive', 'Health trends', 'summary averages'],
  ['assistant', 'Nexa assistant', 'help chat AI'],
  ['settings', 'Profile & settings', 'consent privacy account'],
];

export function WorkspaceSearch({go, autoFocus = false}: {go: (key: string) => void; autoFocus?: boolean}) {
  const [query, setQuery] = useState('');
  return <SuggestionField label="Find a WellNexa tool" value={query} maxLength={80} autoFocus={autoFocus}
    listLabel="Suggested WellNexa sections" placeholder="Try report, water or journal"
    items={textMatches(findTools, query, item => item[1] + ' ' + item[2])} nameFor={item => item[1]}
    onEdit={setQuery} onSelect={item => {setQuery('');go(item[0]);}}
    status={query.trim() ? 'No matching section. Try a shorter term.' : undefined}/>;
}
