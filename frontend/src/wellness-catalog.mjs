export const commonActivities = [
  'Walking', 'Brisk walking', 'Running', 'Cycling', 'Swimming', 'Yoga', 'Stretching',
  'Strength training', 'Dancing', 'Skipping rope', 'Hiking', 'Stair climbing',
];

export const lifestyleLabels = {
  steps: ['Morning walk', 'Walk to class', 'Walk to work', 'Walk after a meal', 'Indoor walk'],
  sleep: ['Bedtime routine', 'Regular wake time', 'Night-time sleep', 'Afternoon nap', 'After a night shift'],
  water: ['Water with a meal', 'Water bottle refill', 'Water during activity', 'Glass of water'],
  weight: ['Morning weigh-in', 'Evening weigh-in', 'Home scale', 'Clinic measurement'],
};

export const journalTopics = [
  'Rest', 'Gratitude', 'Sleep', 'Study', 'Work', 'Family', 'Friends', 'Stress', 'Energy',
  'Boundaries', 'Movement', 'Small wins', 'Connection', 'Self-kindness', 'What helped',
];

/**
 * @template T
 * @param {T[]} items
 * @param {string} query
 * @param {(value: T) => string} [label]
 * @returns {T[]}
 */
export function textMatches(items, query, label = value => String(value), limit = 8) {
  const text = String(query).trim().toLowerCase();
  const terms = text.split(/\s+/).filter(Boolean);
  if (!terms.length) return [];
  return items.map((item, i) => {
    const name = label(item).toLowerCase();
    const rank = name === text ? 0 : name.startsWith(text) ? 1 :
      terms.every(term => name.includes(term)) ? 2 : 3;
    return {item, i, rank};
  }).filter(item => item.rank < 3)
    .sort((a, b) => a.rank - b.rank || a.i - b.i).slice(0, limit).map(row => row.item);
}
