'use client';
import { HealthLoading } from './health-loading';
import React, { useEffect, useRef, useState } from 'react';
import { Activity, Apple, Bell, BookOpen, Check, Droplets, Footprints, Gauge, Heart, Leaf, Moon, Scale, ScanBarcode, ShoppingBasket, Wind } from 'lucide-react';
import { Add, Alert, api, Card, Chart, Confirm, count, day, DialogForm, Empty, Emergency, Field, list, Modal, number, PageHead, Pill, Progress, Row, State, title, units, useLoad } from './ui';
import { labels, metricValue, series } from './patient';
import { FoodBarcode, FoodLabel, LoggedFoodNutrients } from './food-barcode';
import { FoodPhoto } from './food-photo';
import './food-catalog.css';
import './nutrition-workspace.css';
import { SuggestionField } from './suggestion-field';
import { commonActivities, lifestyleLabels, journalTopics, textMatches } from './wellness-catalog.mjs';
import './wellness-layout.css';
import { weeklyCheckins, weeklyFitness } from './wellness-summary.mjs';
import { foodCatalogMatches, foodTotals, measuredAmount, nutrientFields, portionText, servingEstimate } from './nutrition.mjs';

function nutrientSummary(nutrients: any) {
  return nutrientFields.map(([key, unit]) =>
    typeof nutrients?.[key] === 'number' && Number.isFinite(nutrients[key]) ? count(nutrients[key]) + ' ' + unit : unit + ' unknown',
  ).join(' · ');
}

function catalogPortionDetails(item: any, grams: number) {
  return [
    Number.isFinite(item?.fiber) ? count(item.fiber * grams / 100) + ' g fiber' : '',
    Number.isFinite(item?.sodium) ? count(item.sodium * grams * 10) + ' mg sodium' : '',
  ].filter(Boolean).map(value => ' · ' + value).join('');
}

function CatalogSource({ item }: { item: any }) {
  if (!item) return null;
  const source = item.source_label || 'WellNexa’s bundled food catalog';
  const sourceUrl = typeof item.source_url === 'string' && (item.source_url.startsWith('https://fdc.nal.usda.gov/') ||
    /^https:\/\/getkatori\.com\/calories\/[a-z0-9-]+(?:#[a-z0-9-]+)?$/.test(item.source_url)) ? item.source_url : null;
  return <small className="catalog-source">Source: {sourceUrl ? <a href={sourceUrl} target="_blank" rel="noreferrer">{source}</a> : source}.
    {['survey_recipe', 'recipe_estimate'].includes(item.source_kind) && ' Reference recipe estimate; your ingredients, oil and serving size may differ.'}</small>;
}

function loggedOptionalNutrients(rows: any[]) {
  return ([['fiber', 'Fiber', 'g', 1], ['sodium', 'Sodium', 'mg', 1000]] as const).flatMap(([key, label, unit, scale]) => {
    const values = rows.map(row => row.nutrients?.[key]).filter(value => Number.isFinite(value));
    if (!values.length) return [];
    const amount = values.reduce((total, value) => total + value, 0);
    return [label + ': ' + count(amount * scale) + ' ' + unit + (values.length < rows.length ? ' (' + values.length + ' of ' + rows.length + ' entries)' : '')];
  });
}

function ExpandedFoodCatalog({ choose }: {choose: (food: any) => void}) {
  const [query, setQuery] = useState('');
  const [term, setTerm] = useState('');
  const [category, setCategory] = useState('');
  const [offset, setOffset] = useState(0);
  const [retry, setRetry] = useState(0);
  const [categories, setCategories] = useState<Array<{id: string; label: string}>>([]);
  useEffect(() => {
    const timer = window.setTimeout(() => { setTerm(query.trim()); setOffset(0); }, 250);
    return () => window.clearTimeout(timer);
  }, [query]);
  const state = useLoad('/health/foods/search?' + new URLSearchParams({q:term, category, offset:String(offset), limit:'12'}), retry);
  const found = state.data;
  useEffect(() => {
    if (found?.categories) setCategories(found.categories);
  }, [found]);
  return <section className="catalog-expanded" aria-label="Browse foods by category">
    <div className="form-grid">
      <Field label="Search the full catalog" type="search" value={query} placeholder="Try lentils, apple or noodles"
        maxLength={80} onChange={(event: React.ChangeEvent<HTMLInputElement>) => setQuery(event.target.value)}/>
      <Field label="Food category" value={category}
        options={ [['', 'All categories'], ...categories.map(item => [item.id, item.label])]}
        onChange={(event: React.ChangeEvent<HTMLSelectElement>) => {setCategory(event.target.value);setOffset(0);}}/>
    </div>
    {state.error ? <Alert danger>Couldn’t load this catalog page. <button type="button" className="text-button" onClick={() => setRetry(n => n + 1)}>Try again</button></Alert> :
      state.pending ? <HealthLoading message="Loading foods…"/> : found?.items?.length ? <>
        <div className="food-catalog" role="group" aria-label="Full catalog results">
          {found.items.map((item: any) => <button className="button secondary" type="button" key={item.catalog_key} onClick={() => choose(item)}>
            {item.name}
          </button>)}
        </div>
        {(offset > 0 || found.next_offset != null) && <div className="action-row">
          <button className="button secondary small" type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 12))}>Previous foods</button>
          <button className="button secondary small" type="button" disabled={found.next_offset == null} onClick={() => setOffset(found.next_offset)}>More foods</button>
        </div>}
      </> : <p className="muted">No matching foods. Try another category, use a shorter name or scan the package label.</p>}
  </section>;
}

const foodMeals = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];

