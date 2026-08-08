import { LongevityLegend } from "./LongevityBadge";

const STARTERS = [
  { q: "perfume", country: "EG", note: "Egypt · English keyword" },
  { q: "عطور", country: "EG", note: "Egypt · Arabic keyword" },
  { q: "skincare", country: "SA", note: "Saudi Arabia" },
  { q: "عبايات", country: "AE", note: "UAE · Arabic keyword" },
  { q: "gym membership", country: "SA", note: "Saudi Arabia" },
  { q: "meal plan", country: "EG", note: "Egypt" },
];

export default function EmptyState({ onStarter }) {
  return (
    <div className="animate-fade-in space-y-6">
      <section className="card p-6 sm:p-8">
        <h2 className="font-display text-2xl leading-snug text-text-primary sm:text-3xl">
          Advertisers stop paying for ads that lose money — so an ad still running
          after months is the closest thing to a public performance number.
        </h2>
        <p className="mt-4 max-w-2xl text-sm leading-relaxed text-text-secondary">
          This tool searches Meta&apos;s public Ad Library, sorts what it finds by how long each
          ad has been live, and lets you pull apart the ones that have survived. Longevity is the
          only signal it ranks on.
        </p>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-6">
          <h3 className="label">What the badge means</h3>
          <LongevityLegend className="mt-4" />
        </section>

        <section className="card p-6">
          <h3 className="label">Start with one of these</h3>
          <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {STARTERS.map((starter) => (
              <button
                key={`${starter.q}-${starter.country}`}
                type="button"
                onClick={() => onStarter(starter)}
                className="group rounded-md border border-border bg-bg px-3 py-2.5 text-start
                  transition-colors hover:border-green/40"
              >
                <span dir="auto" className="block text-sm text-text-primary">
                  {starter.q}
                </span>
                <span className="mt-0.5 block font-mono text-[11px] text-text-secondary">
                  {starter.note}
                </span>
              </button>
            ))}
          </div>
          <p className="mt-4 font-mono text-[11px] text-text-secondary">
            Each one runs a real scrape at the depth selected above.
          </p>
        </section>
      </div>

      <section className="card p-6">
        <h3 className="label">Where this data comes from, and what it can&apos;t see</h3>
        <div className="mt-4 grid gap-6 text-sm leading-relaxed sm:grid-cols-2">
          <div className="space-y-3">
            <p className="text-text-primary">The source</p>
            <p className="text-text-secondary">
              Meta&apos;s public Ad Library — the transparency archive Meta publishes deliberately.
              Read through a scraper of the public website, because the official API only returns
              ads that reached the EU and is empty for Egypt, Saudi Arabia and the UAE.
            </p>
          </div>
          <div className="space-y-3">
            <p className="text-text-primary">The limits</p>
            <ul className="space-y-2 text-text-secondary">
              <li>
                Spend, revenue and ROAS are not public. This tool does not estimate them, because a
                guess dressed as a number is worse than no number.
              </li>
              <li>
                Longevity is a proxy, not proof. A brand can run a losing ad out of stubbornness.
              </li>
              <li>
                Results are a sample of the archive at the depth you chose, not the whole of it.
              </li>
              <li>Creative URLs are signed by Meta and expire, so older saved ads lose images.</li>
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}
