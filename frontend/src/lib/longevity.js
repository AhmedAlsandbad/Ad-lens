// One source of truth for the longevity thresholds.
//
// The badge on a card and the legend in the empty state both read this, so
// the key can never claim "30+ days" while the badge turns green at 45.

// Bands, strongest first. labelAr/meaningAr carry the same thresholds in
// Arabic so a bilingual UI never disagrees with itself. The 90+ band is the
// thesis band: a quarter of paid spend is a much stronger signal than a month.
export const LONGEVITY_TIERS = [
  {
    key: "winner",
    min: 90,
    label: "90+ days",
    labelAr: "90+ يوم",
    tone: "winner",
    meaning: "Running for a quarter or more. The strongest signal the Ad Library gives.",
    meaningAr: "شغّال ربع سنة أو أكثر. أقوى إشارة ممكن تطلع من مكتبة الإعلانات.",
  },
  {
    key: "proven",
    min: 30,
    label: "30–90 days",
    labelAr: "30–90 يوم",
    tone: "green",
    meaning: "Still running after a month. Almost certainly paying for itself.",
    meaningAr: "لسه شغّال بعد شهر. غالبًا بيجيب تكلفته.",
  },
  {
    key: "promising",
    min: 14,
    label: "14–30 days",
    labelAr: "14–30 يوم",
    tone: "amber",
    meaning: "Past the usual testing window. Worth watching.",
    meaningAr: "عدّى فترة الاختبار المعتادة. يستاهل المتابعة.",
  },
  {
    key: "new",
    min: 0,
    label: "Under 14 days",
    labelAr: "أقل من 14 يوم",
    tone: "grey",
    meaning: "Too new to tell. Could still be a test that gets killed.",
    meaningAr: "لسه جديد. ممكن يكون اختبار ويتقفل.",
  },
];

export const TONE_CLASSES = {
  winner: "border-green bg-green/20 text-green font-semibold",
  green: "border-green/40 bg-green/10 text-green",
  amber: "border-amber/40 bg-amber/10 text-amber",
  grey: "border-border bg-white/5 text-text-secondary",
};

export function tierFor(days) {
  if (days === null || days === undefined) return null;
  return LONGEVITY_TIERS.find((tier) => days >= tier.min) ?? LONGEVITY_TIERS.at(-1);
}