export function Nutrition({ info, change, version, go, initial }: any) {
  const [tab, setTab] = useState('log');
  const [modal, setModal] = useState(initial === 'food-label' ? 'food-label' : '');
  const [selected, setSelected] = useState<any>(null);
  const [mealPlan, setMealPlan] = useState<any>(null);
  const [error, setError] = useState('');
  const [scanNotice, setScanNotice] = useState<{ food: string; day: string } | null>(null);
  const [labelFoodName, setLabelFoodName] = useState('');
  const [busy, setBusy] = useState(false);
  const [dayFilter, setDay] = useState(info.today);
  const [catalogRetry, retryCatalog] = useState(0);
  const foods = useLoad(tab === 'log' || modal === 'food' ? '/health/foods' : null, version + catalogRetry, true);
  const savedGroceries = useLoad(tab === 'plan' ? '/health/grocery-list' : null, version, true);
  const [groceries, setGroceries] = useState<any[]>([]);
  useEffect(() => { if (savedGroceries.data?.items) setGroceries(savedGroceries.data.items); }, [savedGroceries.data]);
  const [nlText, setNlText] = useState('');
  const [nlResult, setNlResult] = useState<any>(null);
  const [portions, setPortions] = useState<string[]>([]);
  const [mealType, setMealType] = useState('Lunch');
  const [draftDay, setDraftDay] = useState(info.today);
  const [parsing, setParsing] = useState(false);
  const [parseError, setParseError] = useState('');
  const parseRevision = useRef(0);
  const savingFood = useRef(false);
  const [foodDraft, setFoodDraft] = useState<{ meal: string; day: string; repeat: boolean; photoFood?: string }>({ meal: 'Breakfast', day: info.today, repeat: false });
  const [foodName, setFoodName] = useState('');
  const [foodAmount, setFoodAmount] = useState('');
  const [foodUnit, setFoodUnit] = useState('g');
  const [browseFood, setBrowseFood] = useState(false);
  const [expandedChoice, setExpandedChoice] = useState<any>(null);
  const [repeatKey, setRepeatKey] = useState('');
  const repeatState = useLoad(modal === 'food' && repeatKey ? '/health/foods/search?' + new URLSearchParams({q:repeatKey, limit:'1'}) : null);
  const repeatFood = repeatState.data?.items?.find((item: any) => item.catalog_key === repeatKey);
  const catalog = new Map<string, any>((foods.data ?? []).map((item: any) => [item.name, item]));
  const estimates = (nlResult?.items ?? []).map((item: any, i: number) => servingEstimate(item.reference || catalog.get(item.food), Number(portions[i])));
  const match = expandedChoice || repeatFood ||
    (foods.data ?? []).find((item: any) => item.name.toLowerCase() === foodName.trim().toLowerCase());
  const [foodSearchOpen, setFoodSearchOpen] = useState(false);
  const [mealSearchOpen, setMealSearchOpen] = useState(false);
  const [foodSearchTerm, setFoodSearchTerm] = useState('');
  const mealPart = nlText.split(/[,;]|\b(?:and|aur)\b/i).at(-1)?.trim() || '';
  const gramsPattern = /\b(\d+(?:\.\d+)?)\s*(?:g|gm|gms|grams?)\b/i;
  const mealSearchValue = !modal && tab === 'log' && mealSearchOpen && !nlResult && !parsing
    ? mealPart.replace(gramsPattern, '').replace(/^(?:i\s+)?(?:ate|had)\s+/i, '').trim().slice(0, 80) : '';
  const searchValue = modal === 'food' && foodSearchOpen && !browseFood ? foodName.trim() : mealSearchValue;
  useEffect(() => {
    const id = window.setTimeout(() => setFoodSearchTerm(searchValue), 220);
    return () => clearTimeout(id);
  }, [searchValue]);
  const fullSearch = (!modal || !match) && searchValue.length >= 2 && searchValue === foodSearchTerm;
  const foodSearch = useLoad(fullSearch ? '/health/foods/search?' + new URLSearchParams({q:foodSearchTerm, limit:'8'}) : null, 0);
  const localSuggestions = searchValue.length >= 2 ? foodCatalogMatches(foods.data ?? [], searchValue) : [];
  const suggestions = [...new Map<string, any>([...localSuggestions, ...(fullSearch && !foodSearch.pending ? foodSearch.data?.items ?? [] : [])]
    .map(item => [item.name, item])).values()].slice(0, 8);
  const unitOptions = match?.portions ?? {};
  const gramFactor = foodUnit === 'g' ? 1 : unitOptions[foodUnit];
  const converted = measuredAmount(Number(foodAmount), gramFactor);
  const manualEstimate = servingEstimate(match, converted ?? NaN);
  function displayAmount(item: any) {
    const amount = ['g', 'ml'].includes(item.unit) ? portionText(item.amount, item.unit) : portionText(item.grams, 'g');
    return item.entered_unit ? portionText(item.entered_amount, item.entered_unit) + ' (' + amount + ')' : amount;
  }
  function pickFood(name: string) {
    setExpandedChoice(null);setRepeatKey('');
    setFoodName(name);setFoodUnit('g');setFoodAmount('');
  }
  function chooseExpanded(item: any) {
    setExpandedChoice(item);setRepeatKey('');setBrowseFood(false);
    setFoodName(item.name);setFoodUnit('g');setFoodAmount('');
  }
  function openFood(item?: any, photoFood?: string) {
    setScanNotice(null);setBrowseFood(false);setExpandedChoice(null);setFoodSearchOpen(false);
    setRepeatKey(typeof item?.catalog_key === 'string' ? item.catalog_key : '');
    setFoodName(photoFood ?? item?.food ?? '');
    const available = catalog.get(item?.food)?.portions ?? {};
    const unit = item?.entered_unit && available[item.entered_unit] ? item.entered_unit : 'g';
    setFoodUnit(unit);
    setFoodAmount(item ? String(unit === 'g' ? item.grams : item.entered_amount) : '');
    setFoodDraft({ meal: foodMeals.includes(item?.meal) ? item.meal : 'Breakfast', day: item ? info.today : dayFilter, repeat: Boolean(item), photoFood });
    setModal('food');
  }

  function resetParse() {
    parseRevision.current++;
    setParsing(false);
    setParseError('');
    setNlResult(null);
    setPortions([]);
  }

  async function parseMealText(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const text = nlText.trim();
    if (!text || parsing || savingFood.current) return;
    const revision = ++parseRevision.current;
    setParsing(true);
    setParseError('');
    setNlResult(null);
    setPortions([]);
    try {
      const res = await api('/health/foods/parse', 'POST', { text });
      if (revision !== parseRevision.current) return;
      setNlResult(res);
      setDraftDay(dayFilter);
      setPortions(res.items.map((item: any) => String(item.grams)));
    } catch (err) {
      if (revision === parseRevision.current) setParseError((err as Error).message);
    } finally {
      if (revision === parseRevision.current) setParsing(false);
    }
  }

  async function confirmParsedMeal() {
    if (!nlResult?.items?.length || busy || savingFood.current || !draftDay || draftDay > info.today || estimates.some((estimate: any) => !estimate)) return;
    savingFood.current = true;
    setBusy(true);
    setError('');
    try {
      await api('/health/foods/batch', 'POST', {
        items: nlResult.items.map((item: any, index: number) => ({
          food: item.catalog_key || item.food, grams: Number(portions[index]), meal: mealType, day: draftDay,
        })),
      });
      resetParse();
      setNlText('');
      setDay(draftDay);
      change();
    } catch (err) { setError((err as Error).message); }
    finally { savingFood.current = false; setBusy(false); }
  }
  const target = info.indicators.calorie_target;
  const logged = info.rows.filter((r: any) => r.kind === 'food');
  const all = logged.filter((r: any) => r.day === dayFilter);
  const optionalTotals = loggedOptionalNutrients(all);
  const recent = Array.from(new Map<string, any>(
    logged.filter((item: any) => typeof item.grams === 'number').sort((a: any, b: any) => a.day.localeCompare(b.day) || (a.created || 0) - (b.created || 0))
      .map((item: any) => [JSON.stringify([item.food, item.meal]), item]),
  ).values()).sort((a, b) => b.day.localeCompare(a.day) || (b.created || 0) - (a.created || 0)).slice(0, 5);
  const totals = (dayFilter === info.today ? info.nutrition : info.nutrition_by_day?.[dayFilter]) ?? foodTotals(all);
  async function generate() {
    setBusy(true);setError('');
    try {
      setMealPlan(await api('/health/meal-plan'));
    } catch (e) {setError((e as Error).message);} finally {setBusy(false);}
  }
  async function replaceGroceries() {
    if (!mealPlan || busy) return;
    const items = mealPlan.items.map((item: any) => ({name: item.food, amount: item.grams + ' g', checked: false}));
    setBusy(true); setError('');
    try {
      await api('/health/grocery-list', 'PUT', {items});
      setGroceries(items);
    } catch (err) { setError((err as Error).message); } finally {setBusy(false);}
  }
  async function toggleGrocery(index: number) {
    if (busy) return;
    const previous = groceries;
    const next = previous.map((g, i) => i === index ? {...g, checked: !g.checked} : g);
    setBusy(true); setError(''); setGroceries(next);
    try { await api('/health/grocery-list', 'PUT', {items: next}); }
    catch (err) { setGroceries(previous); setError((err as Error).message); }
    finally { setBusy(false); }
  }
  const close = () => { if (!savingFood.current) setModal(''); };
  const showSavedFood = (value: string, food: string) => {
    resetParse();
    setTab('log'); setDay(value);
    setScanNotice({ day: value, food });
  };
  const savedScan = (value: string, food: string) => {
    showSavedFood(value, food); close(); change();
  };
  const openLabel = (food = '') => {
    setScanNotice(null); setLabelFoodName(food); setModal('food-label');
  };
  const profile = info.profile;
  function updateTarget(v: any) {
    const {id,kind,created,...existing} = profile;
    return api('/health/profile','PUT',{...existing,diet:v.diet,activity:v.activity,calories:number(v.calories)});
  }
  return <><div className="nutrition-workspace"><PageHead title="Nutrition" description="Log meals, review your daily totals and plan groceries.">
    <Add onClick={() => openFood()}>Log food</Add>
    <button type="button" className="button secondary" onClick={() => setModal('target')}>Nutrition settings</button>
  </PageHead>
  <div className="tabs">{[['log','Food log'],['plan','Meal plan & groceries']].map(([key,text]) => <button className={key===tab ? 'selected' : ''} aria-pressed={key===tab} key={key} disabled={busy} onClick={() => { if (key !== tab) {resetParse();setTab(key);} }}>{text}</button>)}</div>
  {profile.allergies?.length > 0 && <Alert>Recorded allergies: {profile.allergies.join(', ')}. Verify ingredient labels and cross-contact information.</Alert>}
  {error && <Alert danger>{error}</Alert>}
  {scanNotice && <div className="action-row">
    <p role="status">Logged {scanNotice.food} for {day(scanNotice.day)}.</p>
    {scanNotice.day === info.today && <button type="button" className="text-button" onClick={() => go('overview')}>See today in Overview</button>}
  </div>}
  {tab === 'log' && <div className="nutrition-log-layout">
    <div className="nutrition-log-main">
    <Card title="Daily totals" note={day(dayFilter)} action={<Field label="Log date" type="date" max={info.today} value={dayFilter} onChange={(e: any) => e.target.value && setDay(e.target.value)}/>}>
      <button className="button secondary small" type="button" onClick={() => go('reminders','food')}><Bell size={16} aria-hidden="true"/>Set meal reminder</button>
      {all.length ? <><div className="chart-value top-gap"><strong>{totals.kcal === null ? 'Unknown' : count(totals.kcal)}</strong><span>kcal {target ? 'of ' + count(target) : 'logged'}</span></div>
      {target && totals.kcal !== null && <Progress max={target} value={totals.kcal} label="Energy toward calorie target"/>}
      <div className="macros">{[['protein','Protein'],['carbs','Carbohydrates'],['fat','Fat']].map(([key,label]) => <div key={key}><strong>{totals[key] === null ? 'Unknown' : count(totals[key]) + ' g'}</strong><small>{label}</small></div>)}</div>
      {optionalTotals.length > 0 && <p className="muted">{optionalTotals.join(' · ')}</p>}
      <p className="muted">Totals use only foods logged on this date.</p></> :
        <p className="muted top-gap">No totals for {day(dayFilter)} yet. Log a food to see estimates here.</p>}
      {info.indicators.estimated_calories && <p className="muted">Estimated adult needs: {count(info.indicators.estimated_calories)} kcal/day. This is separate from food logged.</p>}
    </Card>
    <Card title="Food log" note={day(dayFilter)}>
      {all.length ? foodMeals.map(meal => {
        const rows = all.filter((item: any) => item.meal === meal);
        return rows.length ? <div className="subsection" key={meal}><h3>{meal}</h3>{rows.map((item: any) => <div key={item.id}><Row Icon={Apple} title={item.food} note={displayAmount(item) + (item.barcode ? ' · Packaged food' : item.source === 'Reviewed package label' ? ' · Reviewed package label' : '') + ' · ' + nutrientSummary(item.nutrients)}>
          <button className="button secondary small" onClick={() => {setSelected(item);setModal('delete');}}>Delete</button>
        </Row>{(item.barcode || item.source === 'Reviewed package label' || ['survey_recipe', 'recipe_estimate'].includes(item.source_kind)) &&
          <LoggedFoodNutrients barcode={item.barcode} nutrients={item.nutrients}/>}
        {['survey_recipe', 'recipe_estimate'].includes(item.source_kind) && <CatalogSource item={item}/>}</div>)}</div> : null;
      }) : <Empty Icon={Apple} action={<button className="button secondary" onClick={() => openFood()}>Log food</button>}>No foods were logged for this date.</Empty>}
    </Card>
    </div>
    <div className="nutrition-log-tools">
      <Card title="Scan food" note="Use a barcode or nutrition label for packaged food. A food photo suggests a catalog match only.">
        <div className="nutrition-scan-actions">
          <button type="button" className="button secondary" onClick={() => {setScanNotice(null);setModal('barcode');}}><ScanBarcode size={18} aria-hidden="true"/>Scan barcode</button>
          <button type="button" className="button secondary" onClick={() => openLabel()}>Scan nutrition label</button>
          <button type="button" className="button secondary" onClick={() => {setScanNotice(null);setModal('food-photo');}}>Scan food photo</button>
        </div>
      </Card>
    <Card title="Describe your meal" note="Type what you ate in English or Hinglish. Check the foods and portions before saving.">
      <form className="form" onSubmit={parseMealText}>
        <SuggestionField label="What did you eat?" maxLength={500} value={nlText} disabled={busy}
          items={mealSearchValue ? suggestions : []} nameFor={item => item.name} listLabel="Food matches for your meal"
          onEdit={value => {setNlText(value);resetParse();setError('');}} onSearch={setMealSearchOpen}
          onSelect={item => {
            const amount = Number(mealPart.match(gramsPattern)?.[1]);
            openFood();
            if (item.catalog_key) chooseExpanded(item); else pickFood(item.name);
            if (amount >= 0.1 && amount <= 5000) setFoodAmount(String(amount));
            setFoodDraft(draft => ({...draft, meal: mealType}));
          }} placeholder="Try 100 g sambar, or describe a whole meal">
          <small>Choose a match to review one food, or use Find foods to review a whole meal.</small>
        </SuggestionField>
        <button className="button secondary" type="submit" disabled={busy || parsing || !nlText.trim()}>Find foods</button>
      </form>
      {parsing && <HealthLoading message="Finding matching foods…"/>}
      {parseError && <Alert danger>{parseError}</Alert>}
      {nlResult && <div className="subsection" style={{marginTop: '12px'}}>
        {nlResult.items?.length ? <>
          <p className="muted">Check each portion and meal type. Estimates vary with recipes and brands. Unlisted nutrients are unknown.</p>
          {foods.error && <Alert danger>The food catalog couldn’t load. <button type="button" className="text-button" onClick={() => retryCatalog(n => n + 1)}>Try again</button></Alert>}
          <div className="form-grid">
            <Field label="Meal type" options={foodMeals} value={mealType} disabled={busy} onChange={(e: any) => setMealType(e.target.value)}/>
            <Field label="Meal date" type="date" value={draftDay} max={info.today} disabled={busy} onChange={(e: any) => setDraftDay(e.target.value)}/>
          </div>
          {nlResult.items.map((it: any, i: number) => (
            <div key={i}>
              <Row Icon={Apple} title={it.food} note={estimates[i]
                ? nutrientSummary(estimates[i]) + catalogPortionDetails(it.reference || catalog.get(it.food), Number(portions[i])) : 'An estimate needs a catalog match and a portion of 0.1–5000 g.'}>
                <Field label={it.food + ' portion (g)'} type="number" min="0.1" max="5000" step="0.1" value={portions[i]} disabled={busy}
                  onChange={(e: any) => setPortions(portions.map((value, index) => index === i ? e.target.value : value))}/>
              </Row>
              <CatalogSource item={it.reference || catalog.get(it.food)}/>
            </div>
          ))}
          {nlResult.assumptions?.map((a: string, i: number) => <p className="muted" key={i}>{a}</p>)}
          {nlResult.unresolved?.length > 0 && <p className="muted">Not matched: {nlResult.unresolved.join(', ')}. Those items won’t be logged.</p>}
          <button className="button primary small" disabled={busy || !draftDay || draftDay > info.today || estimates.some((estimate: any) => !estimate)} onClick={confirmParsedMeal}>{busy ? 'Saving…' : 'Confirm & log meal'}</button>
        </> : <p className="muted">No catalog foods matched. Try logging from the catalog button above.</p>}
      </div>}
    </Card>
    {recent.length > 0 && <Card title="Repeat a recent food" note="Start with an editable copy for today. Nothing is logged until you confirm.">
      {recent.map(item => <Row key={item.id} Icon={Apple} title={item.food} note={displayAmount(item) + ' · ' + item.meal + ' · ' + day(item.day)}>
        <button type="button" className="button secondary small" disabled={busy} aria-label={'Repeat ' + item.food + ' (' + item.meal + ')'} onClick={() => openFood(item)}>Repeat</button>
      </Row>)}
    </Card>}
    </div>
  </div>}
  {tab === 'plan' && <div className="grid columns">
    <Card title="Daily meal plan" note="A general wellness suggestion based on your diet, allergies and calorie target."
      action={<button className="button primary small" disabled={busy} onClick={generate}>{busy ? 'Generating…':'Generate plan'}</button>}>
      {mealPlan ? <>
        <div className="chart-value"><strong>{count(mealPlan.total)}</strong><span>kcal of {count(mealPlan.target)}</span></div>
        {mealPlan.items.map((item: any, i: number) => <Row key={i} Icon={Leaf} title={item.food} note={item.meal + ' · ' + item.grams + ' g · ' + item.reason}><strong>{item.kcal} kcal</strong></Row>)}
        <p className="muted">Estimated using the bundled food catalog, not a verified match for a particular brand or recipe. Follow your clinician’s or dietitian’s guidance for a medical condition.</p>
        <button className="button secondary small" disabled={busy || savedGroceries.pending || Boolean(savedGroceries.error)}
          onClick={() => setModal('replace-groceries')}>Use plan as grocery list</button>
      </> : <Empty Icon={Leaf}>Generate a plan to see food suggestions.</Empty>}
    </Card>
    <Card title="Grocery list" note="Check ingredients off as you shop.">
      {savedGroceries.error ? <Alert danger>Could not load your grocery list.</Alert> : savedGroceries.pending ? <HealthLoading message="Loading grocery list…"/> : groceries.length
        ? <div className="shopping">{groceries.map((item: any, idx: number) => <label className="check" key={item.name + '-' + idx}><input type="checkbox" checked={Boolean(item.checked)} disabled={busy} onChange={() => toggleGrocery(idx)}/><span>{item.name}</span><small>{item.amount}</small></label>)}</div>
        : <Empty Icon={ShoppingBasket}>Choose “Use plan as grocery list” to add a plan’s ingredients.</Empty>}
    </Card>
  </div>}
  </div>
  {modal === 'barcode' && <FoodBarcode close={close} manual={() => openFood()} scanLabel={openLabel} today={info.today} day={dayFilter}
    onSaved={savedScan}/>}
  {modal === 'food-label' && <FoodLabel foodName={labelFoodName} close={close} manual={() => openFood()} today={info.today} day={dayFilter}
    onSaved={savedScan}/>}
  {modal === 'food-photo' && <FoodPhoto close={close} draft={name => openFood(undefined, name)}/>}
  {modal === 'food' && <DialogForm title={foodDraft.repeat ? 'Repeat food entry' : foodDraft.photoFood !== undefined ? 'Review food entry' : 'Log food'} close={close}
    label={foodDraft.repeat || foodDraft.photoFood !== undefined ? 'Confirm & log food' : 'Save food entry'} onDone={change}
    onSave={async (v: any) => {
      if (savingFood.current) throw new Error('A food entry is already being saved.');
      const food = match?.name;
      if (!food || !manualEstimate || converted === null || (foodUnit !== 'g' && Number(foodAmount) > 100))
        throw new Error('Select a catalog food and enter a supported portion size.');
      savingFood.current = true;
      try {
        const measure = foodUnit === 'g' ? { grams: converted } : { portion: { amount: Number(foodAmount), unit: foodUnit } };
        await api('/health/foods','POST',{ food:match.catalog_key || food, ...measure, meal: v.meal, day: v.day });
        showSavedFood(v.day, food);
      } finally { savingFood.current = false; }
    }}>
    {foodDraft.photoFood !== undefined && <p className="muted">{foodDraft.photoFood ? 'Suggested from the photo: ' + foodDraft.photoFood + '. Change it if needed.' :
      'No food selected from the photo. Choose a catalog match below.'} Enter what you actually ate. Nutrients are catalog estimates, not measurements from the photo.</p>}
    <SuggestionField label="Food from catalog" name="food" required value={foodName} items={suggestions} nameFor={item => item.name}
      listLabel="Food suggestions" onEdit={pickFood} onSearch={setFoodSearchOpen}
      onSelect={item => item.catalog_key ? chooseExpanded(item) : pickFood(item.name)}
      maxLength={80} placeholder="Search foods, e.g. roti, dahi or sambar"
      loading={searchValue.length >= 2 && (foods.pending || searchValue !== foodSearchTerm || fullSearch && foodSearch.pending)}
      status={searchValue.length < 2 ? undefined : foods.pending || searchValue !== foodSearchTerm || fullSearch && foodSearch.pending
        ? 'Searching foods…' : foodSearch.error || foods.error ? 'Some suggestions are unavailable. Browse the catalog or scan a label.'
        : 'No catalog matches. Try a shorter name or scan a package label.'}/>
    {!expandedChoice && !repeatKey && <button className="button secondary small" type="button" aria-expanded={browseFood}
      onClick={() => setBrowseFood(value => !value)}>{browseFood ? 'Hide full food catalog' : 'Browse full food catalog'}</button>}
    {browseFood && <ExpandedFoodCatalog choose={chooseExpanded}/>}
    {repeatKey && repeatState.pending && <HealthLoading message="Loading the saved food’s catalog entry…"/>}
    {repeatKey && !repeatState.pending && !repeatFood && <p className="muted">This catalog entry is unavailable. Search for the food again or scan its label.</p>}
    <div className="form-grid"><Field label="Portion unit" options={[[ 'g', 'Grams (g)'],
      ...Object.entries(unitOptions).flatMap(([key, value]) => typeof value === 'number' && measuredAmount(1, value) !== null
        ? [[key, key[0].toUpperCase() + key.slice(1) + ' (about ' + value + ' g)']] : [])]}
      hint={match ? 'Only portions with a known catalog weight are shown. Use a package’s barcode or label for mL.' : undefined}
      value={foodUnit} onChange={(e: any) => {setFoodUnit(e.target.value);setFoodAmount('');}}/>
    <Field label={foodUnit === 'g' ? 'Quantity (g)' : 'Quantity'} name="quantity" type="number" step="0.001" min={foodUnit === 'g' ? '0.1' : '0.001'} max={foodUnit === 'g' ? 5000 : 100} required
      value={foodAmount} onChange={(e: any) => setFoodAmount(e.target.value)}/>
    <Field label="Meal" name="meal" options={foodMeals} defaultValue={foodDraft.meal}/>
    <Field label="Date" name="day" type="date" defaultValue={foodDraft.day} max={info.today} required/></div>
    <p className="muted">{manualEstimate ? (foodUnit === 'g' ? '' : 'Estimated weight: ' + converted + ' g · ') + nutrientSummary(manualEstimate) + catalogPortionDetails(match, converted!)
      : 'Select a catalog food and enter a quantity to preview the estimate.'}</p>
    <CatalogSource item={match}/>
  </DialogForm>}
  {modal === 'replace-groceries' && <Confirm title="Replace grocery list?" close={close} label="Use meal plan"
    onSave={replaceGroceries}>This will replace the existing list and clear its checkmarks.</Confirm>}
  {modal === 'target' && <DialogForm title="Nutrition settings" close={close} onDone={() => {setMealPlan(null);change();}} onSave={updateTarget}>
    <Field label="Diet preference" name="diet" defaultValue={profile.diet || 'omnivore'} options={ [['omnivore','Includes meat'],['vegetarian','Vegetarian'],['vegan','Vegan']]}/>
    <Field label="Activity level" name="activity" defaultValue={profile.activity || 'sedentary'} options={['sedentary','light','moderate','active']}/>
    <Field label="Manual calorie target (kcal)" name="calories" type="number" min="800" max="8000" defaultValue={profile.calories ?? ''} hint="Leave blank to use the estimated adult target."/>
  </DialogForm>}
  {modal === 'delete' && <Confirm title="Delete food entry?" close={close} label="Delete entry" onDone={change} onSave={() => api('/health/record/' + selected.id,'DELETE')}>Your daily totals will be updated.</Confirm>}
  </>;
}

