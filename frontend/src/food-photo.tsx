'use client';

import { HealthLoading } from './health-loading';
import React, {useEffect, useRef, useState} from 'react';
import {Camera} from 'lucide-react';
import {Alert, Field, Modal} from './ui';
import {usePhoneCamera} from './food-barcode';

export function FoodPhoto({close, draft}: {close: () => void; draft: (name: string) => void}) {
  const capture = useRef<HTMLInputElement>(null);
  const scan = useRef(0);
  const phone = usePhoneCamera();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => () => {scan.current++;}, []);
  async function choose(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    const revision = ++scan.current;
    setError('');
    if (file.size > 12 * 1024 * 1024) {setError('Choose an image of 12 MB or less.');return;}
    setBusy(true);
    try {
      const {suggestFoodFromPhoto} = await import('./food-photo-model');
      const name = await suggestFoodFromPhoto(file);
      if (scan.current === revision) draft(name);
    } catch {
      if (scan.current === revision) setError('The photo could not be read. Try a smaller JPEG or PNG, or choose the food manually.');
    } finally {if (scan.current === revision) setBusy(false);}
  }
  return <Modal title="Scan a food photo" close={close}>
    <p>Center one clearly visible food. This scan can suggest some fruits and vegetables, not identify a whole meal or measure portions. Your photo stays on this device.</p>
    {phone && <>
      <input ref={capture} type="file" accept="image/*" capture="environment" hidden aria-label="Take a food photo" onChange={choose}/>
      <button type="button" className="button primary" disabled={busy} onClick={() => capture.current?.click()}><Camera size={18} aria-hidden="true"/>Open phone camera</button>
    </>}
    <Field label="Upload food photo" type="file" accept="image/*" disabled={busy} onChange={choose}/>
    {busy && <HealthLoading message="Looking for a food match. The first scan downloads the model…"/>}
    {error && <Alert danger>{error}</Alert>}
    <button type="button" className="text-button" onClick={() => draft('')}>Choose a food manually</button>
  </Modal>;
}
