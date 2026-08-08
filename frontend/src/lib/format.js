export function formatCount(value) {
  if (value === null || value === undefined) return "—";
  return Number(value).toLocaleString("en-US");
}

export function formatCompact(value) {
  if (value === null || value === undefined) return "—";
  const n = Number(value);
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

// The scraper returns 50001 as a sentinel meaning "very broad", not a count.
// Rendering it as "50,001 ads" would be inventing a precise figure.
export function formatTotal(total, capped) {
  if (total === null || total === undefined) return null;
  return capped ? "50,000+" : formatCount(total);
}

export function formatDays(days) {
  if (days === null || days === undefined) return "unknown";
  if (days === 0) return "today";
  if (days === 1) return "1 day";
  return `${formatCount(days)} days`;
}

export function formatCost(usd) {
  if (!usd) return "$0.00";
  return `$${Number(usd).toFixed(2)}`;
}

export function formatDate(iso) {
  if (!iso) return "unknown";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "unknown";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function hostOf(url) {
  if (!url) return null;
  try {
    return new URL(url).host.replace(/^www\./, "");
  } catch {
    return null;
  }
}

// Detect Arabic so a block can be given the right default alignment.
export function hasArabic(text) {
  return /[؀-ۿݐ-ݿ]/.test(String(text || ""));
}