const metricMaximum: Record<string, number> = {steps: 100000, exercise: 1440, sleep: 24, water: 30, weight: 500};
const metrics = [
  ['steps','Steps',Footprints], ['exercise','Exercise',Activity], ['sleep','Sleep',Moon], ['water','Water',Droplets], ['weight','Weight',Scale]
] as const;

export function Fitness({ info, change, version, go }: any) {
  const [syncRetry, retrySync] = useState(0);
  const [showSync, setShowSync] = useState(false);
  const [showTrends, setShowTrends] = useState(false);
  const syncInfo = useLoad(showSync ? '/health/sync/status' : null, version + syncRetry, true);
  const mlTrends = useLoad(showTrends ? '/health/analytics/trends' : null, version, true);
  const [chartMetric, setChartMetric] = useState('steps');
  const [modal, setModal] = useState('');
  const [metric, setMetric] = useState<string>('steps');
  const [activityDetail, setActivityDetail] = useState('');
  const [target, setTarget] = useState<any>(null);
  const today = info.today;
  const history = info.rows.filter((r: any) => r.kind === 'fitness').sort((a: any,b: any) => b.day.localeCompare(a.day));
  const days = series(today,7);
  const profile = info.profile;
  const weeklyMetrics = metrics.map(([key, label, Icon]) => {
    const values = days.map(d => metricValue(history, key, d));
    const target = profile.goals?.[key];
    return {key, label, Icon, values, target, ...weeklyFitness(values, target)};
  });
  const active = weeklyMetrics.find(item => item.key === chartMetric) ?? weeklyMetrics[0];
  const current = active.values.at(-1) ?? null;
  const weekly = active.key === 'weight' ? active.values.filter(value => value !== null).at(-1) : active.total;
  const syncedSteps = active.key === 'steps' && history.some(item => item.day === today && item.metric === 'steps' && item.source === 'health_connect');
  const syncedToday = ['distance', 'active_calories', 'active_minutes'].flatMap((key, index) => {
    const row = history.filter((item: any) => item.day === today && item.metric === key && item.source === 'health_connect')
      .sort((a: any,b: any) => (b.synced_at || b.created) - (a.synced_at || a.created))[0];
    return row ? [{key, value: row.value, label: ['Distance', 'Estimated active calories', 'Active time'][index],
      unit: ['km','kcal','min'][index]}] : [];
  });
  const close = () => setModal('');
  const openLog = (key: string) => {setMetric(key);setActivityDetail('');setModal('log');};
  function save(v: any) {
    return api('/health/metrics','POST',{metric:v.metric,value:Number(v.value),day:v.day,detail:v.detail || ''});
  }
  function saveGoals(v: any) {
    const {id,kind,created,...rest} = profile;
    const goals = Object.fromEntries(Object.entries(v).filter(([,value]) => value !== '').map(([key,value]) => [key,Number(value)]));
    return api('/health/profile','PUT',{...rest,goals});
  }
  return <><PageHead title="Fitness & lifestyle" description="Track movement, rest, hydration and weight at your own pace.">
    <button className="button secondary" onClick={() => setModal('goals')}>Edit goals</button><Add onClick={() => openLog('steps')}>Log activity</Add></PageHead>
  <div className="wellness-grid">
    <Card title="Your last 7 days" note="Averages use logged days only.">
      <dl className="wellness-metrics">
        {weeklyMetrics.map(({key,label,Icon,loggedDays,metDays,target,total,values}) => {
          const isWeight = key === 'weight';
          const headline = isWeight ? values.filter(value => value !== null).at(-1) : total === null ? null : total / loggedDays;
          const period = isWeight ? 'Latest' : 'Daily average';
          const daysLogged = loggedDays + ' of 7 days logged';
          return <div key={key}><dt><Icon size={17} aria-hidden="true"/>{label}</dt><dd>
            {headline === null || headline === undefined ? <span className="muted">Not logged</span> : <>
              <strong>{count(headline)} {units[key]}</strong><small>{period} · {daysLogged}</small>
              {!isWeight && metDays !== null && <small>Goal {count(target)} {units[key]} reached on {metDays} of {loggedDays} logged {loggedDays === 1 ? 'day' : 'days'}</small>}
            </>}
          </dd></div>;
        })}
      </dl>
    </Card>
    <Card title="Daily activity" note="Choose a metric to see the daily entries behind your summary.">
      <Field label="Show metric" options={metrics.map(([key,label]) => [key,label])} value={active.key} onChange={(event: React.ChangeEvent<HTMLSelectElement>) => setChartMetric(event.target.value)}/>
      <div className="chart-value top-gap"><strong>{current === null ? 'Not logged today' : count(current) + ' ' + units[active.key]}</strong>
        {current !== null && <span>{syncedSteps ? 'Today · Health Connect' : 'Today'}</span>}</div>
      {active.target && active.key !== 'weight' && current !== null && <progress max={active.target} value={Math.min(active.target, current)} aria-label={active.label + ' toward daily goal'}/>}
      {active.loggedDays ? <Chart points={active.values} labels={labels(days)} legend={active.key === 'weight'
        ? 'Latest weight in the last 7 days: ' + count(weekly!) + ' kg'
        : 'Daily ' + active.label.toLowerCase() + ' · last 7 days (' + units[active.key] + ')'} style={active.key === 'weight' ? 'line' : 'bars'} height={138}/> :
        <p className="muted wellness-copy">Nothing recorded for this metric in the last 7 days. Add the first log below.</p>}
      <div className="wellness-actions" role="group" aria-label="Quick fitness actions">
        {metrics.map(([key,label,Icon]) => <button key={key} className="button secondary small" onClick={() => openLog(key)}><Icon size={16} aria-hidden="true"/>Log {label.toLowerCase()}</button>)}
        <button type="button" className="button secondary small" onClick={() => go('reminders','exercise')}><Bell size={16} aria-hidden="true"/>Set exercise reminder</button>
      </div>
    </Card>
  </div>
  <div className="wellness-grid wellness-options">
    <details className="card wellness-disclosure" onToggle={event => setShowSync(event.currentTarget.open)}>
      <summary>Android Health Connect sync</summary>
      {showSync && <div className="wellness-disclosure-body">
      <p className="muted">Synced steps replace the manual total for the same date in the chart. Both entries still appear in Recent logs.</p>
      <button type="button" className="button secondary small" disabled={syncInfo.pending} onClick={() => {retrySync(n => n + 1);change();}}>Refresh sync status</button>
      {syncInfo.pending || !syncInfo.data && !syncInfo.error ? <HealthLoading message="Checking device status…"/> : syncInfo.error ? <Alert danger>Could not check device status.</Alert> : <>
        <p className="muted">Authorized devices: {syncInfo.data.device_count} · Synced records: {syncInfo.data.synced_records}</p>
        <p className="muted">{syncInfo.data.last_sync ? 'Last sync: ' + new Date(syncInfo.data.last_sync * 1000).toLocaleString()
          : syncInfo.data.device_count ? 'No sync has completed for your authorized devices yet.'
          : 'No active Android device. You can still log activity manually.'}</p>
        {syncedToday.map(item => <Row key={item.key} title={item.label} note="Today · Health Connect"><strong>{count(item.value)} {item.unit}</strong></Row>)}
      </>}
      </div>}
    </details>
    <details className="card wellness-disclosure" onToggle={event => setShowTrends(event.currentTarget.open)}>
      <summary>Statistical trend signals</summary>
      {showTrends && <div className="wellness-disclosure-body">
      <p className="muted">Trends compare recorded days and are not clinical assessments.</p>
      {mlTrends.pending || !mlTrends.data && !mlTrends.error ? <HealthLoading message="Loading fitness statistics…"/> : mlTrends.error ? <Alert danger>Could not load fitness statistics.</Alert> :
      metrics.some(([key]) => mlTrends.data?.metrics?.[key]) ? metrics.map(([key, label]) => {
        const v = mlTrends.data.metrics[key];
        if (!v) return null;
        const hasDailyWindow = Number.isInteger(v.observed_days_7d);
        const sampled = v.observed_days_7d === 1 ? '1 logged day' : v.observed_days_7d + ' logged days';
        const average = !hasDailyWindow ? 'Daily average unavailable' : v.moving_avg_7d === null ? 'No logs in the past 7 days'
          : '7-day average: ' + count(v.moving_avg_7d) + ' ' + units[key] + ' (' + sampled + ')';
        const trend = v.count >= 3 ? 'Trend: ' + v.direction : 'Trend needs 3 logged days';
        return <Row key={key} Icon={Gauge} title={label} note={average + ' · ' + trend}/>;
      }) : <p className="muted">No fitness data yet. Log an activity to see daily statistics.</p>}
      </div>}
    </details>
  </div>
  <Card title="Recent logs">{history.length ? history.slice(0,50).map((item: any) => <Row key={item.id} title={title(item.metric)}
    note={day(item.day) + (item.source === 'health_connect' ? ' · Health Connect' : item.source ? ' · Synced' : ' · Manual/profile') + (item.detail ? ' · ' + item.detail : '')}>
    <strong>{count(item.value)} {units[item.metric] || item.unit || ''}</strong><button className="button secondary small" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button>
  </Row>) : <Empty Icon={Activity}>Your activity logs will appear here.</Empty>}</Card>
  {modal === 'log' && <DialogForm title="Log fitness or lifestyle metric" close={close} label="Save activity" onDone={change} onSave={save}>
    <Field label="Activity" name="metric" value={metric} onChange={(e: any) => {setMetric(e.target.value);setActivityDetail('');}} options={metrics.map(([key,label]) => [key,label])}/>
    <div className="form-grid"><Field key={metric} label={'Amount (' + units[metric] + ')'} name="value" type="number" min={metric === 'steps' ? '1' : metric === 'weight' ? '2' : '.01'} max={String(metricMaximum[metric])} step={metric === 'steps' ? '1' : 'any'} required/>
    <Field label="Date" name="day" type="date" max={today} defaultValue={today} required/></div>
    <ActivityDetail key={metric} metric={metric} value={activityDetail} onEdit={setActivityDetail}/>
  </DialogForm>}
  {modal === 'goals' && <DialogForm title="Edit fitness goals" close={close} onDone={change} onSave={saveGoals}>
    <div className="form-grid">{metrics.map(([key,label]) => <Field key={key} label={label + ' (' + units[key] + ')'} name={key} type="number" step={key === 'steps' ? '1' : 'any'} min={key === 'steps' ? '1' : '.01'} max={String(metricMaximum[key])} defaultValue={profile.goals?.[key] ?? ''}/>)}</div>
  </DialogForm>}
  {modal === 'delete' && <Confirm title="Delete fitness entry?" close={close} label="Delete entry" onDone={change} onSave={() => api('/health/record/' + target.id,'DELETE')}>This entry will be removed from your totals and charts.</Confirm>}
  </>;
}

