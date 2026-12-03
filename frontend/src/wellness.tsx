'use client';
import React, { useEffect, useState } from 'react';
import { Activity, Apple, BookOpen, Check, Droplets, Footprints, Gauge, Heart, Leaf, Moon, Scale, ShoppingBasket, Sparkles, Wind } from 'lucide-react';
import { Add, Alert, after, api, Card, Chart, Confirm, count, day, DialogForm, Empty, Emergency, Field, list, Modal, number, PageHead, Pill, Progress, Row, State, title, units, useLoad } from './ui';
import { labels, metricValue, series } from './patient';

export function Nutrition({ info, change, version }: any) {
  const [tab, setTab] = useState('log');
  const [modal, setModal] = useState('');
  const [selected, setSelected] = useState<any>(null);
  const [mealPlan, setMealPlan] = useState<any>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [dayFilter, setDay] = useState(info.today);
  const foods = useLoad('/health/foods', version);
  const savedGroceries = useLoad('/health/grocery-list', version);
  const [groceries, setGroceries] = useState<any[]>([]);
  useEffect(() => { if (savedGroceries.data?.items) setGroceries(savedGroceries.data.items); }, [savedGroceries.data]);
  const [nlText, setNlText] = useState('');
  const [nlResult, setNlResult] = useState<any>(null);
  const [portions, setPortions] = useState<string[]>([]);
  const [mealType, setMealType] = useState('Lunch');
  async function parseMealText(e: any) {
    e.preventDefault();
    if (!nlText.trim()) return;
    if (busy) return;
    setBusy(true); setError(''); setNlResult(null); setPortions([]);
    try {
      const res = await api('/health/foods/parse', 'POST', {text: nlText});
      setNlResult(res);
      setPortions(res.items.map((item: any) => String(item.grams)));
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }
  async function confirmParsedMeal() {
    if (!nlResult?.items?.length || busy) return;
    setBusy(true); setError('');
    try {
      await api('/health/foods/batch', 'POST', {
        items: nlResult.items.map((item: any, index: number) => ({
          food: item.food, grams: Number(portions[index]), meal: mealType, day: dayFilter,
        })),
      });
      setNlResult(null); setNlText(''); change();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }
  const target = info.indicators.calorie_target;
  const all = info.rows.filter((r: any) => r.kind === 'food' && r.day === dayFilter);
  const keys = ['kcal','protein','carbs','fat'];
  const totals = Object.fromEntries(keys.map(k => [k, all.reduce((sum: number,r: any) => sum+r.nutrients[k],0)]));
  async function generate() {
    setBusy(true);setError('');
    try {
      const plan = await api('/health/meal-plan');
      setMealPlan(plan);
      const items = plan.items.map((item: any) => ({name: item.food, amount: item.grams + ' g', checked: false}));
      setGroceries(items);
      await api('/health/grocery-list', 'PUT', {items});
    } catch (e) {setError((e as Error).message);} finally {setBusy(false);}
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
  const close = () => setModal('');
  const profile = info.profile;
  function updateTarget(v: any) {
    const {id,kind,created,...existing} = profile;
    return api('/health/profile','PUT',{...existing,diet:v.diet,activity:v.activity,calories:number(v.calories)});
  }
  return <><PageHead title="Nutrition" description="See what you’ve eaten, set targets and build a daily meal plan.">
    <button className="button secondary" onClick={() => setModal('target')}>Nutrition settings</button><Add onClick={() => setModal('food')}>Log food</Add>
  </PageHead>
  <div className="tabs">{[['log','Food log'],['plan','Meal plan & groceries']].map(([key,text]) => <button className={key===tab ? 'selected' : ''} aria-pressed={key===tab} key={key} onClick={() => setTab(key)}>{text}</button>)}</div>
  {profile.allergies?.length > 0 && <Alert>Recorded allergies: {profile.allergies.join(', ')}. Verify ingredient labels and cross-contact information.</Alert>}
  {error && <Alert danger>{error}</Alert>}
  {tab === 'log' && <div className="grid columns">
    <Card title="Natural-language food logger" note="Describe a meal in plain English or Hinglish (e.g. 'two rotis, one dal and 100g paneer').">
      <form className="form" onSubmit={parseMealText}>
        <Field label="What did you eat?" value={nlText} disabled={busy} onChange={(e: any) => {setNlText(e.target.value);setNlResult(null);setPortions([]);setError('');}} placeholder="I ate two rotis, one bowl of dal and 100 grams of paneer" />
        <button className="button secondary" type="submit" disabled={busy || !nlText.trim()}>Parse meal</button>
      </form>
      {nlResult && <div className="subsection" style={{marginTop: '12px'}}>
        {nlResult.items?.length ? <>
          <p className="muted">Check each portion and meal type. Values are catalog estimates. Unlisted nutrients are unknown.</p>
          <Field label="Meal type" options={['Breakfast','Lunch','Dinner','Snack']} value={mealType} onChange={(e: any) => setMealType(e.target.value)}/>
          {nlResult.items.map((it: any, i: number) => {
            const scale = Number(portions[i]) / it.grams;
            const profile = [['kcal','kcal'],['protein','g protein'],['carbs','g carbs'],['fat','g fat']]
              .map(([key, unit]) => count(it.nutrients[key] * scale) + ' ' + unit).join(' · ');
            return <Row key={i} Icon={Apple} title={it.food} note={scale > 0 ? profile : 'Enter a serving size'}>
              <Field label={it.food + ' portion (g)'} type="number" min="0.1" max="5000" step="0.1" value={portions[i]}
                onChange={(e: any) => setPortions(portions.map((value, index) => index === i ? e.target.value : value))}/>
            </Row>;
          })}
          {nlResult.assumptions?.map((a: string, i: number) => <p className="muted" key={i}>{a}</p>)}
          {nlResult.unresolved?.length > 0 && <p className="muted">Not matched: {nlResult.unresolved.join(', ')}. Those items won’t be logged.</p>}
          <button className="button primary small" disabled={busy || portions.some(v => !(Number(v)>0 && Number(v)<=5000))} onClick={confirmParsedMeal}>Confirm & log meal</button>
        </> : <p className="muted">No catalog foods matched. Try logging from the catalog button above.</p>}
      </div>}
    </Card>
    <Card title="Daily totals" note={day(dayFilter)} action={<Field label="Log date" type="date" max={info.today} value={dayFilter} onChange={(e: any) => e.target.value && setDay(e.target.value)}/>}>
      <div className="chart-value"><strong>{count(totals.kcal)}</strong><span>kcal {target ? 'of ' + count(target) : 'logged'}</span></div>
      {target && <Progress max={target} value={totals.kcal} label="Energy toward calorie target"/>}
      <div className="macros">{[['protein','Protein'],['carbs','Carbohydrates'],['fat','Fat']].map(([key,label]) => <div key={key}><strong>{count(totals[key])} g</strong><small>{label}</small></div>)}</div>
      <p className="muted">{info.indicators.estimated_calories ? 'Estimated adult needs: ' + count(info.indicators.estimated_calories) + ' kcal/day (Mifflin–St Jeor and activity level).' : 'Complete your adult profile to see an estimated target.'}</p>
    </Card>
    <Card title="Food log">
      {all.length ? ['Breakfast','Lunch','Dinner','Snack'].map(meal => {
        const rows = all.filter((item: any) => item.meal === meal);
        return rows.length ? <div className="subsection" key={meal}><h3>{meal}</h3>{rows.map((item: any) => <Row key={item.id} Icon={Apple} title={item.food} note={item.grams + ' g · ' + count(item.nutrients.kcal) + ' kcal'}>
          <button className="button secondary small" onClick={() => {setSelected(item);setModal('delete');}}>Delete</button>
        </Row>)}</div> : null;
      }) : <Empty Icon={Apple} action={<button className="button secondary" onClick={() => setModal('food')}>Log food</button>}>No foods were logged for this date.</Empty>}
    </Card>
  </div>}
  {tab === 'plan' && <div className="grid columns">
    <Card title="Daily meal plan" note="A general wellness suggestion based on your diet, allergies and calorie target."
      action={<button className="button primary small" disabled={busy} onClick={generate}>{busy ? 'Generating…':'Generate plan'}</button>}>
      {mealPlan ? <>
        <div className="chart-value"><strong>{count(mealPlan.total)}</strong><span>kcal of {count(mealPlan.target)}</span></div>
        {mealPlan.items.map((item: any, i: number) => <Row key={i} Icon={Leaf} title={item.food} note={item.meal + ' · ' + item.grams + ' g · ' + item.reason}><strong>{item.kcal} kcal</strong></Row>)}
        <p className="muted">Food data from <a href={mealPlan.source} target="_blank" rel="noreferrer">USDA FoodData Central</a>. Follow your clinician’s or dietitian’s guidance for a medical condition.</p>
      </> : <Empty Icon={Leaf}>Generate a plan to see food suggestions.</Empty>}
    </Card>
    <Card title="Grocery list" note="Check ingredients off as you shop.">
      {groceries.length ? <div className="shopping">{groceries.map((item: any, idx: number) => <label className="check" key={item.name + '-' + idx}><input type="checkbox" checked={Boolean(item.checked)} disabled={busy} onChange={() => toggleGrocery(idx)}/><span>{item.name}</span><small>{item.amount}</small></label>)}</div> : <Empty Icon={ShoppingBasket}>Your meal plan supplies the grocery list.</Empty>}
    </Card>
  </div>}
  {modal === 'food' && <DialogForm title="Log food" close={close} label="Save food entry" onDone={change}
    onSave={(v: any) => api('/health/foods','POST',{...v,grams:Number(v.grams)})}>
    <Field label="Food from catalog" name="food" required list="food-options" placeholder="Search or type a food name"/>
    <datalist id="food-options">{foods.data?.map((item: any) => <option value={item.name} key={item.name}/>)}</datalist>
    <div className="form-grid"><Field label="Quantity (g)" name="grams" type="number" step=".1" min=".1" max="5000" required/>
    <Field label="Meal" name="meal" options={['Breakfast','Lunch','Dinner','Snack']}/></div>
    <Field label="Date" name="day" type="date" defaultValue={dayFilter} max={info.today} required/>
  </DialogForm>}
  {modal === 'target' && <DialogForm title="Nutrition settings" close={close} onDone={() => {setMealPlan(null);change();}} onSave={updateTarget}>
    <Field label="Diet preference" name="diet" defaultValue={profile.diet || 'omnivore'} options={ [['omnivore','Includes meat'],['vegetarian','Vegetarian'],['vegan','Vegan']]}/>
    <Field label="Activity level" name="activity" defaultValue={profile.activity || 'sedentary'} options={['sedentary','light','moderate','active']}/>
    <Field label="Manual calorie target (kcal)" name="calories" type="number" min="800" max="8000" defaultValue={profile.calories ?? ''} hint="Leave blank to use the estimated adult target."/>
  </DialogForm>}
  {modal === 'delete' && <Confirm title="Delete food entry?" close={close} label="Delete entry" onDone={change} onSave={() => api('/health/record/' + selected.id,'DELETE')}>Your daily totals will be updated.</Confirm>}
  </>;
}

const metrics = [
  ['steps','Steps',Footprints], ['exercise','Exercise',Activity], ['sleep','Sleep',Moon], ['water','Water',Droplets], ['weight','Weight',Scale]
] as const;

export function Fitness({ info, change, version }: any) {
  const syncInfo = useLoad('/health/sync/status', version);
  const mlTrends = useLoad('/health/analytics/trends', version);
  const [modal, setModal] = useState('');
  const [metric, setMetric] = useState<string>('steps');
  const [target, setTarget] = useState<any>(null);
  const today = info.today;
  const history = info.rows.filter((r: any) => r.kind === 'fitness').sort((a: any,b: any) => b.day.localeCompare(a.day));
  const days = series(today,7);
  const profile = info.profile;
  const close = () => setModal('');
  function save(v: any) {
    return api('/health/metrics','POST',{metric:v.metric,value:Number(v.value),day:v.day,detail:v.detail || ''});
  }
  function saveGoals(v: any) {
    const {id,kind,created,...rest} = profile;
    const goals = Object.fromEntries(Object.entries(v).filter(([,value]) => value !== '').map(([key,value]) => [key,Number(value)]));
    return api('/health/profile','PUT',{...rest,goals});
  }
  return <><PageHead title="Fitness & lifestyle" description="Track movement, rest, hydration and weight at your own pace.">
    <button className="button secondary" onClick={() => setModal('goals')}>Edit goals</button><Add onClick={() => {setMetric('steps');setModal('log');}}>Log activity</Add></PageHead>
  <div className="grid columns">{metrics.map(([key,label,Icon]) => {
    const current = metricValue(history,key,today);
    const values = days.map(d => metricValue(history,key,d));
    const observed = values.filter((v): v is number => v !== null);
    const weekly = key === 'weight' ? values.filter(v => v !== null).at(-1) : observed.reduce((sum,v) => sum+v,0);
    const goal = profile.goals?.[key];
    return <Card title={label} key={key} note={goal ? 'Goal: ' + count(goal) + ' ' + units[key] + (key === 'weight' ? '' : ' daily') : 'No goal set'} action={<button className="button secondary small" onClick={() => {setMetric(key);setModal('log');}}>Log {label.toLowerCase()}</button>}>
      <div className="chart-value"><span className="stat-icon violet"><Icon size={19}/></span><strong>{current === null ? '—' : count(current)}</strong><span>{units[key]} today</span></div>
      {goal && key !== 'weight' && <Progress value={current || 0} max={goal} label={label + ' toward daily goal'}/>}
      {observed.length ? <Chart points={values} labels={labels(days)} legend={key === 'weight' ? 'Latest this week: ' + count(weekly || 0) + ' kg' : 'This week: ' + count(weekly || 0) + ' ' + units[key] + (goal ? ' of ' + count(goal*7) + ' goal' : '')} style={key === 'weight' ? 'line' : 'bars'} height={118}/> :
        <div className="empty compact-empty">No {label.toLowerCase()} entries this week.</div>}
    </Card>;
  })}</div>
  <div className="grid columns">
    <Card title="Android Health Connect sync" note="Companion app (WellNexa Sync) keeps daily steps deduplicated.">
      <p className="muted">Authorized devices: {syncInfo.data?.device_count ?? 0} · Synced records: {syncInfo.data?.synced_records ?? 0}</p>
      <p className="muted">{syncInfo.data?.last_sync ? 'Last sync: ' + new Date(syncInfo.data.last_sync * 1000).toLocaleString() : 'No Android device paired yet. Use WellNexa Sync APK or log manually above.'}</p>
    </Card>
    <Card title="Statistical trend signals" note="7-day moving average and linear trend (non-clinical).">
      {mlTrends.data?.metrics && Object.keys(mlTrends.data.metrics).length ? Object.entries(mlTrends.data.metrics).slice(0, 4).map(([k, v]: any) => (
        <Row key={k} Icon={Gauge} title={title(k)} note={`7d avg: ${v.moving_avg_7d} · Trend: ${v.direction}${v.anomalies?.length ? ' · ' + v.anomalies.length + ' outlier(s)' : ''}`} />
      )) : <p className="muted">Log at least 3 days of metrics to see trend signals.</p>}
    </Card>
  </div>
  <Card title="Recent logs">{history.length ? history.slice(0,50).map((item: any) => <Row key={item.id} title={title(item.metric)} note={day(item.day) + (item.detail ? ' · ' + item.detail : '')}>
    <strong>{count(item.value)} {units[item.metric]}</strong><button className="button secondary small" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button>
  </Row>) : <Empty Icon={Activity}>Your activity logs will appear here.</Empty>}</Card>
  {modal === 'log' && <DialogForm title="Log fitness or lifestyle metric" close={close} label="Save activity" onDone={change} onSave={save}>
    <Field label="Activity" name="metric" value={metric} onChange={(e: any) => setMetric(e.target.value)} options={metrics.map(([key,label]) => [key,label])}/>
    <div className="form-grid"><Field label={'Amount (' + units[metric] + ')'} name="value" type="number" min=".01" max="100000" step="any" required/>
    <Field label="Date" name="day" type="date" max={today} defaultValue={today} required/></div>
    {metric === 'exercise' && <Field label="Exercise type" name="detail" placeholder="Walking, cycling, yoga…" maxLength={200} required/>}
  </DialogForm>}
  {modal === 'goals' && <DialogForm title="Edit fitness goals" close={close} onDone={change} onSave={saveGoals}>
    <div className="form-grid">{metrics.map(([key,label]) => <Field key={key} label={label + ' (' + units[key] + ')'} name={key} type="number" step="any" min=".01" max="100000" defaultValue={profile.goals?.[key] ?? ''}/>)}</div>
  </DialogForm>}
  {modal === 'delete' && <Confirm title="Delete fitness entry?" close={close} label="Delete entry" onDone={change} onSave={() => api('/health/record/' + target.id,'DELETE')}>This entry will be removed from your totals and charts.</Confirm>}
  </>;
}

const prompts = ['What felt manageable today?', 'What supported you through a difficult moment?', 'What small thing would help you tomorrow?', 'What is one thing you can set aside for now?'];
const exercises = [
  {name:'Gentle paced breathing', instruction:'Sit comfortably. Let your breath stay gentle. Try breathing in for four seconds and out for six seconds, if comfortable.', seconds:60},
  {name:'Grounding pause', instruction:'Notice five things you can see, four you can feel, three you can hear, two you can smell and one you can taste.', seconds:90},
];

export function Wellness({ info, change, version }: any) {
  const [tab, setTab] = useState('checkin');
  const [modal, setModal] = useState('');
  const [target, setTarget] = useState<any>(null);
  const [crisis, setCrisis] = useState(false);
  const [prompt, setPrompt] = useState(0);
  const [timer, setTimer] = useState(0);
  const [finish, setFinish] = useState(false);
  const journal = useLoad(tab === 'journal' ? '/health/journal' : null, version);
  const days = series(info.today,30);
  const data = info.rows.filter((r: any) => r.kind === 'mood');
  const avg = (metric: string, d: string) => {
    const values = data.filter((v: any) => v.day === d);
    return values.length ? Number((values.reduce((sum: number,v: any) => sum+v[metric],0)/values.length).toFixed(1)) : null;
  };
  useEffect(() => {
    if (timer <= 0) return;
    const id = setTimeout(() => {setTimer(timer-1);if (timer===1) setFinish(true);}, 1000);
    return () => clearTimeout(id);
  }, [timer]);
  const close = () => setModal('');
  return <><PageHead title="Mental wellness" description="Make time for mood check-ins, private reflection and breathing exercises.">
    {tab === 'journal' ? <Add onClick={() => setModal('journal')}>Write entry</Add> : <Add onClick={() => setModal('mood')}>Log mood</Add>}
  </PageHead>
  <div className="tabs">{[['checkin','Mood & stress'],['journal','Journal'],['exercises','Exercises']].map(([key,text]) => <button key={key} className={key===tab ? 'selected' : ''} aria-pressed={key===tab} onClick={() => setTab(key)}>{text}</button>)}</div>
  {crisis && <Emergency crisis/>}
  {tab === 'checkin' && <div className="grid columns">{[['mood','Mood'],['stress','Stress']].map(([key,label]) => <Card key={key} title={label + ' over 30 days'} note="Daily average on a 1–5 scale">
    {data.some((item: any) => item.day >= days[0]) ? <Chart points={days.map(d => avg(key,d))} labels={labels(days,true)} legend={label + ' check-ins during the past 30 days'} style="line"/> :
      <Empty Icon={Heart} action={<button className="button secondary" onClick={() => setModal('mood')}>Log a check-in</button>}>No check-ins were logged in this period.</Empty>}
  </Card>)}</div>}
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
    <p className="muted">{item.instruction}</p><button className="button primary" onClick={() => {setTarget(item);setTimer(item.seconds);setFinish(false);setModal('exercise');}}><Wind size={18}/>Start exercise</button>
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
  {modal === 'exercise' && <Modal title={target.name} close={() => {setTimer(0);close();}}><p>{target.instruction}</p>
    <div className="timer" aria-live="off">{finish ? <Check size={44}/> : timer + 's'}</div><p role="status">{finish ? 'Exercise complete.' : 'Stop any time if you feel uncomfortable.'}</p>
    <button className="button secondary" onClick={() => {setTimer(0);close();}}>{finish ? 'Done' : 'Stop exercise'}</button></Modal>}
  {modal === 'delete' && <Confirm title="Delete journal entry?" close={close} label="Delete entry" onDone={change} onSave={() => api('/health/record/' + target.id,'DELETE')}>This entry will be permanently deleted.</Confirm>}
  </>;
}

export function Preventive({ info, go }: any) {
  const { indicators, preventive } = info;
  return <><PageHead title="Preventive insights" description="See documented indicators and trends in the data you recorded."/>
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
