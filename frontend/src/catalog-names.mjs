const labAliases = {
  "25-oh vitamin d": "25-OH Vitamin D",
  "albumin": "Albumin",
  "alkaline phosphatase": "Alkaline phosphatase",
  "alp": "Alkaline phosphatase",
  "alt": "ALT",
  "ast": "AST",
  "bilirubin": "Total bilirubin",
  "blood urea": "Urea",
  "blood urea nitrogen": "BUN",
  "bun": "BUN",
  "calcium": "Calcium",
  "chloride": "Chloride",
  "creatinine": "Creatinine",
  "egfr": "eGFR",
  "fasting glucose": "Fasting glucose",
  "ferritin": "Ferritin",
  "ft3": "FT3",
  "ft4": "FT4",
  "glucose": "Glucose",
  "haemoglobin": "Hemoglobin",
  "hb": "Hemoglobin",
  "hba1c": "HbA1c",
  "hdl": "HDL",
  "hemoglobin": "Hemoglobin",
  "ldl": "LDL",
  "microalbumin": "Microalbumin",
  "phosphorus": "Phosphorus",
  "platelets": "Platelets",
  "potassium": "Potassium",
  "serum creatinine": "Creatinine",
  "sgot": "AST",
  "sgpt": "ALT",
  "sodium": "Sodium",
  "total bilirubin": "Total bilirubin",
  "total cholesterol": "Total cholesterol",
  "triglycerides": "Triglycerides",
  "tsh": "TSH",
  "urea": "Urea",
  "uric acid": "Uric acid",
  "vitamin b12": "Vitamin B12",
  "vitamin d": "Vitamin D",
  "wbc": "White blood cell count",
  "white blood cell count": "White blood cell count"
};
const marketAliases = {paracetamol: 'acetaminophen'};
const normalize = text => String(text).trim().toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

export function catalogMatches(kind, query, entries = [], limit = 6) {
  const term = normalize(query);
  if (term.length < 2 || (kind === 'medicine' && /[+/]|\b(?:and|with|plus)\b/i.test(String(query)))) return [];
  const aliases = kind === 'lab' ? labAliases : marketAliases;
  const values = new Map();
  for (const [label, canonical] of Object.entries(aliases)) {
    if (!normalize(label).startsWith(term) && !normalize(canonical).startsWith(term)) continue;
    if (kind === 'lab') values.set(canonical, {value: canonical, label: canonical, rank: normalize(label) === term ? 0 : 1});
    else if (entries.includes(canonical)) values.set(label, {value: label, label: `${label} (${canonical})`, rank: normalize(label) === term ? 0 : 1});
  }
  if (kind === 'medicine') for (const entry of entries) {
    const name = normalize(entry);
    const key = entry.trim().toLowerCase();
    if (name.startsWith(term) && !values.has(key)) values.set(key, {value: entry, label: entry, rank: name === term ? 0 : 2});
  }
  return Array.from(values.values()).sort((a, b) => a.rank - b.rank || a.label.localeCompare(b.label)).slice(0, limit);
}

export function medicineBuckets(query) {
  const initial = normalize(query)[0] || '';
  if (!/^[a-z]$/.test(initial)) return [];
  const initialBucket = (letter) => ['a-f','g-l','m-r','s-z'].find(span => span[0] <= letter && letter <= span[2]);
  const aliases = Object.entries(marketAliases).filter(([name]) => name.startsWith(normalize(query)));
  return [...new Set([initialBucket(initial), ...aliases.map(([, target]) => initialBucket(target[0]))])];
}