function ActivityDetail({metric, value, onEdit}: {metric: string; value: string; onEdit: (text: string) => void}) {
  const exercise = metric === 'exercise';
  const [searchOpen, setSearchOpen] = useState(false);
  const [names, setNames] = useState<string[]>([]);
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => {
    if (!exercise || !searchOpen || names.length || unavailable) return;
    let active = true;
    import('./exercise-names.json').then(module => {
      if (active) setNames(module.default);
    }).catch(() => { if (active) setUnavailable(true); });
    return () => { active = false; };
  }, [exercise, searchOpen, names.length, unavailable]);
  const pool: string[] = exercise ? [...new Set([...commonActivities, ...names])] : lifestyleLabels[metric] ?? [];
  const matches = textMatches(pool, value);
  return <SuggestionField label={exercise ? 'Exercise type' : 'Log context (optional)'} name="detail"
    placeholder={exercise ? 'Try walking, yoga or bench press' : 'Type a short label'} maxLength={200} required={exercise}
    value={value} items={matches} nameFor={name => name} onEdit={onEdit} onSelect={onEdit} onSearch={setSearchOpen}
    listLabel={exercise ? 'Suggested exercises' : 'Suggested activity context'}
    loading={exercise && !names.length && !unavailable}
    status={value.trim() && !matches.length ? exercise && !names.length && !unavailable ? 'Loading exercise names…' :
      'No matching suggestion. You can keep your own text.' : undefined}>
    {exercise && <small>Names from <a href="https://github.com/yuhonas/free-exercise-db" target="_blank" rel="noreferrer">Free Exercise DB</a>. Select what you did, then enter your actual minutes.</small>}
  </SuggestionField>;
}

