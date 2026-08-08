import { useEffect, useRef, useState } from "react";
import BiText from "../components/BiText";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { formatCount } from "../lib/format";

const EMPTY = {
  brand_name: "",
  website_url: "",
  instagram_url: "",
  tiktok_url: "",
  document_text: "",
};

const VOICE_FIELDS = [
  ["tone", "Tone"],
  ["language_pattern", "Language pattern"],
  ["sentence_style", "Sentence style"],
  ["cta_style", "CTA style"],
  ["audience_language", "Audience language"],
  ["what_to_avoid", "What to avoid"],
  ["summary", "The voice in three sentences"],
];

function SourceRow({ source }) {
  const tone = source.blocked ? "text-amber" : source.ok ? "text-green" : "text-text-secondary";
  return (
    <li className="flex flex-col gap-1 border-b border-border py-2 last:border-0">
      <div className="flex items-center justify-between gap-3">
        <span className="font-mono text-xs text-text-primary">{source.source}</span>
        <span className={`font-mono text-[11px] ${tone}`}>
          {source.blocked ? "blocked" : source.ok ? `${formatCount(source.chars)} chars` : "empty"}
        </span>
      </div>
      {source.note && <p className="text-xs leading-relaxed text-text-secondary">{source.note}</p>}
    </li>
  );
}

