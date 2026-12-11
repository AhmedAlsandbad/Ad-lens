import { useEffect, useState } from "react";
import { SPEND_EVENT, api } from "../lib/api";
import { formatCost } from "../lib/format";

const KINDS = [
  ["apify", "Apify"],
  ["llm", "AI"],
];

function Line({ label, period }) {
  const { spent_usd: spent, budget_usd: budget } = period;
  const over = budget !== null && spent >= budget;
  const near = budget !== null && !over && spent >= budget * 0.8;
  const tone = over ? "text-danger" : near ? "text-amber" : "text-text-secondary";
  return (
    <span className={tone}>
      {label} {formatCost(spent)}
      {budget !== null ? ` / ${formatCost(budget)}` : ""}
    </span>
  );
}

// Estimated spend today (UTC), against the caps in .env. Refreshes on every
// navigation, after every paid call and once a minute; it reads a local table, so it costs nothing.
export default function SpendCard({ refreshKey }) {
  const [spend, setSpend] = useState(null);

  useEffect(() => {
    let live = true;
    const load = () =>
      api
        .spend()
        .then((data) => live && setSpend(data))
        .catch(() => live && setSpend(null));
    load();
    const timer = setInterval(load, 60_000);
    window.addEventListener(SPEND_EVENT, load);
    return () => {
      live = false;
      clearInterval(timer);
      window.removeEventListener(SPEND_EVENT, load);
    };
  }, [refreshKey]);

  if (!spend) return null;

  const title = KINDS.map(
    ([kind, label]) =>
      `${label} this month: ${formatCost(spend[kind].month.spent_usd)}${
        spend[kind].month.budget_usd !== null
          ? ` of ${formatCost(spend[kind].month.budget_usd)}`
          : " (no monthly cap)"
      }`,
  ).join("\n");

  return (
    <div
      className="flex items-center gap-2 whitespace-nowrap font-mono text-[11px]"
      title={`Estimated spend, UTC.\n${title}`}
    >
      <span className="text-text-secondary">today</span>
      {KINDS.map(([kind, label]) => (
        <Line key={kind} label={label} period={spend[kind].day} />
      ))}
    </div>
  );
}
