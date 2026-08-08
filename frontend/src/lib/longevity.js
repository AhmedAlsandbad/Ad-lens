// One source of truth for the longevity thresholds.
//
// The badge on a card and the legend in the empty state both read this, so
// the key can never claim "30+ days" while the badge turns green at 45.

export const LONGEVITY_TIERS = [
  {
    key: "proven",
    min: 30,
    label: "30+ days",
    tone: "green",
    meaning: "Still running after a month. Almost certainly paying for itself.",
  },
  {
    key: "promising",
    min: 14,
    label: "14–30 days",
    tone: "amber",
    meaning: "Past the usual testing window. Worth watching.",
  },
  {
    key: "new",
    min: 0,
    label: "Under 14 days",
    tone: "grey",
    meaning: "Too new to tell. Could still be a test that gets killed.",
  },
];

export const TONE_CLASSES = {
  green: "border-green/40 bg-green/10 text-green",
  amber: "border-amber/40 bg-amber/10 text-amber",
  grey: "border-border bg-white/5 text-text-secondary",
};

export function tierFor(days) {
  if (days === null || days === undefined) return null;
  return LONGEVITY_TIERS.find((tier) => days >= tier.min) ?? LONGEVITY_TIERS.at(-1);
}
