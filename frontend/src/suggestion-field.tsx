'use client';

import { useId, useState } from 'react';
import { Field } from './ui';
import { HealthLoading } from './health-loading';
import './catalog-name-field.css';

export function SuggestionField<T>({ value, items, nameFor, onSelect, onEdit, onSearch, status, listLabel, children, loading = false, ...props }: {
  value: string; items: T[]; nameFor: (item: T) => string; onSelect: (item: T) => void;
  onEdit: (text: string) => void; onSearch?: (open: boolean) => void; status?: string; listLabel: string;
  children?: React.ReactNode; loading?: boolean; [key: string]: any;
}) {
  const id = useId();
  const list = id + '-options';
  const [open, setOpen] = useState(false);
  const [index, setIndex] = useState(-1);
  const expanded = open && items.length > 0;
  const active = expanded && index >= 0 && index < items.length ? index : -1;
  function visible(next: boolean) {
    setOpen(next); setIndex(-1); onSearch?.(next);
  }
  function select(item: T) {
    onSelect(item); visible(false);
  }
  return <div className="catalog-name" onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) visible(false);
  }}>
    <Field {...props} id={id} value={value} role="combobox" aria-autocomplete="list"
      aria-expanded={expanded} aria-controls={expanded ? list : undefined}
      aria-activedescendant={active >= 0 ? list + '-' + active : undefined} autoComplete="off"
      onFocus={() => visible(true)} onChange={(event: React.ChangeEvent<HTMLInputElement>) => {
        onEdit(event.target.value); visible(true);
      }} onKeyDown={(event: React.KeyboardEvent<HTMLInputElement>) => {
        if (event.nativeEvent.isComposing) return;
        if (event.key === 'Escape' && open) {
          event.preventDefault(); event.stopPropagation(); visible(false);
        } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          if (!open) { visible(true); return; }
          if (!items.length) return;
          event.preventDefault();
          setIndex(event.key === 'ArrowDown' ? (active + 1) % items.length :
            (active < 0 ? items.length - 1 : (active - 1 + items.length) % items.length));
        } else if (event.key === 'Enter' && active >= 0) {
          event.preventDefault(); select(items[active]);
        }
      }}/>
    {open && !expanded && status && (loading ? <HealthLoading message={status}/> : <small role="status">{status}</small>)}
    {expanded && <>
      <ul className="catalog-name-options" id={list} role="listbox" aria-label={listLabel}>
        {items.map((item, i) => <li id={list + '-' + i} key={nameFor(item)} role="option"
          aria-selected={i === active} onMouseDown={event => event.preventDefault()} onClick={() => select(item)}>
          {nameFor(item)}
        </li>)}
      </ul>
      {children}
    </>}
  </div>;
}