export default function Brand() {
  const toast = useToast();
  const fileInput = useRef(null);
  const [form, setForm] = useState(EMPTY);
  const [voice, setVoice] = useState(null);
  const [colors, setColors] = useState([]);
  const [sources, setSources] = useState([]);
  const [building, setBuilding] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .brand()
      .then(({ brand }) => {
        if (!brand) return;
        setForm({
          brand_name: brand.brand_name || "",
          website_url: brand.website_url || "",
          instagram_url: brand.instagram_url || "",
          tiktok_url: brand.tiktok_url || "",
          document_text: brand.document_text || "",
        });
        setVoice(brand.extracted_voice || null);
        setColors(brand.extracted_colors || []);
      })
      .catch((err) => toast(err.message, "error"));
  }, [toast]);

  const set = (patch) => setForm((current) => ({ ...current, ...patch }));

  async function onUpload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const result = await api.extractDocument(file);
      if (!result.text) {
        toast(result.note || "Nothing could be read from that file.", "error");
        return;
      }
      set({ document_text: [form.document_text, result.text].filter(Boolean).join("\n\n") });
      toast(`Read ${formatCount(result.chars)} characters from ${file.name}`, "success");
    } catch (err) {
      toast(err.message, "error");
    } finally {
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function build() {
    setBuilding(true);
    setSources([]);
    try {
      const result = await api.buildBrand(form);
      setVoice(result.brand.extracted_voice);
      setColors(result.brand.extracted_colors || []);
      setSources(result.sources || []);
      const blocked = (result.sources || []).filter((s) => s.blocked).length;
      toast(
        blocked
          ? `Built from ${result.sources.length - blocked} of ${result.sources.length} sources — ${blocked} refused.`
          : "Brand voice captured.",
        blocked ? "info" : "success",
      );
    } catch (err) {
      toast(err.message, "error");
    } finally {
      setBuilding(false);
    }
  }

  async function save() {
    setSaving(true);
    try {
      await api.saveBrand({ ...form, extracted_voice: voice, extracted_colors: colors });
      toast("Saved", "success");
    } catch (err) {
      toast(err.message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-2xl text-text-primary">Brand DNA</h1>
        <p className="mt-1 max-w-2xl text-sm leading-relaxed text-text-secondary">
          Give the tool your own materials and it works out how you write, so generated copy
          sounds like you rather than like an ad. Every input is optional — a site that blocks
          automated readers is a gap in the evidence, not a dead end.
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card space-y-4 p-5">
          <h2 className="label">Sources</h2>

          <div>
            <label className="label" htmlFor="brand_name">
              Brand name
            </label>
            <input
              id="brand_name"
              dir="auto"
              className="field"
              value={form.brand_name}
              onChange={(event) => set({ brand_name: event.target.value })}
              placeholder="Nour Parfums · بيوتي بلانيت"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="website_url">
                Website
              </label>
              <input
                id="website_url"
                className="field"
                value={form.website_url}
                onChange={(event) => set({ website_url: event.target.value })}
                placeholder="nourparfums.com"
              />
            </div>
            <div>
              <label className="label" htmlFor="instagram_url">
                Instagram
              </label>
              <input
                id="instagram_url"
                className="field"
                value={form.instagram_url}
                onChange={(event) => set({ instagram_url: event.target.value })}
                placeholder="instagram.com/yourbrand"
              />
              <p className="mt-1 font-mono text-[10px] leading-relaxed text-text-secondary">
                Instagram blocks readers routinely — expect this one to refuse.
              </p>
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between gap-3">
              <label className="label" htmlFor="document_text">
                Your own copy
              </label>
              <button
                type="button"
                onClick={() => fileInput.current?.click()}
                className="mb-1.5 font-mono text-[11px] text-green hover:underline"
              >
                upload PDF / DOCX / TXT
              </button>
              <input
                ref={fileInput}
                type="file"
                accept=".pdf,.docx,.txt,.md,.csv"
                onChange={onUpload}
                className="hidden"
              />
            </div>
            <textarea
              id="document_text"
              dir="auto"
              rows={8}
              className="field resize-y"
              value={form.document_text}
              onChange={(event) => set({ document_text: event.target.value })}
              placeholder="Paste product pages, captions, emails — anything you wrote yourself."
            />
          </div>

          <button type="button" onClick={build} disabled={building} className="btn-primary w-full">
            {building ? "Reading your material…" : "Build brand voice"}
          </button>

          {sources.length > 0 && (
            <div>
              <h3 className="label mt-2">What was readable</h3>
              <ul className="mt-1">
                {sources.map((source) => (
                  <SourceRow key={source.source} source={source} />
                ))}
              </ul>
            </div>
          )}
        </section>

        <section className="card space-y-4 p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="label">Voice profile</h2>
            {voice && (
              <button type="button" onClick={save} disabled={saving} className="btn-ghost text-xs">
                {saving ? "Saving…" : "Save edits"}
              </button>
            )}
          </div>

          {!voice ? (
            <p className="text-sm leading-relaxed text-text-secondary">
              Nothing captured yet. The profile the model writes is a draft — every field below
              is editable, and your edit wins.
            </p>
          ) : (
            <div className="space-y-4">
              {typeof voice.formality === "number" && (
                <div className="flex items-baseline gap-3">
                  <span className="font-mono text-2xl tabular-nums text-green">
                    {voice.formality}
                  </span>
                  <span className="font-mono text-xs text-text-secondary">
                    / 10 formality — 1 is street-casual, 10 is corporate
                  </span>
                </div>
              )}

              {colors.length > 0 && (
                <div>
                  <h3 className="label">Colours found on the site</h3>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {colors.map((colour) => (
                      <span key={colour} className="chip">
                        <span
                          className="inline-block h-3 w-3 rounded-full border border-white/20"
                          style={{ background: colour }}
                        />
                        {colour}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {Array.isArray(voice.recurring_phrases) && voice.recurring_phrases.length > 0 && (
                <div>
                  <h3 className="label">Phrases you reuse</h3>
                  <ul className="mt-2 space-y-1.5">
                    {voice.recurring_phrases.map((phrase) => (
                      <li key={phrase} className="rounded border border-border bg-bg px-3 py-2">
                        <BiText text={phrase} className="text-sm text-text-primary" />
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {VOICE_FIELDS.map(([key, label]) =>
                voice[key] === undefined ? null : (
                  <div key={key}>
                    <label className="label" htmlFor={`voice-${key}`}>
                      {label}
                    </label>
                    <textarea
                      id={`voice-${key}`}
                      dir="auto"
                      rows={key === "summary" ? 4 : 2}
                      className="field resize-y text-sm"
                      value={voice[key] || ""}
                      onChange={(event) =>
                        setVoice((current) => ({ ...current, [key]: event.target.value }))
                      }
                    />
                  </div>
                ),
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
