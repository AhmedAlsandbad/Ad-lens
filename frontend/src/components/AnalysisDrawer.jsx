import { useEffect } from "react";
import AdCreative from "./AdCreative";
import BiText from "./BiText";
import LongevityBadge from "./LongevityBadge";
import { formatCount, formatDate } from "../lib/format";

const FIELDS = [
  ["hook_type", "Hook type"],
  ["why_it_works", "Why it works"],
  ["cta_type", "CTA type"],
  ["cta_text", "CTA text"],
  ["audience_type", "Audience"],
  ["emotional_trigger", "Emotional trigger"],
  ["ad_objective", "Objective"],
  ["longevity_insight", "What the longevity says"],
  ["arabic_notes", "Notes on the Arabic"],
  ["weakness", "Weakest part"],
  ["steal_this", "Steal this"],
];

function Score({ value }) {
  if (!value && value !== 0) return null;
  const tone = value >= 8 ? "text-green" : value >= 5 ? "text-amber" : "text-text-secondary";
  return (
    <div className="flex items-baseline gap-2">
      <span className={`font-mono text-3xl tabular-nums ${tone}`}>{value}</span>
      <span className="font-mono text-xs text-text-secondary">/ 10 hook score</span>
    </div>
  );
}

export default function AnalysisDrawer({ open, onClose, ad, result, loading, error, onRefresh }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onClose]);

  if (!open) return null;

  const analysis = result?.analysis;

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button
        type="button"
        className="absolute inset-0 bg-black/70 backdrop-blur-sm"
        onClick={onClose}
        aria-label="Close analysis"
      />

      <aside
        className="relative flex h-full w-full max-w-xl animate-slide-in flex-col border-l
          border-border bg-surface shadow-2xl"
        role="dialog"
        aria-modal="true"
        aria-label="Ad analysis"
      >
        <header className="flex items-start justify-between gap-4 border-b border-border p-5">
          <div className="min-w-0">
            <BiText
              text={ad?.page_name}
              as="h2"
              className="truncate font-display text-xl text-text-primary"
            />
            <p className="mt-1 font-mono text-[11px] text-text-secondary">
              started {formatDate(ad?.start_date)} · {ad?.countries?.join(", ") || "—"}
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn-ghost px-3 py-1.5 text-xs">
            Close
          </button>
        </header>

        <div className="flex-1 overflow-y-auto">
          {loading && (
            <div className="space-y-4 p-5">
              <div className="skeleton h-8 w-40" />
              <div className="skeleton h-24 w-full" />
              <div className="skeleton h-24 w-full" />
              <p className="font-mono text-[11px] text-text-secondary">
                Reading the copy and the creative…
              </p>
            </div>
          )}

          {error && !loading && (
            <div className="m-5 rounded-md border border-danger/40 bg-danger/5 p-4">
              <p className="text-sm text-danger">{error}</p>
            </div>
          )}

          {analysis && !loading && (
            <div className="space-y-6 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <Score value={analysis.hook_score} />
                <LongevityBadge days={ad?.days_running ?? analysis.days_running} />
              </div>

              {/* Older cached analyses predate text_only; fall back to the count. */}
              {(analysis.text_only ?? analysis.images_analysed === 0) && (
                <p
                  role="note"
                  className="rounded-md border border-amber/30 bg-amber/5 p-3 text-xs leading-relaxed text-amber"
                >
                  Text-only analysis: the model saw the ad copy but no image or video frame.{" "}
                  {analysis.text_only_reason === "no_creative_urls"
                    ? "The scrape returned no creative URLs for this ad."
                    : analysis.text_only_reason === "fetch_failed"
                      ? "Its creative URLs could not be downloaded (often an expired CDN link) — re-run the search, then analyse again."
                      : "No creative could be fetched."}{" "}
                  Judge the visual hook yourself.
                </p>
              )}

              {analysis.hook_line && (
                <section className="rounded-md border border-green/25 bg-green/5 p-4">
                  <h3 className="label mb-2">The hook, verbatim</h3>
                  <BiText
                    text={analysis.hook_line}
                    className="space-y-1 font-display text-lg leading-relaxed text-text-primary"
                  />
                </section>
              )}

              {ad && (
                <div className="overflow-hidden rounded-md border border-border">
                  <AdCreative ad={ad} />
                </div>
              )}

              <dl className="space-y-4">
                {FIELDS.map(([key, label]) =>
                  analysis[key] ? (
                    <div key={key}>
                      <dt className="label">{label}</dt>
                      <BiText
                        text={analysis[key]}
                        as="dd"
                        className="space-y-1 text-sm leading-relaxed text-text-primary/90"
                      />
                    </div>
                  ) : null,
                )}
              </dl>

              <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
                <p className="font-mono text-[11px] leading-relaxed text-text-secondary">
                  {/* Count what reached the model, not what was offered. */}
                  {analysis.images_analysed > 0
                    ? `read ${formatCount(analysis.images_analysed)} of ${formatCount(
                        analysis.creatives_available || analysis.images_analysed,
                      )} creative(s)`
                    : "text only — no creative could be fetched"}
                  {result?.cached ? " · from cache, nothing was spent" : " · fresh analysis"}
                  {analysis.model ? ` · ${analysis.model}` : ""}
                </p>
                <button
                  type="button"
                  onClick={onRefresh}
                  className="btn-ghost text-xs"
                  title="Runs the analysis again and pays for it"
                >
                  Re-analyse
                </button>
              </footer>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