const prompts = [
  ['What helped', 'What felt manageable today?'],
  ['Study or work', 'What is one thing you made progress on, even if it is unfinished?'],
  ['Stress', 'What weighed on you today? What can wait until tomorrow?'],
  ['Rest', 'What might make it easier to switch off tonight?'],
  ['Self-kindness', 'What would you say to a friend who had the day you had?'],
];
const exercises = [
  {name:'Gentle paced breathing', aim:'Take a quiet break', seconds:60, visual:true, steps:[
    'Sit in a comfortable position and let your shoulders relax.',
    'Breathe in gently, then let the breath out without forcing it.',
    'Continue at a pace that feels comfortable. You do not have to match a count.',
  ]},
  {name:'Grounding pause', aim:'Notice what is around you', seconds:90, steps:[
    'Pause and notice how your feet, chair or another surface supports you.',
    'Find a detail you can see, a sound you can hear, and a sensation you can feel.',
    'Bring your attention back to what you are doing, at your own pace.',
  ]},
  {name:'Name the feeling', aim:'Notice what you feel without having to change it', seconds:0, steps:[
    'Pause and name the feeling that is most noticeable right now.',
    'Notice where you feel it in your body, if that is comfortable.',
    'Let yourself take a moment before you decide what to do next.',
  ]},
  {name:'A kinder sentence', aim:'Respond to yourself with a little kindness', seconds:0, steps:[
    'Think of one thing you would say to a friend in the same situation.',
    'Try saying a version of it to yourself, or write it down privately.',
  ]},
  {name:'One small next step', aim:'Make a demanding moment more manageable', seconds:0, steps:[
    'Name one thing you want to make a little easier today.',
    'Choose one action you can take. It can be as simple as making a list or asking someone for help.',
    'Decide when you will do it, or give yourself permission to leave it for later.',
  ]},
  {name:'Study reset', aim:'Return to one task', seconds:0, steps:[
    'Look away from the screen and notice what is pulling your attention.',
    'Pick one small action and start there. Set the rest aside for now.',
  ]},
  {name:'Quiet wind-down', aim:'Set one unfinished thought aside', seconds:0, steps:[
    'Write a short note about where to pick up tomorrow, if it helps.',
    'Choose one quiet thing to do next, such as putting away your phone.',
  ]},
];

