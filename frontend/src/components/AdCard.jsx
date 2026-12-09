import { memo, useState } from "react";
import AdCreative from "./AdCreative";
import BiText from "./BiText";
import LongevityBadge from "./LongevityBadge";
import { formatCompact, formatDate, hostOf } from "../lib/format";

const PLATFORM_LABEL = {
  FACEBOOK: "FB",
  INSTAGRAM: "IG",
  AUDIENCE_NETWORK: "AN",
  MESSENGER: "MSG",
  THREADS: "TH",
};

// Memoised: a search can render hundreds of cards, and without this every
// save, drawer toggle or analysis state change re-rendered all of them.
// Keep the props stable (useCallback handlers, boolean flags) or it is moot.
function AdCard({ ad, onAnalyze, onSave, saved = false, busy = false, animate = true }) {
  const [expanded, setExpanded] = useState(false);
  const body = ad.body || "";
  const isLong = body.length > 280;
  const shown = expanded || !isLong ? body : `${body.slice(0, 280)}…`;

  return (
    <article className={`card flex flex-col overflow-hidden${animate ? " animate-fade-in" : ""}`}>
      <header className="flex items-start gap-3 p-4">
        {ad.page_profile_picture ? (
          <img
            src={ad.page_profile_picture}
            alt=""
            className="h-9 w-9 shrink-0 rounded-full border border-border object-cover"
            loading="lazy"
          />
        ) : (
          <div className="h-9 w-9 shrink-0 rounded-full border border-border bg-black/40" />
        )}

        <div className="min-w-0 flex-1">
          <BiText
            text={ad.page_name}
            className="truncate text-sm font-medium text-text-primary"
            as="h3"
          />
          <p className="mt-0.5 font-mono text-[11px] text-text-secondary">
            {ad.page_likes ? `${formatCompact(ad.page_likes)} likes · ` : ""}
            {ad.countries?.join(", ") || "—"}
          </p>
        </div>

        <LongevityBadge days={ad.days_running} className="shrink-0" />
      </header>

      {body && (
        <div className="px-4 pb-3">
          <BiText
            text={shown}
            className="space-y-1 text-sm leading-relaxed text-text-primary/90"
          />
          {isLong && (
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              className="mt-1.5 font-mono text-[11px] text-green hover:underline"
            >
              {expanded ? "show less" : "show more"}
            </button>
          )}
        </div>
      )}

      <AdCreative ad={ad} />

      <div className="flex flex-wrap items-center gap-2 px-4 pt-3">
        {ad.cta_text && <span className="chip text-text-primary/80">{ad.cta_text}</span>}
        {hostOf(ad.link_url) && (
          <a
            href={ad.link_url}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="chip max-w-full truncate hover:text-text-primary"
          >
            {hostOf(ad.link_url)}
          </a>
        )}
        {(ad.platforms || []).map((platform) => (
          <span key={platform} className="chip">
            {PLATFORM_LABEL[platform] || platform.slice(0, 3)}
          </span>
        ))}
        {ad.is_active === false && <span className="chip text-danger/80">stopped</span>}
      </div>

      <div className="mt-auto flex items-center gap-2 p-4 pt-3">
        {onAnalyze && (
          <button
            type="button"
            onClick={() => onAnalyze(ad)}
            disabled={busy}
            className="btn-primary flex-1 text-xs"
          >
            {busy ? "Analysing…" : "Analyse"}
          </button>
        )}
        {onSave && (
          <button
            type="button"
            onClick={() => onSave(ad)}
            disabled={saved}
            className="btn-ghost text-xs"
          >
            {saved ? "Saved" : "Save"}
          </button>
        )}
        <a
          href={ad.snapshot_url}
          target="_blank"
          rel="noopener noreferrer"
          className="btn-ghost text-xs"
          title={`Started ${formatDate(ad.start_date)} — open in Meta's Ad Library`}
        >
          ↗
        </a>
      </div>
    </article>
  );
}

export default memo(AdCard);
