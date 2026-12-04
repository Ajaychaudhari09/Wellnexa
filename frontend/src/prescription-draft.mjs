// Copy explicit prescription details into a tracker draft. Never infer a
// dosage, schedule, start date, or clinical instructions from free text.
export function writtenStockUnits(dose) {
  const match = /^([1-9]\d?)\s+(tablets?|capsules?)$/i.exec(typeof dose === 'string' ? dose.trim() : '');
  if (!match) return null;
  return { quantity: Number(match[1]), unit: match[2].toLowerCase().replace(/s$/, '') };
}
export function writtenDurationEnd(start, duration) {
  if (typeof start !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(start)) return null;
  const match = /^([1-9]\d{0,2})\s+days?$/i.exec(typeof duration === 'string' ? duration.trim() : '');
  if (!match) return null;
  const days = Number(match[1]);
  const value = new Date(start + 'T00:00:00Z');
  if (!Number.isFinite(value.valueOf()) || value.toISOString().slice(0, 10) !== start || days > 365) return null;
  value.setUTCDate(value.getUTCDate() + days - 1);
  return value.getUTCFullYear() <= 9999 ? value.toISOString().slice(0, 10) : null;
}