function GuidedExercise({ exercise, close }: { exercise: typeof exercises[number]; close: () => void }) {
  const [timer, setTimer] = useState(exercise.seconds);
  const [endsAt, setEndsAt] = useState(() => Date.now() + exercise.seconds * 1000);
  useEffect(() => {
    if (!exercise.seconds || !endsAt) return;
    const tick = () => {
      const left = Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
      setTimer(left);
      if (!left) setEndsAt(0);
    };
    const id = window.setInterval(tick, 250);
    document.addEventListener('visibilitychange', tick);
    return () => {window.clearInterval(id);document.removeEventListener('visibilitychange', tick);};
  }, [endsAt, exercise.seconds]);
  const finish = exercise.seconds === 0 || timer === 0;
  const running = Boolean(endsAt) && !finish;
  function toggleTimer() {
    if (running) {
      setTimer(Math.max(0, Math.ceil((endsAt - Date.now()) / 1000)));
      setEndsAt(0);
    } else if (!finish) setEndsAt(Date.now() + timer * 1000);
  }
  function restart() {
    setTimer(exercise.seconds);
    setEndsAt(Date.now() + exercise.seconds * 1000);
  }
  return <Modal title={exercise.name} close={close}>
    <ol className="wellness-steps">{exercise.steps.map(step => <li key={step}>{step}</li>)}</ol>
    {exercise.seconds > 0 && <div className="wellness-timer">
      <div className={exercise.visual ? 'wellness-breath' : undefined} data-running={running} aria-hidden="true">
        <strong className="timer">{timer > 0 ? timer + 's' : <Check size={30}/>}</strong>
      </div>
      <progress aria-label="Exercise time elapsed" max={exercise.seconds} value={exercise.seconds - timer}/>
    </div>}
    <p className="muted">{exercise.seconds ? 'Stop any time if you feel uncomfortable. ' : ''}Nothing in this exercise is saved.</p>
    {exercise.seconds > 0 && <p className="muted" role="status">{finish ? 'Timer finished.' : !running ? 'Timer paused.' : ''}</p>}
    <div className="wellness-actions">
      {exercise.seconds > 0 && !finish && <button type="button" className="button primary" onClick={toggleTimer}>{running ? 'Pause timer' : 'Resume timer'}</button>}
      {exercise.seconds > 0 && <button type="button" className="button secondary" onClick={restart}>Restart timer</button>}
      <button type="button" className="button secondary" onClick={close}>{finish ? 'Done' : 'Stop exercise'}</button>
    </div>
  </Modal>;
}

