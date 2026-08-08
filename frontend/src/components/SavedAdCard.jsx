import { useState } from "react";
import AdCreative from "./AdCreative";
import BiText from "./BiText";
import LongevityBadge from "./LongevityBadge";
import { formatDate, hostOf } from "../lib/format";

export function toAdShape(saved) {
  const creative = saved.creative || {};
  return {
    id: saved.meta_ad_id,
    page_name: saved.page_name,
    body: saved.body,
    days_running: saved.days_running,
    start_date: saved.start_date,
    countries: saved.countries,
    snapshot_url: saved.snapshot_url,
    image_urls: creative.image_urls || [],
    video_url: creative.video_url,
    video_preview_image: creative.video_preview_image,
    display_format: creative.display_format,
    cta_text: creative.cta_text,
    link_url: creative.link_url,
    page_likes: creative.page_likes,
    page_profile_picture: creative.page_profile_picture,
    platforms: creative.platforms || [],
  };
}

export default function SavedAdCard({ saved, onTags, onNotes, onDelete, onOpenAnalysis }) {
  const [tagDraft, setTagDraft] = useState("");
  const [notes, setNotes] = useState(saved.notes || "");
  const [notesDirty, setNotesDirty] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const ad = toAdShape(saved);

  function addTag(event) {
    event.preventDefault();
    const next = tagDraft.trim().toLowerCase();
    if (!next || saved.tags.includes(next)) {
      setTagDraft("");
      return;
    }
    onTags([...saved.tags, next]);
    setTagDraft("");
  }

  return (
    <article className="card flex flex-col overflow-hidden animate-fade-in">
      <header className="flex items-start gap-3 p-4">
        <div className="min-w-0 flex-1">
          <BiText
            text={saved.page_name}
            as="h3"
            className="truncate text-sm font-medium text-text-primary"
          />
          <p className="mt-0.5 font-mono text-[11px] text-text-secondary">
            saved {formatDate(saved.created_at)}
            {saved.countries?.length ? ` · ${saved.countries.join(", ")}` : ""}
          </p>
        </div>
        <LongevityBadge days={saved.days_running} className="shrink-0" />
      </header>

      {saved.body && (
        <div className="px-4 pb-3">
          <BiText
            text={saved.body.length > 240 ? `${saved.body.slice(0, 240)}…` : saved.body}
            className="space-y-1 text-sm leading-relaxed text-text-primary/90"
          />
        </div>
      )}

      <AdCreative ad={ad} />

      <div className="space-y-4 p-4">
        <div>
          <h4 className="label">Tags</h4>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {saved.tags.map((tag) => (
              <span key={tag} className="chip text-text-primary/80">
                <span dir="auto">{tag}</span>
                <button
                  type="button"
                  onClick={() => onTags(saved.tags.filter((t) => t !== tag))}
                  className="ms-0.5 text-text-secondary hover:text-danger"
                  aria-label={`Remove tag ${tag}`}
                >
                  ×
                </button>
              </span>
            ))}
            <form onSubmit={addTag} className="inline-flex">
              <input
                value={tagDraft}
                dir="auto"
                onChange={(event) => setTagDraft(event.target.value)}
                placeholder="+ tag"
                className="w-24 rounded-full border border-border bg-bg px-2.5 py-1 font-mono
                  text-[11px] text-text-primary placeholder:text-text-secondary
                  focus:border-green/50"
              />
            </form>
          </div>
        </div>

        <div>
          <h4 className="label">Notes</h4>
          <textarea
            dir="auto"
            rows={2}
            value={notes}
            onChange={(event) => {
              setNotes(event.target.value);
              setNotesDirty(true);
            }}
            onBlur={() => {
              if (notesDirty) {
                onNotes(notes);
                setNotesDirty(false);
              }
            }}
            placeholder="Why you kept this one…"
            className="field mt-1 resize-y text-sm"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {saved.ai_analysis ? (
            <button
              type="button"
              onClick={() => onOpenAnalysis(ad)}
              className="btn-primary flex-1 text-xs"
            >
              View analysis
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onOpenAnalysis(ad)}
              className="btn-ghost flex-1 text-xs"
            >
              Analyse
            </button>
          )}

          {hostOf(saved.snapshot_url) && (
            <a
              href={saved.snapshot_url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-ghost text-xs"
              title="Open in Meta's Ad Library"
            >
              ↗
            </a>
          )}

          {confirming ? (
            <span className="flex items-center gap-1.5">
              <button type="button" onClick={onDelete} className="btn-danger text-xs">
                Delete
              </button>
              <button
                type="button"
                onClick={() => setConfirming(false)}
                className="btn-ghost text-xs"
              >
                Keep
              </button>
            </span>
          ) : (
            <button
              type="button"
              onClick={() => setConfirming(true)}
              className="btn-ghost text-xs"
              aria-label="Remove from swipe file"
            >
              Remove
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
