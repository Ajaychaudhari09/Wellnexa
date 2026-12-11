'use client';
import { HealthLoading } from './health-loading';
import React, { useEffect, useRef, useState } from 'react';
import { Camera } from 'lucide-react';
import { measuredAmount, portionText, suggestedBarcodePortion } from './nutrition.mjs';
import { Alert, api, Field, Form, Modal } from './ui';

const meals = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
const facts = [
  ['kcal', 'Energy', 'kcal'], ['protein', 'Protein', 'g'], ['carbs', 'Carbohydrates', 'g'],
  ['fat', 'Fat', 'g'], ['fiber', 'Fiber', 'g'], ['sugars', 'Sugars', 'g'],
  ['saturated_fat', 'Saturated fat', 'g'], ['salt', 'Salt', 'g'], ['sodium', 'Sodium', 'mg'],
] as const;
const labelNumber = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });
function labelValue(values: Record<string, number | null> | undefined, key: string, unit: string, scale = 1) {
  const value = values?.[key];
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'Not listed';
  const scaled = value * scale * (key === 'sodium' ? 1000 : 1);
  return scaled > 0 && scaled < .01 ? '<0.01 ' + unit : labelNumber.format(scaled) + ' ' + unit;
}

function FoodNutrients({ values, portion }: { values: Record<string, number | null>; portion?: number }) {
  return <dl className="form-grid">
    {facts.map(([key, label, unit]) => <React.Fragment key={key}>
      <dt>{label}</dt><dd style={{ margin: 0 }}>{labelValue(values, key, unit, portion)}</dd>
    </React.Fragment>)}
  </dl>;
}

export function LoggedFoodNutrients({ barcode, nutrients }: {
  barcode?: string; nutrients: Record<string, number | null>;
}) {
  return <details className="subsection">
    <summary>Nutrients for this portion</summary>
    <FoodNutrients values={nutrients}/>
    {barcode && /^[0-9]{8,14}$/.test(barcode) &&
      <small><a href={'https://world.openfoodfacts.org/product/' + barcode} target="_blank" rel="noreferrer">Source: Open Food Facts</a></small>}
  </details>;
}

type Product = {
  food: string; barcode: string; brand: string; serving: string; nutrients: Record<string, number | null>;
  ingredients: string; allergens: string; source_url: string; preview_token: string | null;
  basis?: 'g' | 'ml' | null;
  portions?: { basis: 'g' | 'ml'; units: Record<string, number> } | null;
};