export function Wellness({ info, change, version, go }: any) {
  const [tab, setTab] = useState('checkin');
  const [modal, setModal] = useState('');
  const [target, setTarget] = useState<any>(null);
  const [exercise, setExercise] = useState<typeof exercises[number] | null>(null);
  const [crisis, setCrisis] = useState(false);
  const [showSupport, setShowSupport] = useState(false);
  const [prompt, setPrompt] = useState(0);
  const [journalTags, setJournalTags] = useState('');
  const [exerciseSearch, setExerciseSearch] = useState('');
  const tagParts = journalTags.split(',');
  const tagPrefix = tagParts.slice(0, -1).map(part => part.trim()).filter(Boolean);
  const tagSuggestions = textMatches(journalTopics.filter(tag => !tagPrefix.some(part => part.toLowerCase() === tag.toLowerCase())), tagParts.at(-1) || '');
  const openJournal = () => {setJournalTags('');setModal('journal');};
  const journal = useLoad(tab === 'journal' ? '/health/journal' : null, version, true);
  const days = series(info.today,30);
  const data = info.rows.filter((r: any) => r.kind === 'mood');
  const weekDays = days.slice(-7);
  const week = weeklyCheckins(data, weekDays);
  const byDay = new Map<string, { mood: number; stress: number; entries: number }>();
  for (const row of data) {
    const stats = byDay.get(row.day) ?? {mood:0, stress:0, entries:0};
    stats.mood += row.mood; stats.stress += row.stress; stats.entries += 1;
    byDay.set(row.day, stats);
  }
  const hasChartData = days.some(day => byDay.has(day));
  const avg = (metric: 'mood' | 'stress', day: string) => {
    const stats = byDay.get(day);
    return stats ? Number((stats[metric] / stats.entries).toFixed(1)) : null;
  };
  const weekAvg = (metric: 'mood' | 'stress') => {
    const recorded = weekDays.flatMap(day => {
      const stats = byDay.get(day);
      return stats ? [stats[metric] / stats.entries] : [];
    });
    return recorded.length ? count(recorded.reduce((sum, value) => sum + value, 0) / recorded.length) : null;
  };
  const close = () => setModal('');
  return <><PageHead title="Mental wellness" description="Check in with yourself, reflect privately or take a short pause.">
    {tab === 'journal' ? <Add onClick={openJournal}>Write entry</Add> : <Add onClick={() => setModal('mood')}>Log mood</Add>}
  </PageHead>
  <div className="tabs">{[['checkin','Mood & stress'],['journal','Journal'],['exercises','Exercises']].map(([key,text]) => <button key={key} className={key===tab ? 'selected' : ''} aria-pressed={key===tab} onClick={() => setTab(key)}>{text}</button>)}</div>
  <div className="wellness-support">
    <p className="muted">Self-care and reflection, not a diagnosis or a monitored service.</p>
    {!crisis && <button type="button" className="text-button" aria-expanded={showSupport}
      onClick={() => setShowSupport(!showSupport)}>{showSupport ? 'Hide support options' : 'See support options'}</button>}
  </div>
  {(crisis || showSupport) && <Emergency crisis/>}
  {tab === 'checkin' && <>
    <div className="wellness-grid">
      <Card title="Your private check-in" note="Last 7 days · A reflection of what you logged, not an assessment.">
        {week.loggedDays ? <dl className="wellness-metrics wellness-checkin-stats">
          <div><dt>Days checked in</dt><dd><strong>{week.loggedDays} of 7</strong></dd></div>
          <div><dt>Average mood</dt><dd><strong>{weekAvg('mood')} / 5</strong></dd></div>
          <div><dt>Average stress</dt><dd><strong>{weekAvg('stress')} / 5</strong></dd></div>
        </dl> : <p className="muted wellness-copy">No check-ins in the last 7 days. Start with how you feel today; there’s no right answer.</p>}
        {week.loggedDays > 0 && <ul className="wellness-week" aria-label="Check-ins over the last 7 days" role="list">
          {weekDays.map(date => <li key={date} data-checked={byDay.has(date)}>
            <span aria-hidden="true">{date.slice(-2)} {byDay.has(date) ? '✓' : '·'}</span>
            <span className="sr-only">{day(date)}: {byDay.has(date) ? 'Checked in' : 'Not logged'}</span>
          </li>)}
        </ul>}
        <div className="wellness-actions" role="group" aria-label="Check-in actions">
          <button type="button" className="button primary small" onClick={() => setModal('mood')}>{week.checkedToday ? 'Add another check-in' : 'Check in now'}</button>
          <button type="button" className="button secondary small" onClick={() => go('reminders','wellness')}><Bell size={16} aria-hidden="true"/>Set check-in reminder</button>
        </div>
      </Card>
      <Card title="What would help right now?" note="Try a short exercise or write something for yourself. Neither requires a check-in.">
        <div className="wellness-actions">
          <button type="button" className="button secondary small" onClick={() => setExercise(exercises[1])}><Wind size={17} aria-hidden="true"/>Take a short pause</button>
          <button type="button" className="button secondary small" onClick={() => setExercise(exercises.find(item => item.name === 'One small next step')!)}>Find one small next step</button>
          <button type="button" className="button secondary small" onClick={() => {setTab('journal');openJournal();}}><BookOpen size={17} aria-hidden="true"/>Reflect privately</button>
        </div>
        <p className="muted wellness-copy">For extra support, consider talking with someone you trust or a qualified professional.</p>
      </Card>
    </div>
    {hasChartData && <div className="wellness-grid">{(['mood','stress'] as const).map(key => <Card key={key} title={title(key) + ' over 30 days'} note="Daily average of recorded check-ins (1–5). Gaps are days without a check-in.">
      <Chart points={days.map(d => avg(key,d))} labels={labels(days,true)} legend={title(key) + ' check-ins during the past 30 days'} style="line" height={142}/>
    </Card>)}</div>}
  </>}
  {tab === 'journal' && <div className="wellness-grid">
    <Card title="Private journal" note="Journal entries aren’t sent to Nexa or shared with your doctor.">
      <State state={journal}>{(items: any[]) => items.length ? items.map(item => <Row Icon={BookOpen} key={item.id} title={day(item.day)} note={item.body}>
        {item.tags?.length > 0 && <Pill value={item.tags.join(', ')}/>}<button className="button small secondary" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button></Row>) :
        <Empty Icon={BookOpen} action={<button className="button secondary" onClick={openJournal}>Write an entry</button>}>You haven’t written any entries yet.</Empty>}</State>
    </Card>
    <Card title="A prompt for reflection" note="A sentence is enough.">
      <Field label="Reflection topic" value={String(prompt)} options={prompts.map(([topic], i) => [String(i), topic])}
        onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setPrompt(Number(e.target.value))}/>
      <blockquote aria-live="polite">{prompts[prompt][1]}</blockquote>
      <button className="button primary" onClick={openJournal}>Use this prompt</button>
      <button className="button secondary" onClick={() => setPrompt((prompt+1)%prompts.length)}>Next prompt</button>
    </Card>
  </div>}
  {tab === 'exercises' && <>
    <Card title="Find a short practice" note="Search by practice name or topic. Starting one does not create a log.">
      <SuggestionField label="Search wellness practices" value={exerciseSearch} maxLength={80}
        items={textMatches(exercises, exerciseSearch, item => item.name + ' ' + item.aim)} nameFor={item => item.name}
        onEdit={setExerciseSearch} onSelect={item => {setExerciseSearch(item.name);setExercise(item);}}
        listLabel="Suggested wellness practices" placeholder="Try grounding, breathing or kindness"/>
    </Card>
    <div className="wellness-grid">{exercises.map(item => <Card key={item.name} title={item.name} note={item.aim + ' · ' + (item.seconds ? item.seconds + ' seconds' : 'Untimed')}>
      <p className="muted wellness-copy">{item.steps[0]}</p><button className="button primary small" onClick={() => setExercise(item)}>
        <Wind size={17} aria-hidden="true"/>Start {item.name.toLowerCase()}
      </button>
    </Card>)}</div>
    <p className="muted wellness-copy">These are general self-care exercises, not treatment. <a href="https://www.who.int/publications/i/item/9789240003927" target="_blank" rel="noreferrer">WHO’s guide to managing stress</a></p>
  </>}
  {modal === 'mood' && <DialogForm title="How are you feeling?" close={close} label="Save check-in" onDone={change}
    onSave={(v: any) => api('/health/mood','POST',{day:v.day,mood:Number(v.mood),stress:Number(v.stress)})}>
    <Field label="Mood" name="mood" defaultValue="" required options={ [['','Choose how you feel'],['1','1 · Very low'],['2','2 · Low'],['3','3 · Okay'],['4','4 · Good'],['5','5 · Very good']]}/>
    <Field label="Stress" name="stress" defaultValue="" required options={ [['','Choose your stress level'],['1','1 · Very low'],['2','2 · Low'],['3','3 · Moderate'],['4','4 · High'],['5','5 · Very high']]}/>
    <Field label="Date" name="day" type="date" defaultValue={info.today} max={info.today} required/>
  </DialogForm>}
  {modal === 'journal' && <DialogForm title="Write a journal entry" close={close} label="Save entry" onDone={change} onSave={async (v: any) => {
    const result = await api('/health/journal','POST',{body:v.body,day:v.day,tags:list(v.tags)});setCrisis(Boolean(result.crisis));
  }}><Field label="Entry" name="body" area rows={7} required placeholder={prompts[prompt][1]}/>
    <SuggestionField label="Tags" name="tags" value={journalTags} items={tagSuggestions} nameFor={tag => tag}
      onEdit={setJournalTags} onSelect={tag => setJournalTags([...tagPrefix, tag].join(', ') + ', ')}
      listLabel="Suggested journal tags" placeholder="Try rest or gratitude" hint="Optional, separated by commas. Suggestions never read your entry." maxLength={200}/><Field label="Date" name="day" type="date" defaultValue={info.today} max={info.today} required/>
  </DialogForm>}
  {exercise && <GuidedExercise exercise={exercise} close={() => setExercise(null)}/>}
  {modal === 'delete' && <Confirm title="Delete journal entry?" close={close} label="Delete entry" onDone={change} onSave={() => api('/health/record/' + target.id,'DELETE')}>This entry will be permanently deleted.</Confirm>}
  </>;
}

