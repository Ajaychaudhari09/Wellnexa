export function weeklyFitness(values, target) {
  const recorded = values.filter(value => Number.isFinite(value) && value >= 0);
  const hasTarget = Number.isFinite(target) && target > 0;
  return {
    loggedDays: recorded.length,
    metDays: hasTarget ? recorded.filter(value => value >= target - Number.EPSILON * Math.max(1, target) * 4).length : null,
    total: recorded.length ? recorded.reduce((sum, value) => sum + value, 0) : null,
  };
}

export function weeklyCheckins(records, days) {
  const inWeek = new Set(days);
  const logged = new Set(records.filter(row => inWeek.has(row.day)).map(row => row.day));
  return {loggedDays: logged.size, checkedToday: logged.has(days.at(-1))};
}
