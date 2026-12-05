'use client';
import React, { useEffect, useRef, useState } from 'react';
import { Camera } from 'lucide-react';
import { measuredAmount, portionText } from './nutrition.mjs';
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
  barcode: string; nutrients: Record<string, number | null>;
}) {
  return <details className="subsection">
    <summary>Nutrients for this portion</summary>
    <FoodNutrients values={nutrients}/>
    {/^[0-9]{8,14}$/.test(barcode) &&
      <small><a href={'https://world.openfoodfacts.org/product/' + barcode} target="_blank" rel="noreferrer">Source: Open Food Facts</a></small>}
  </details>;
}

type Product = {
  food: string; barcode: string; brand: string; serving: string; nutrients: Record<string, number | null>;
  ingredients: string; allergens: string; source_url: string; preview_token: string | null;
  portions?: { basis: 'g' | 'ml'; units: Record<string, number> } | null;
};

async function decodeBarcode(file: File) {
  if (file.size > 12 * 1024 * 1024 || (file.type && !['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif'].includes(file.type))) {
    throw new Error('Choose a JPEG, PNG, or WebP image under 12 MB, or enter the barcode digits.');
  }
  const [{ BrowserMultiFormatReader }, { BarcodeFormat, DecodeHintType }] = await Promise.all([
    import('@zxing/browser'), import('@zxing/library'),
  ]);
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    throw new Error('This browser couldn’t open that photo. Try JPEG or PNG, or enter the barcode digits.');
  }
  const canvas = document.createElement('canvas');
  try {
    const scale = Math.min(1, 2000 / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d', { willReadFrequently: true });
    if (!context) throw new Error('Image reading is unavailable. Enter the barcode digits.');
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
      try { return reader.decodeFromCanvas(canvas).getText(); } catch { /* try another orientation */ }
    }
    throw new Error('No supported barcode was readable. Take a close, well-lit picture or enter the printed digits.');
  } finally {
    bitmap.close();
    canvas.width = canvas.height = 0;
  }
}

export function FoodBarcode({ close, onSaved, today, day, manual }: {
  close: () => void; onSaved: (day: string) => void; today: string; day: string; manual: () => void;
}) {
  const [code, setCode] = useState('');
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const [product, setProduct] = useState<Product | null>(null);
  const [amount, setAmount] = useState('');
  const [unit, setUnit] = useState('');
  const [portionUnit, setPortionUnit] = useState('');
  const [phoneCamera, setPhoneCamera] = useState(false);
  const cameraFile = useRef<HTMLInputElement>(null);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const revision = useRef(0);
  useEffect(() => {
    const touch = window.matchMedia('(max-width: 1100px) and (pointer: coarse)');
    const refresh = () => setPhoneCamera(touch.matches &&
      !/Windows NT|CrOS|Linux x86_64/i.test(navigator.userAgent));
    refresh();
    touch.addEventListener('change', refresh);
    return () => { revision.current++; touch.removeEventListener('change', refresh); };
  }, []);

  async function lookup(raw: string, id: number) {
    setPending('Looking up food…');
    const next = await api('/health/foods/barcode', 'POST', { barcode: raw.trim() });
    if (id === revision.current) setProduct(next);
  }
  function reset() {
    setError(''); setProduct(null); setAmount(''); setUnit(''); setPortionUnit('');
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
      <Field label="Barcode digits" inputMode="numeric" autoComplete="off" maxLength={14} value={code} disabled={saving}
        onChange={(e: React.ChangeEvent<HTMLInputElement>) => { reset(); setPending(''); setCode(e.target.value); }}/>
      <button type="submit" className="button secondary" disabled={saving || Boolean(pending) || !code.trim()}>Find product</button>
    </form>
    {pending && <p role="status">{pending}</p>}
    {error && <Alert danger>{error}</Alert>}
    {product && <div className="subsection">
      <h3>{product.food}</h3>
      <p className="muted">{[product.brand, product.barcode, product.serving && 'Listed serving: ' + product.serving].filter(Boolean).join(' · ')}</p>
      <p><a href={product.source_url} target="_blank" rel="noreferrer">Source: Open Food Facts</a>. Compare this with your package. Catalog data can be incomplete; missing allergen information does not mean allergen-free.</p>
      <p><strong>Ingredients:</strong> {product.ingredients || 'Not listed'}<br/><strong>Allergens:</strong> {product.allergens || 'Not listed'}</p>
      <details><summary>Nutrition label per 100 {unit === 'ml' ? 'mL' : unit === 'g' ? 'g' : 'g or 100 mL'}*</summary>
        <FoodNutrients values={product.nutrients}/>
      </details>
      <p className="muted">*Use the same unit as the nutrition panel on your package. Do not substitute milliliters for grams.</p>
      {product.preview_token ? <Form label="Confirm & log packaged food" onSave={async (data: Record<string,string>) => {
        if (!canScale) throw new Error('Check the package unit and enter an amount from 0.1 to 5000.');
        savingRef.current = true; setSaving(true);
        try {
          await api('/health/foods/barcode/log', 'POST', {
            preview_token: product.preview_token, amount: amountNumber, unit, portion_unit: portionUnit || null, meal: data.meal, day: data.day,
          });
          onSaved(data.day);
        } finally { savingRef.current = false; setSaving(false); }
      }}>
        <div className="form-grid">
          <Field label="Nutrition label basis" required options={[[ '', 'Choose from the package'], ['g','Per 100 g'], ['ml','Per 100 mL']]} value={unit}
            onChange={(e: React.ChangeEvent<HTMLSelectElement>) => {setUnit(e.target.value);setPortionUnit('');setAmount('');}}/>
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
      </Form> : <Alert>This match is missing one or more core nutrition values. It can’t be logged from this result.</Alert>}
    </div>}
    <button type="button" className="text-button" disabled={saving} onClick={manual}>Use the regular food log instead</button>
  </Modal>;
}