export function Preventive({ info, go }: any) {
  const { indicators, preventive } = info;
  return <><PageHead title="Health trends" description="See patterns in the information you logged. These are not medical predictions."/>
    <div className="grid columns">
      <Card title="Body mass index" note="WHO adult categories"><div className="chart-value"><strong>{indicators.bmi ?? '—'}</strong><span>{indicators.bmi_category || 'Adult profile required'}</span></div>
      <button className="button secondary small" onClick={() => go('settings')}>Open health profile</button></Card>
      <Card title="30-day averages" note="Averages from readings recorded over the last 30 days.">
        {Object.entries(preventive.averages).length ? Object.entries(preventive.averages).map(([key,value]) => <Row key={key} Icon={Gauge} title={title(key)}><strong>{String(value)} {units[key]}</strong></Row>) : <Empty Icon={Activity}>Log readings or activities to see averages.</Empty>}
      </Card>
    </div>
    <Card title="Patterns to discuss" note="These are patterns in your recorded data. Discuss any concerns with a clinician.">
      {preventive.flags.length ? preventive.flags.map((item: any,i: number) => <Row key={i} Icon={Activity} title={title(item.name) + ' · ' + item.value} note={day(item.day) + ' · ' + item.reason}>
        <Pill value="Review with clinician"/></Row>) : <Empty Icon={Activity}>No reviewed rules flagged your recorded values.</Empty>}
    </Card>
  </>;
}
