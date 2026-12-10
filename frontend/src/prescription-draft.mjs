// Copy explicit prescription details into a tracker draft. Never infer a
// dosage, start date, or times not written in the verified prescription.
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

export function writtenReminderDraft(frequency) {
  const written = typeof frequency === 'string' ? frequency.trim().toLowerCase() : '';
  const at = written.split(/\s+at\s+/);
  const counts = {
    daily: 1, 'once daily': 1, 'once a day': 1, 'twice daily': 2, 'twice a day': 2,
    'two times daily': 2, '2 times daily': 2, 'three times daily': 3, '3 times daily': 3,
    'four times daily': 4, '4 times daily': 4,
  };
  const count = Object.hasOwn(counts, at[0]) ? counts[at[0]] : 1;
  if (at.length === 2 && Object.hasOwn(counts, at[0])) {
    const times = at[1].split(/\s*(?:,|\band\b)\s*/).map(value => {
      if (/^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(value)) return value;
      const clock = /^(0?[1-9]|1[012])(?::([0-5][0-9]))?\s*([ap])\.?m\.?$/.exec(value);
      if (!clock) return null;
      const hour = Number(clock[1]) % 12 + (clock[3] === 'p' ? 12 : 0);
      return String(hour).padStart(2, '0') + ':' + (clock[2] || '00');
    });
    if (times.length === count && times.every(Boolean) && new Set(times).size === count) return times;
  }
  return Array(count).fill('');
}
