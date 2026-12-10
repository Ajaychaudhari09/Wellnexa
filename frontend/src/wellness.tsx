'use client';
import React, { useEffect, useRef, useState } from 'react';
import { Activity, Apple, Bell, BookOpen, Check, Droplets, Footprints, Gauge, Heart, Leaf, Moon, Scale, ScanBarcode, ShoppingBasket, Wind } from 'lucide-react';
import { Add, Alert, api, Card, Chart, Confirm, count, day, DialogForm, Empty, Emergency, Field, list, Modal, number, PageHead, Pill, Progress, Row, State, title, units, useLoad } from './ui';
import { labels, metricValue, series } from './patient';
import { FoodBarcode, FoodLabel, LoggedFoodNutrients } from './food-barcode';
import { FoodPhoto } from './food-photo';
import './food-catalog.css';
import { weeklyCheckins, weeklyFitness } from './wellness-summary.mjs';
import { foodCatalogMatches, foodTotals, measuredAmount, nutrientFields, portionText, servingEstimate } from './nutrition.mjs';

function nutrientSummary(nutrients: any) {
  return nutrientFields.map(([key, unit]) =>
    typeof nutrients?.[key] === 'number' && Number.isFinite(nutrients[key]) ? count(nutrients[key]) + ' ' + unit : unit + ' unknown',
  ).join(' · ');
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
  const catalog = new Map<string, any>((foods.data ?? []).map((item: any) => [item.name, item]));
  const estimates = (nlResult?.items ?? []).map((item: any, i: number) => servingEstimate(catalog.get(item.food), Number(portions[i])));
  const match = (foods.data ?? []).find((item: any) => item.name.toLowerCase() === foodName.trim().toLowerCase());
  const suggestions = foodCatalogMatches(foods.data ?? [], foodName);
  const unitOptions = match?.portions ?? {};
  const gramFactor = foodUnit === 'g' ? 1 : unitOptions[foodUnit];
  const converted = measuredAmount(Number(foodAmount), gramFactor);
  const manualEstimate = servingEstimate(match, converted ?? NaN);
  function displayAmount(item: any) {
    const amount = ['g', 'ml'].includes(item.unit) ? portionText(item.amount, item.unit) : portionText(item.grams, 'g');
    return item.entered_unit ? portionText(item.entered_amount, item.entered_unit) + ' (' + amount + ')' : amount;
  }
  function pickFood(name: string) {
    setFoodName(name);setFoodUnit('g');setFoodAmount('');
  }
  function openFood(item?: any, photoFood?: string) {
    setScanNotice(null);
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
          food: item.food, grams: Number(portions[index]), meal: mealType, day: draftDay,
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
  return <><PageHead title="Nutrition" description="See what you’ve eaten, set targets and build a daily meal plan.">
    <button className="button secondary" onClick={() => setModal('target')}>Nutrition settings</button><button type="button" className="button secondary" onClick={() => {setScanNotice(null);setModal('barcode');}}><ScanBarcode size={18}/> Scan barcode</button><button type="button" className="button secondary" onClick={() => openLabel()}>Scan nutrition label</button><button type="button" className="button secondary" onClick={() => {setScanNotice(null);setModal('food-photo');}}>Scan food photo</button><Add onClick={() => openFood()}>Log food</Add>
  </PageHead>
  <div className="tabs">{[['log','Food log'],['plan','Meal plan & groceries']].map(([key,text]) => <button className={key===tab ? 'selected' : ''} aria-pressed={key===tab} key={key} disabled={busy} onClick={() => { if (key !== tab) {resetParse();setTab(key);} }}>{text}</button>)}</div>
  {profile.allergies?.length > 0 && <Alert>Recorded allergies: {profile.allergies.join(', ')}. Verify ingredient labels and cross-contact information.</Alert>}
  {error && <Alert danger>{error}</Alert>}
  {scanNotice && <div className="action-row">
    <p role="status">Logged {scanNotice.food} for {day(scanNotice.day)}.</p>
    {scanNotice.day === info.today && <button type="button" className="text-button" onClick={() => go('overview')}>See today in Overview</button>}
  </div>}
  {tab === 'log' && <div className="grid columns">
    <Card title="Describe your meal" note="Type what you ate in English or Hinglish. Check the foods and portions before saving.">
      <form className="form" onSubmit={parseMealText}>
        <Field label="What did you eat?" maxLength={500} value={nlText} disabled={busy} onChange={(e: any) => {setNlText(e.target.value);resetParse();setError('');}} placeholder="I ate two rotis, one bowl of dal and 100 grams of paneer" />
        <button className="button secondary" type="submit" disabled={busy || parsing || !nlText.trim()}>Find foods</button>
      </form>
      {parsing && <p className="muted" role="status">Finding matching foods…</p>}
      {parseError && <Alert danger>{parseError}</Alert>}
      {nlResult && <div className="subsection" style={{marginTop: '12px'}}>
        {nlResult.items?.length ? <>
          <p className="muted">Check each portion and meal type. Source: WellNexa’s bundled food catalog (per 100 g). Estimates vary with recipes and brands. Unlisted nutrients are unknown.</p>
          {foods.error && <Alert danger>The food catalog couldn’t load. <button type="button" className="text-button" onClick={() => retryCatalog(n => n + 1)}>Try again</button></Alert>}
          <div className="form-grid">
            <Field label="Meal type" options={foodMeals} value={mealType} disabled={busy} onChange={(e: any) => setMealType(e.target.value)}/>
            <Field label="Meal date" type="date" value={draftDay} max={info.today} disabled={busy} onChange={(e: any) => setDraftDay(e.target.value)}/>
          </div>
          {nlResult.items.map((it: any, i: number) => (
            <Row key={i} Icon={Apple} title={it.food} note={estimates[i]
              ? nutrientSummary(estimates[i]) : 'An estimate needs a catalog match and a portion of 0.1–5000 g.'}>
              <Field label={it.food + ' portion (g)'} type="number" min="0.1" max="5000" step="0.1" value={portions[i]} disabled={busy}
                onChange={(e: any) => setPortions(portions.map((value, index) => index === i ? e.target.value : value))}/>
            </Row>
          ))}
          {nlResult.assumptions?.map((a: string, i: number) => <p className="muted" key={i}>{a}</p>)}
          {nlResult.unresolved?.length > 0 && <p className="muted">Not matched: {nlResult.unresolved.join(', ')}. Those items won’t be logged.</p>}
          <button className="button primary small" disabled={busy || !draftDay || draftDay > info.today || estimates.some((estimate: any) => !estimate)} onClick={confirmParsedMeal}>{busy ? 'Saving…' : 'Confirm & log meal'}</button>
        </> : <p className="muted">No catalog foods matched. Try logging from the catalog button above.</p>}
      </div>}
    </Card>
    <Card title="Daily totals" note={day(dayFilter)} action={<Field label="Log date" type="date" max={info.today} value={dayFilter} onChange={(e: any) => e.target.value && setDay(e.target.value)}/>}>
      <button className="button secondary small" type="button" onClick={() => go('reminders','food')}><Bell size={16} aria-hidden="true"/>Set meal reminder</button>
      <div className="chart-value top-gap"><strong>{totals.kcal === null ? 'Unknown' : count(totals.kcal)}</strong><span>kcal {target ? 'of ' + count(target) : 'logged'}</span></div>
      {target && totals.kcal !== null && <Progress max={target} value={totals.kcal} label="Energy toward calorie target"/>}
      <div className="macros">{[['protein','Protein'],['carbs','Carbohydrates'],['fat','Fat']].map(([key,label]) => <div key={key}><strong>{totals[key] === null ? 'Unknown' : count(totals[key]) + ' g'}</strong><small>{label}</small></div>)}</div>
      <p className="muted">Totals cover foods logged on this date. Values come from the bundled catalog, a confirmed barcode lookup, or a reviewed package label.</p>
      <p className="muted">{info.indicators.estimated_calories ? 'Estimated adult needs: ' + count(info.indicators.estimated_calories) + ' kcal/day (Mifflin–St Jeor and activity level).' : 'Complete your adult profile to see an estimated target.'}</p>
    </Card>
    {recent.length > 0 && <Card title="Repeat a recent food" note="Start with an editable copy for today. Nothing is logged until you confirm.">
      {recent.map(item => <Row key={item.id} Icon={Apple} title={item.food} note={displayAmount(item) + ' · ' + item.meal + ' · ' + day(item.day)}>
        <button type="button" className="button secondary small" disabled={busy} aria-label={'Repeat ' + item.food + ' (' + item.meal + ')'} onClick={() => openFood(item)}>Repeat</button>
      </Row>)}
    </Card>}
    <Card title="Food log">
      {all.length ? foodMeals.map(meal => {
        const rows = all.filter((item: any) => item.meal === meal);
        return rows.length ? <div className="subsection" key={meal}><h3>{meal}</h3>{rows.map((item: any) => <div key={item.id}><Row Icon={Apple} title={item.food} note={displayAmount(item) + (item.barcode ? ' · Packaged food' : item.source === 'Reviewed package label' ? ' · Reviewed package label' : '') + ' · ' + nutrientSummary(item.nutrients)}>
          <button className="button secondary small" onClick={() => {setSelected(item);setModal('delete');}}>Delete</button>
        </Row>{(item.barcode || item.source === 'Reviewed package label') && <LoggedFoodNutrients barcode={item.barcode} nutrients={item.nutrients}/>}</div>)}</div> : null;
      }) : <Empty Icon={Apple} action={<button className="button secondary" onClick={() => openFood()}>Log food</button>}>No foods were logged for this date.</Empty>}
    </Card>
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
      {savedGroceries.error ? <Alert danger>Could not load your grocery list.</Alert> : savedGroceries.pending ? <p className="muted">Loading grocery list…</p> : groceries.length
        ? <div className="shopping">{groceries.map((item: any, idx: number) => <label className="check" key={item.name + '-' + idx}><input type="checkbox" checked={Boolean(item.checked)} disabled={busy} onChange={() => toggleGrocery(idx)}/><span>{item.name}</span><small>{item.amount}</small></label>)}</div>
        : <Empty Icon={ShoppingBasket}>Choose “Use plan as grocery list” to add a plan’s ingredients.</Empty>}
    </Card>
  </div>}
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
        await api('/health/foods','POST',{ food, ...measure, meal: v.meal, day: v.day });
        showSavedFood(v.day, food);
      } finally { savingFood.current = false; }
    }}>
    {foodDraft.photoFood !== undefined && <p className="muted">{foodDraft.photoFood ? 'Suggested from the photo: ' + foodDraft.photoFood + '. Change it if needed.' :
      'No food selected from the photo. Choose a catalog match below.'} Enter what you actually ate. Nutrients are catalog estimates, not measurements from the photo.</p>}
    <Field label="Food from catalog" name="food" required value={foodName}
      onChange={(e: React.ChangeEvent<HTMLInputElement>) => pickFood(e.target.value)} placeholder="Search foods, e.g. roti or dahi" autoComplete="off"/>
    {foods.pending ? <p role="status">Loading the food catalog…</p> : foods.error ? <Alert danger>The food catalog couldn’t load. <button type="button" className="text-button" onClick={() => retryCatalog(n => n + 1)}>Try again</button></Alert> :
      suggestions.length ? <div className="food-catalog" role="group" aria-label="Food suggestions">
        {suggestions.map((item: any) => <button key={item.name} type="button" className="button secondary"
          aria-pressed={match?.name === item.name} onClick={() => pickFood(item.name)}>{item.name}</button>)}
      </div> : <p className="muted">No catalog matches. Try a shorter food name, or scan a packaged-food label.</p>}
    <div className="form-grid"><Field label="Portion unit" options={[[ 'g', 'Grams (g)'],
      ...Object.entries(unitOptions).map(([key, value]) => [key, key[0].toUpperCase() + key.slice(1) + ' (about ' + value + ' g)'])]}
      value={foodUnit} onChange={(e: any) => {setFoodUnit(e.target.value);setFoodAmount('');}}/>
    <Field label={foodUnit === 'g' ? 'Quantity (g)' : 'Quantity'} name="quantity" type="number" step="0.001" min={foodUnit === 'g' ? '0.1' : '0.001'} max={foodUnit === 'g' ? 5000 : 100} required
      value={foodAmount} onChange={(e: any) => setFoodAmount(e.target.value)}/>
    <Field label="Meal" name="meal" options={foodMeals} defaultValue={foodDraft.meal}/>
    <Field label="Date" name="day" type="date" defaultValue={foodDraft.day} max={info.today} required/></div>
    <p className="muted">{manualEstimate ? (foodUnit === 'g' ? '' : 'Estimated weight: ' + converted + ' g · ') + nutrientSummary(manualEstimate) + ' · Source: WellNexa’s bundled food catalog.'
      : 'Select a catalog food and enter a quantity to preview the estimate.'}</p>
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
  const syncInfo = useLoad('/health/sync/status', version + syncRetry, true);
  const mlTrends = useLoad('/health/analytics/trends', version, true);
  const [modal, setModal] = useState('');
  const [metric, setMetric] = useState<string>('steps');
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
  const syncedToday = ['distance', 'active_calories', 'active_minutes'].flatMap((key, index) => {
    const row = history.filter((item: any) => item.day === today && item.metric === key && item.source === 'health_connect')
      .sort((a: any,b: any) => (b.synced_at || b.created) - (a.synced_at || a.created))[0];
    return row ? [{key, value: row.value, label: ['Distance', 'Estimated active calories', 'Active time'][index],
      unit: ['km','kcal','min'][index]}] : [];
  });
  const close = () => setModal('');
  const openLog = (key: string) => {setMetric(key);setModal('log');};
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
  <Card title="Your last 7 days" note="Each row counts days with a record. Days without a log aren’t treated as zero. Goal comparisons use your current targets.">
    <div className="action-row" role="group" aria-label="Quick fitness actions">
      <button type="button" className="button secondary small" onClick={() => openLog('exercise')}><Activity size={17}/>Log movement</button>
      <button type="button" className="button secondary small" onClick={() => openLog('water')}><Droplets size={17}/>Log hydration</button>
      <button type="button" className="button secondary small" onClick={() => openLog('sleep')}><Moon size={17}/>Log rest</button>
      <button type="button" className="button secondary small" onClick={() => go('reminders','exercise')}><Bell size={16} aria-hidden="true"/>Set exercise reminder</button>
    </div>
    {weeklyMetrics.filter(({key}) => key !== 'weight').map(({key,label,Icon,target,loggedDays,metDays}) =>
      <Row key={key} Icon={Icon} title={label}
        note={!loggedDays ? 'No records in this period' : loggedDays + ' of 7 days logged' +
          (metDays === null ? ' · No daily target set' : ' · Target reached on ' + metDays + ' of ' + loggedDays + ' logged ' + (loggedDays === 1 ? 'day' : 'days'))}>
        {metDays !== null && <Pill value={count(target) + ' ' + units[key] + ' per day'}/>}
      </Row>)}
  </Card>
  <div className="grid columns">{weeklyMetrics.map(({key,label,Icon,values,target:goal,total}) => {
    const current = values[values.length-1];
    const syncedSteps = key === 'steps' && history.some(item => item.day === today && item.metric === key && item.source === 'health_connect');
    const observed = values.filter((v): v is number => v !== null);
    const weekly = key === 'weight' ? observed.at(-1) : total;
    return <Card title={label} key={key} note={goal ? 'Goal: ' + count(goal) + ' ' + units[key] + (key === 'weight' ? '' : ' daily') : 'No goal set'} action={<button className="button secondary small" onClick={() => openLog(key)}>Log {label.toLowerCase()}</button>}>
      <div className="chart-value"><span className="stat-icon violet"><Icon size={19}/></span><strong>{current === null ? '—' : count(current)}</strong><span>{units[key]} today{syncedSteps ? ' · Health Connect' : ''}</span></div>
      {goal && key !== 'weight' && (current === null ? <small className="muted">No entry today to compare with your goal.</small> :
        <progress max={goal} value={Math.min(goal, current)} aria-label={label + ' toward daily goal'}/>)}
      {observed.length ? <Chart points={values} labels={labels(days)} legend={key === 'weight' ? 'Most recent in the last 7 days: ' + count(weekly) + ' kg' : 'Recorded in the last 7 days: ' + count(weekly) + ' ' + units[key]} style={key === 'weight' ? 'line' : 'bars'} height={118}/> :
        <div className="empty compact-empty">No {label.toLowerCase()} entries in the last 7 days.</div>}
    </Card>;
  })}</div>
  <div className="grid columns">
    <Card title="Android Health Connect sync" note="A synced step total replaces manual steps in the chart for the same date. Both entries remain visible in Recent logs."
      action={<button type="button" className="button secondary small" disabled={syncInfo.pending} onClick={() => {retrySync(n => n + 1);change();}}>Refresh sync status</button>}>
      {syncInfo.pending ? <p className="muted">Checking device status…</p> : syncInfo.error ? <Alert danger>Could not check device status.</Alert> : <>
        <p className="muted">Authorized devices: {syncInfo.data.device_count} · Synced records: {syncInfo.data.synced_records}</p>
        <p className="muted">{syncInfo.data.last_sync ? 'Last sync: ' + new Date(syncInfo.data.last_sync * 1000).toLocaleString()
          : syncInfo.data.device_count ? 'No sync has completed for your authorized devices yet.'
          : 'No active Android device. You can still log activity manually.'}</p>
        {syncedToday.map(item => <Row key={item.key} title={item.label} note="Today · Health Connect"><strong>{count(item.value)} {item.unit}</strong></Row>)}
      </>}
    </Card>
    <Card title="Statistical trend signals" note="Averages use days with data in the last seven days. Trends compare recorded days and are not clinical assessments.">
      {mlTrends.pending ? <p className="muted">Loading fitness statistics…</p> : mlTrends.error ? <Alert danger>Could not load fitness statistics.</Alert> :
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
    </Card>
  </div>
  <Card title="Recent logs">{history.length ? history.slice(0,50).map((item: any) => <Row key={item.id} title={title(item.metric)}
    note={day(item.day) + (item.source === 'health_connect' ? ' · Health Connect' : item.source ? ' · Synced' : ' · Manual/profile') + (item.detail ? ' · ' + item.detail : '')}>
    <strong>{count(item.value)} {units[item.metric] || item.unit || ''}</strong><button className="button secondary small" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button>
  </Row>) : <Empty Icon={Activity}>Your activity logs will appear here.</Empty>}</Card>
  {modal === 'log' && <DialogForm title="Log fitness or lifestyle metric" close={close} label="Save activity" onDone={change} onSave={save}>
    <Field label="Activity" name="metric" value={metric} onChange={(e: any) => setMetric(e.target.value)} options={metrics.map(([key,label]) => [key,label])}/>
    <div className="form-grid"><Field label={'Amount (' + units[metric] + ')'} name="value" type="number" min={metric === 'steps' ? '1' : metric === 'weight' ? '2' : '.01'} max={String(metricMaximum[metric])} step={metric === 'steps' ? '1' : 'any'} required/>
    <Field label="Date" name="day" type="date" max={today} defaultValue={today} required/></div>
    {metric === 'exercise' && <Field label="Exercise type" name="detail" placeholder="Walking, cycling, yoga…" maxLength={200} required/>}
  </DialogForm>}
  {modal === 'goals' && <DialogForm title="Edit fitness goals" close={close} onDone={change} onSave={saveGoals}>
    <div className="form-grid">{metrics.map(([key,label]) => <Field key={key} label={label + ' (' + units[key] + ')'} name={key} type="number" step={key === 'steps' ? '1' : 'any'} min={key === 'steps' ? '1' : '.01'} max={String(metricMaximum[key])} defaultValue={profile.goals?.[key] ?? ''}/>)}</div>
  </DialogForm>}
  {modal === 'delete' && <Confirm title="Delete fitness entry?" close={close} label="Delete entry" onDone={change} onSave={() => api('/health/record/' + target.id,'DELETE')}>This entry will be removed from your totals and charts.</Confirm>}
  </>;
}

