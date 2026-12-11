import { LONGEVITY_TIERS, TONE_CLASSES, tierFor } from "../lib/longevity";
import { formatCount } from "../lib/format";

export default function LongevityBadge({ days, className = "" }) {
  const tier = tierFor(days);

  if (!tier) {
    return (
      <span className={`chip ${className}`} title="No start date on this ad">
        days unknown
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs
        font-mono ${TONE_CLASSES[tier.tone]} ${className}`}
      title={`${tier.label} · ${tier.meaning}\n${tier.labelAr} · ${tier.meaningAr}`}
    >
      <span className="tnum font-medium">{formatCount(days)}</span>
      <span className="opacity-70">days running</span>
    </span>
  );
}

export function LongevityLegend({ className = "" }) {
  return (
    <ul className={`space-y-2 ${className}`}>
      {LONGEVITY_TIERS.map((tier) => (
        <li key={tier.key} className="flex items-start gap-3">
          <span
            className={`mt-0.5 shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-mono
              ${TONE_CLASSES[tier.tone]}`}
          >
            {tier.label}
          </span>
          <span className="text-sm text-text-secondary">
            {tier.meaning}
            <span dir="rtl" lang="ar" className="mt-0.5 block">
              {tier.labelAr} · {tier.meaningAr}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}
