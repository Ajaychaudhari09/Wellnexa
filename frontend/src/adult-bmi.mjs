export function adultBmi(height, weight) {
  const h = Number(height), w = Number(weight);
  if (!Number.isFinite(h) || !Number.isFinite(w) || h < 40 || h > 260 || w < 2 || w > 500) return null;
  return (w / (h / 100) ** 2).toFixed(1);
}