const prompts = ['What felt manageable today?', 'What supported you through a difficult moment?', 'What small thing would help you tomorrow?', 'What is one thing you can set aside for now?'];
const exercises = [
  {name:'Gentle paced breathing', instruction:'Sit comfortably. Let your breath stay gentle. Try breathing in for four seconds and out for six seconds, if comfortable.', seconds:60},
  {name:'Grounding pause', instruction:'Notice five things you can see, four you can feel, three you can hear, two you can smell and one you can taste.', seconds:90},
];

export function Wellness({ info, change, version, go }: any) {
  const [tab, setTab] = useState('checkin');
  const [modal, setModal] = useState('');
  const [target, setTarget] = useState<any>(null);
  const [crisis, setCrisis] = useState(false);
  const [prompt, setPrompt] = useState(0);
  const [timer, setTimer] = useState(0);
  const [endsAt, setEndsAt] = useState(0);
  const journal = useLoad(tab === 'journal' ? '/health/journal' : null, version, true);
  const days = series(info.today,30);
  const data = info.rows.filter((r: any) => r.kind === 'mood');
  const week = weeklyCheckins(data, days.slice(-7));
  const hasChartData = days.some(d => data.some((row: any) => row.day === d));
  const finish = timer === 0;
  const avg = (metric: string, d: string) => {
    const values = data.filter((v: any) => v.day === d);
    return values.length ? Number((values.reduce((sum: number,v: any) => sum+v[metric],0)/values.length).toFixed(1)) : null;
  };
  useEffect(() => {
    if (!endsAt) return;
    const tick = () => {
      const left = Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
      setTimer(left);
      if (!left) setEndsAt(0);
    };
    const id = window.setInterval(tick, 250);
    document.addEventListener('visibilitychange', tick);
    return () => {window.clearInterval(id);document.removeEventListener('visibilitychange', tick);};
  }, [endsAt]);
  const close = () => {setEndsAt(0);setModal('');};
  const startExercise = (item: typeof exercises[number]) => {
    setTarget(item);setTimer(item.seconds);setEndsAt(Date.now() + item.seconds * 1000);setModal('exercise');
  };
  return <><PageHead title="Mental wellness" description="Make time for mood check-ins, private reflection and breathing exercises.">
    {tab === 'journal' ? <Add onClick={() => setModal('journal')}>Write entry</Add> : <Add onClick={() => setModal('mood')}>Log mood</Add>}
  </PageHead>
  <div className="tabs">{[['checkin','Mood & stress'],['journal','Journal'],['exercises','Exercises']].map(([key,text]) => <button key={key} className={key===tab ? 'selected' : ''} aria-pressed={key===tab} onClick={() => setTab(key)}>{text}</button>)}</div>
  {crisis && <Emergency crisis/>}
  {tab === 'checkin' && <>
    <Card title="Your private check-in" note="This summary reflects what you chose to record. It isn’t a mental health assessment.">
      <Row Icon={Heart} title={week.loggedDays + ' of 7 days checked in'}
        note={week.checkedToday ? 'You’ve already checked in today. You can reflect or pause if you’d like.' :
          week.loggedDays ? 'No check-in today yet. If you’d like, take a moment to notice how you feel.' :
          'No check-ins in the last 7 days. You can start with how you feel right now.'}/>
      <div className="action-row" role="group" aria-label="Check-in actions">
        <button type="button" className="button secondary small" onClick={() => setModal('mood')}>{week.checkedToday ? 'Add another check-in' : 'Check in now'}</button>
        <button type="button" className="button secondary small" onClick={() => {setTab('journal');setModal('journal');}}><BookOpen size={17}/>Reflect privately</button>
        <button type="button" className="button secondary small" onClick={() => go('reminders','wellness')}><Bell size={16} aria-hidden="true"/>Set check-in reminder</button>
        <button type="button" className="button secondary small" onClick={() => startExercise(exercises[1])}><Wind size={17}/>Take a short pause</button>
      </div>
    </Card>
    <div className="grid columns">{[['mood','Mood'],['stress','Stress']].map(([key,label]) => <Card key={key} title={label + ' over 30 days'} note="Daily average of recorded check-ins (1–5).">
      {hasChartData ? <Chart points={days.map(d => avg(key,d))} labels={labels(days,true)} legend={label + ' check-ins during the past 30 days'} style="line"/> :
        <Empty Icon={Heart}>No check-ins were logged in this period.</Empty>}
    </Card>)}</div>
  </>}
  {tab === 'journal' && <div className="grid columns">
    <Card title="Private journal" note="Your journal entries stay in your patient portal.">
      <State state={journal}>{(items: any[]) => items.length ? items.map(item => <Row Icon={BookOpen} key={item.id} title={day(item.day)} note={item.body}>
        {item.tags?.length > 0 && <Pill value={item.tags.join(', ')}/>}<button className="button small secondary" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button></Row>) :
        <Empty Icon={BookOpen} action={<button className="button secondary" onClick={() => setModal('journal')}>Write an entry</button>}>You haven’t written any entries yet.</Empty>}</State>
    </Card>
    <Card title="A prompt for reflection"><blockquote>{prompts[prompt]}</blockquote>
      <button className="button secondary" onClick={() => setPrompt((prompt+1)%prompts.length)}>Next prompt</button>
    </Card>
  </div>}
  {tab === 'exercises' && <div className="grid columns">{exercises.map(item => <Card key={item.name} title={item.name} note={item.seconds + ' seconds'}>
    <p className="muted">{item.instruction}</p><button className="button primary" onClick={() => startExercise(item)}><Wind size={18}/>Start exercise</button>
  </Card>)}</div>}
  {modal === 'mood' && <DialogForm title="How are you feeling?" close={close} label="Save check-in" onDone={change}
    onSave={(v: any) => api('/health/mood','POST',{day:v.day,mood:Number(v.mood),stress:Number(v.stress)})}>
    <Field label="Mood" name="mood" defaultValue="3" options={ [['1','1 · Very low'],['2','2 · Low'],['3','3 · Okay'],['4','4 · Good'],['5','5 · Very good']]}/>
    <Field label="Stress" name="stress" defaultValue="3" options={ [['1','1 · Very low'],['2','2 · Low'],['3','3 · Moderate'],['4','4 · High'],['5','5 · Very high']]}/>
    <Field label="Date" name="day" type="date" defaultValue={info.today} max={info.today} required/>
  </DialogForm>}
  {modal === 'journal' && <DialogForm title="Write a journal entry" close={close} label="Save entry" onDone={change} onSave={async (v: any) => {
    const result = await api('/health/journal','POST',{body:v.body,day:v.day,tags:list(v.tags)});setCrisis(Boolean(result.crisis));
  }}><Field label="Entry" name="body" area rows={7} required placeholder={prompts[prompt]}/>
    <Field label="Tags" name="tags" placeholder="rest, gratitude" hint="Optional, separated by commas."/><Field label="Date" name="day" type="date" defaultValue={info.today} max={info.today} required/>
  </DialogForm>}
  {modal === 'exercise' && <Modal title={target.name} close={close}><p>{target.instruction}</p>
    <div className="timer" aria-live="off">{finish ? <Check size={44}/> : timer + 's'}</div><p role="status">{finish ? 'Exercise complete.' : 'Stop any time if you feel uncomfortable.'}</p>
    <button className="button secondary" onClick={close}>{finish ? 'Done' : 'Stop exercise'}</button></Modal>}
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