async function decodeBarcode(file: File) {
  if (file.size > 12 * 1024 * 1024 || (file.type && !['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif'].includes(file.type))) {
    throw new Error('Choose a JPEG, PNG, or WebP image under 12 MB, or enter the barcode digits.');
  }
  const [{ BrowserMultiFormatReader }, { BarcodeFormat, DecodeHintType }] = await Promise.all([
    import('@zxing/browser'), import('@zxing/library'),
  ]);
  const source = URL.createObjectURL(file);
  const bitmap = new Image();
  try {
    bitmap.src = source;
    await bitmap.decode();
  } catch {
    throw new Error('This browser couldn’t open that photo. Try JPEG or PNG, or enter the barcode digits.');
  } finally {URL.revokeObjectURL(source);}
  const canvas = document.createElement('canvas');
  try {
    const scale = Math.min(1, 2000 / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d', { willReadFrequently: true });
    if (!context) throw new Error('Image reading is unavailable. Enter the barcode digits.');
    // UPC-E is compressed UPC-A, not EAN-8. Do not accept it through this decoder.
    const hints = new Map([
      [DecodeHintType.POSSIBLE_FORMATS, [BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A, BarcodeFormat.ITF]],
    ]);
    const reader = new BrowserMultiFormatReader(hints);
    for (let turn = 0; turn < 4; turn++) {
      canvas.width = Math.max(1, Math.round((turn % 2 ? bitmap.height : bitmap.width) * scale));
      canvas.height = Math.max(1, Math.round((turn % 2 ? bitmap.width : bitmap.height) * scale));
      context.translate(canvas.width / 2, canvas.height / 2);
      context.rotate(turn * Math.PI / 2);
      context.drawImage(bitmap, -bitmap.width * scale / 2, -bitmap.height * scale / 2, bitmap.width * scale, bitmap.height * scale);
      try {return reader.decodeFromCanvas(canvas).getText();} catch { /* try another orientation */ }
    }
    throw new Error('No supported barcode was readable. Take a close, well-lit picture or enter the printed digits.');
  } finally {
    canvas.width = canvas.height = 0;
  }
}

export function FoodBarcode({ close, onSaved, today, day, manual, scanLabel }: {
  close: () => void; onSaved: (day: string, food: string) => void; today: string; day: string; manual: () => void; scanLabel: (food: string) => void;
}) {
  const [code, setCode] = useState('');
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const [product, setProduct] = useState<Product | null>(null);
  const [amount, setAmount] = useState('');
  const unit = product?.basis ?? '';
  const [portionUnit, setPortionUnit] = useState('');
  const phoneCamera = usePhoneCamera();
  const cameraFile = useRef<HTMLInputElement>(null);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const revision = useRef(0);
  useEffect(() => () => { revision.current++; }, []);

  async function lookup(raw: string, id: number) {
    const barcode = raw.trim();
    if (!/^(?:[0-9]{8}|[0-9]{12,14})$/.test(barcode)) throw new Error('Enter all 8, 12, 13, or 14 barcode digits.');
    setPending('Looking up food…');
    const next = await api('/health/foods/barcode', 'POST', { barcode });
    if (id !== revision.current) return;
    setProduct(next);
    const suggested = suggestedBarcodePortion(next.portions, next.basis ?? null);
    setPortionUnit(suggested.portionUnit);
    setAmount(suggested.amount);
  }
  function reset() {
    setError(''); setProduct(null); setAmount(''); setPortionUnit('');
    return ++revision.current;
  }
  async function start(file?: File) {
    if (savingRef.current) return;
    const id = reset();
    try {
      let raw = code;
      if (file) {
        setPending('Reading the barcode on this device…');
        raw = await decodeBarcode(file);
        if (id !== revision.current) return;
        setCode(raw);
      }
      await lookup(raw, id);
    } catch (err) {
      if (id === revision.current) setError(err instanceof Error ? err.message : 'Could not read the barcode.');
    } finally {
      if (id === revision.current) setPending('');
    }
  }

  const amountNumber = Number(amount);
  const choices = unit && unit === product?.portions?.basis ? product.portions.units : {};
  const factor = portionUnit ? choices[portionUnit] : 1;
  const baseAmount = unit && (!portionUnit || amountNumber <= 100) ? measuredAmount(amountNumber, factor) : null;
  const canScale = baseAmount !== null;
  function imageChosen(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (file) void start(file);
  }
  return <Modal title="Scan packaged food" close={() => { if (!savingRef.current) close(); }}>
    <p>{phoneCamera ? 'Use your phone camera or upload a clear barcode photo.' : 'Upload a clear barcode photo.'} You can also enter the printed digits. The photo stays on your device.</p>
    <form className="form" onSubmit={e => { e.preventDefault(); if (!pending && code.trim()) void start(); }}>
      {phoneCamera && <>
        <input ref={cameraFile} type="file" aria-label="Take a barcode photo" accept="image/*" capture="environment" hidden onChange={imageChosen}/>
        <button type="button" className="button primary" disabled={saving || Boolean(pending)} onClick={() => cameraFile.current?.click()}>
          <Camera size={18} aria-hidden="true"/> Open phone camera
        </button>
      </>}
      <Field label="Upload barcode image" type="file" accept="image/jpeg,image/png,image/webp" disabled={saving || Boolean(pending)} onChange={imageChosen}/>
      <Field label="Barcode digits" inputMode="numeric" autoComplete="off" maxLength={24} value={code} disabled={saving}
        hint="Enter the full code. For a compressed UPC-E code, scan the printed nutrition label instead."
        onChange={(e: React.ChangeEvent<HTMLInputElement>) => { reset(); setPending(''); setCode(e.target.value); }}/>
      <button type="submit" className="button secondary" disabled={saving || Boolean(pending) || !code.trim()}>Find product</button>
    </form>
    {pending && <HealthLoading message={pending}/>}
    {error && <Alert danger>{error}</Alert>}
    {product && <div className="subsection">
      <h3>{product.food}</h3>
      <p className="muted">{[product.brand, product.barcode, product.serving && 'Listed serving: ' + product.serving].filter(Boolean).join(' · ')}</p>
      <p><a href={product.source_url} target="_blank" rel="noreferrer">Source: Open Food Facts</a>. Compare this with your package. Catalog data can be incomplete; missing allergen information does not mean allergen-free.</p>
      <p><strong>Ingredients:</strong> {product.ingredients || 'Not listed'}<br/><strong>Allergens:</strong> {product.allergens || 'Not listed'}</p>
      {!!unit && <details><summary>Nutrition per 100 {unit === 'ml' ? 'mL' : 'g'}</summary>
        <FoodNutrients values={product.nutrients}/>
      </details>}
      {product.preview_token && unit && product.portions?.units?.serving && <p className="muted">Started with one listed serving. Change it to match how much you actually ate before saving.</p>}
      {product.preview_token && unit ? <Form label="Confirm & log packaged food" onSave={async (data: Record<string,string>) => {
        if (!canScale) throw new Error('Check the package unit and enter an amount from 0.1 to 5000.');
        if (savingRef.current) return;
        savingRef.current = true; setSaving(true);
        try {
          await api('/health/foods/barcode/log', 'POST', {
            preview_token: product.preview_token, amount: amountNumber, unit, portion_unit: portionUnit || null, meal: data.meal, day: data.day,
          });
          onSaved(data.day, product.food);
        } finally { savingRef.current = false; setSaving(false); }
      }}>
        <div className="form-grid">
          <p>Label basis: <strong>per 100 {unit === 'ml' ? 'mL' : 'g'}</strong>. If the package differs, scan the printed label instead.</p>
          <Field label="Portion unit" options={[[ '', unit === 'ml' ? 'Milliliters (mL)' : unit === 'g' ? 'Grams (g)' : 'Choose label basis first'],
              ...Object.entries(choices).map(([name, value]) => [name, name[0].toUpperCase() + name.slice(1) + ' (' + portionText(value,unit) + ')'])]}
            disabled={!unit || saving} value={portionUnit}
            onChange={(e: React.ChangeEvent<HTMLSelectElement>) => {setPortionUnit(e.target.value);setAmount('');}}/>
          <Field label={unit === 'ml' && !portionUnit ? 'Amount eaten (mL)' : unit === 'g' && !portionUnit ? 'Amount eaten (g)' : 'Amount eaten'} type="number" min="0.001" max={portionUnit ? 100 : 5000} step="0.001" required
            value={amount} onChange={(e: React.ChangeEvent<HTMLInputElement>) => setAmount(e.target.value)}/>
          <Field label="Meal" name="meal" options={meals} defaultValue="Lunch"/>
          <Field label="Date" name="day" type="date" defaultValue={day} max={today} required/>
        </div>
        {canScale && <details><summary>Your portion: {portionText(baseAmount, unit)} · {labelValue(product.nutrients, 'kcal', 'kcal', baseAmount / 100)}</summary>
          <FoodNutrients values={product.nutrients} portion={baseAmount / 100}/>
        </details>}
      </Form> : <Alert>{!unit ? 'The catalog did not verify whether this product is measured in grams or milliliters.' :
        'The catalog is missing one or more core nutrition values.'} Scan the printed nutrition label instead.</Alert>}
    </div>}
    <div className="action-row"><button type="button" className="text-button" disabled={saving} onClick={() => scanLabel(product?.food ?? '')}>Scan the printed nutrition label instead</button>
    <button type="button" className="text-button" disabled={saving} onClick={manual}>Use the regular food log instead</button></div>
  </Modal>;
}

export function usePhoneCamera() {
  const [available, setAvailable] = useState(false);
  useEffect(() => {
    const touch = window.matchMedia('(max-width: 1100px) and (pointer: coarse)');
    const refresh = () => setAvailable(touch.matches && !/Windows NT|CrOS|Linux x86_64/i.test(navigator.userAgent));
    refresh();
    touch.addEventListener('change', refresh);
    return () => touch.removeEventListener('change', refresh);
  }, []);
  return available;
}

type LabelDraft = { basis: 'g' | 'ml'; food?: string; nutrients: Partial<Record<(typeof facts)[number][0], number>>; preview_token: string };

export function FoodLabel({ close, onSaved, today, day, manual, foodName }: {
  close: () => void; onSaved: (day: string, food: string) => void; today: string; day: string; manual: () => void; foodName: string;
}) {
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<LabelDraft | null>(null);
  const [error, setError] = useState('');
  const saving = useRef(false);
  const revision = useRef(0);
  const camera = useRef<HTMLInputElement>(null);
  const phoneCamera = usePhoneCamera();
  useEffect(() => () => { revision.current++; }, []);

  async function onImage(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || saving.current) return;
    const request = ++revision.current;
    setDraft(null); setError('');
    if (file.size > 5 * 1024 * 1024) { setError('Choose a JPEG, PNG or WebP photo up to 5 MB.'); return; }
    setBusy(true);
    const body = new FormData();
    body.append('file', file);
    try {
      const next = await api('/health/foods/label', 'POST', body);
      if (request === revision.current) setDraft(next);
    } catch (err) {
      if (request === revision.current) setError(err instanceof Error ? err.message : 'Could not read the label.');
    } finally { if (request === revision.current) setBusy(false); }
  }

  const unit = draft?.basis === 'ml' ? 'mL' : 'g';
  return <Modal title="Scan a nutrition label" close={() => { if (!saving.current) close(); }}>
    <p>Photograph one printed <strong>per 100 g or per 100 mL</strong> column, with nutrient names and units visible. WellNexa reads it on its server and does not store the photo. This won’t estimate a meal from a plate photo.</p>
    {phoneCamera && <>
      <input ref={camera} type="file" aria-label="Take a nutrition-label photo" accept="image/jpeg,image/png,image/webp" capture="environment" hidden onChange={onImage}/>
      <button type="button" className="button primary" disabled={busy || saving.current} onClick={() => camera.current?.click()}><Camera size={18} aria-hidden="true"/> Open phone camera</button>
    </>}
    <Field label="Upload nutrition-label photo" type="file" accept="image/jpeg,image/png,image/webp" disabled={busy || saving.current} onChange={onImage}/>
    {busy && <HealthLoading message="Reading the printed label…"/>}
    {error && <Alert danger>{error}</Alert>}
    {draft && <Form key={draft.preview_token} label="Confirm & log label values" onSave={async (values: Record<string,string>) => {
      if (saving.current) return;
      const nutrients = Object.fromEntries(facts.filter(([key]) => values[key] !== '').map(([key]) =>
        [key, Number(values[key]) / (key === 'sodium' ? 1000 : 1)]));
      if (Object.keys(nutrients).length === 0) throw new Error('Enter at least one nutrition value printed on the label.');
      saving.current = true;
      try {
        await api('/health/foods/label/log', 'POST', {
          food: values.food.trim(), preview_token: draft.preview_token, unit: draft.basis,
          amount: Number(values.amount), meal: values.meal, day: values.day, nutrients,
        });
        onSaved(values.day, values.food.trim());
      } finally { saving.current = false; }
    }}>
      <p role="status">Compare these editable values per 100 {unit} with the original. Enter the amount you actually ate. If a value wasn’t read, fill it only if printed; otherwise leave it blank.</p>
      <Field label="Packaged food name" name="food" defaultValue={draft.food || foodName} maxLength={200} required/>
      <div className="form-grid">
        {facts.map(([key, label, measure]) => {
          const value = draft.nutrients[key];
          return <Field key={key} label={label + ' (' + measure + ')'} name={key} type="number" min={0}
            max={key === 'kcal' ? 1000 : key === 'sodium' ? 100000 : 100}
            step="any" inputMode="decimal" placeholder={value == null ? 'Not read' : undefined}
            defaultValue={value == null ? '' : String(key === 'sodium' ? Number((value * 1000).toFixed(3)) : value)}/>;
        })}
        <Field label={`Amount eaten (${unit})`} name="amount" type="number" min="0.1" max="5000" step="any" required/>
        <Field label="Meal" name="meal" options={meals} defaultValue="Lunch"/>
        <Field label="Date" name="day" type="date" defaultValue={day} max={today} required/>
      </div>
    </Form>}
    <button type="button" className="text-button" onClick={() => { if (!saving.current) manual(); }}>Use the regular food log instead</button>
  </Modal>;
}
