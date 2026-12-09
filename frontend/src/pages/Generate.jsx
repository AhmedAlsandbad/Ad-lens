import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import BiText from "../components/BiText";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { formatDate } from "../lib/format";

const PLATFORMS = [
  ["instagram", "Instagram"],
  ["tiktok", "TikTok"],
  ["both", "Both"],
];

const DURATIONS = [15, 20, 30, 45, 60];

export default function Generate() {
  const toast = useToast();
  const [platform, setPlatform] = useState("both");
  const [topic, setTopic] = useState("");
  const [duration, setDuration] = useState(30);
  const [sourceAdId, setSourceAdId] = useState("");

  const [savedAds, setSavedAds] = useState([]);
  const [brandReady, setBrandReady] = useState(null);

  const [hooks, setHooks] = useState(null);
  const [script, setScript] = useState(null);
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(null);

  useEffect(() => {
    api
      .brand()
      .then(({ brand }) => setBrandReady(Boolean(brand?.extracted_voice)))
      .catch(() => setBrandReady(false));
    // The seed picker needs four fields, not each ad's creative and analysis.
    api
      .swipe({ fields: "summary" })
      .then((data) => setSavedAds(data.ads))
      .catch(() => setSavedAds([]));
    refreshHistory();
  }, []);

  function refreshHistory() {
    api
      .listScripts()
      .then((data) => setHistory(data.scripts))
      .catch(() => setHistory([]));
  }

  async function makeHooks() {
    setBusy("hooks");
    try {
      setHooks(await api.generateHooks({ platform, topic, source_ad_id: sourceAdId || undefined }));
    } catch (err) {
      toast(err.message, "error");
    } finally {
      setBusy(null);
    }
  }

  async function makeScript(hook = "") {
    setBusy("script");
    try {
      const result = await api.generateScript({
        platform,
        topic,
        duration,
        hook,
        source_ad_id: sourceAdId || undefined,
      });
      setScript(result);
      refreshHistory();
      if (!result.brand_voice_used) {
        toast("No brand voice saved yet — this is written in a neutral voice.", "info");
      }
    } catch (err) {
      toast(err.message, "error");
    } finally {
      setBusy(null);
    }
  }

  async function openScript(id) {
    try {
      setScript(await api.getScript(id));
    } catch (err) {
      toast(err.message, "error");
    }
  }

  const body = script?.script;

  return (
    <div className="space-y-6">
      <header className="no-print">
        <h1 className="font-display text-2xl text-text-primary">Generate</h1>
        <p className="mt-1 max-w-2xl text-sm leading-relaxed text-text-secondary">
          Hooks and scripts written in your saved voice, optionally seeded by a competitor ad
          you have analysed. The platform toggle changes the writing style only — nothing is
          read from TikTok.
        </p>
        {brandReady === false && (
          <p className="mt-3 rounded-md border border-amber/30 bg-amber/5 p-3 text-xs leading-relaxed text-amber">
            No brand voice captured yet, so this will write in a neutral direct-response voice.{" "}
            <Link to="/brand" className="underline">
              Capture your voice first
            </Link>{" "}
            and the output will sound like you.
          </p>
        )}
      </header>

      <section className="card no-print space-y-4 p-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <span className="label">Platform</span>
            <div className="flex gap-2">
              {PLATFORMS.map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setPlatform(value)}
                  className={`btn flex-1 border text-xs ${
                    platform === value
                      ? "border-green/50 bg-green/10 text-green"
                      : "border-border text-text-secondary hover:text-text-primary"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="label" htmlFor="duration">
              Script length
            </label>
            <select
              id="duration"
              className="field"
              value={duration}
              onChange={(event) => setDuration(Number(event.target.value))}
            >
              {DURATIONS.map((seconds) => (
                <option key={seconds} value={seconds}>
                  {seconds} seconds
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="label" htmlFor="topic">
            What is this ad about?
          </label>
          <input
            id="topic"
            dir="auto"
            className="field"
            value={topic}
            onChange={(event) => setTopic(event.target.value)}
            placeholder="The oud collection · خصم رمضان · a new serum"
          />
        </div>

        <div>
          <label className="label" htmlFor="seed">
            Seed from a saved ad (optional)
          </label>
          <select
            id="seed"
            className="field"
            value={sourceAdId}
            onChange={(event) => setSourceAdId(event.target.value)}
          >
            <option value="">No seed — write from the brand voice alone</option>
            {savedAds.map((saved) => (
              <option key={saved.id} value={saved.meta_ad_id}>
                {saved.page_name} · {saved.days_running ?? "?"} days
              </option>
            ))}
          </select>
          <p className="mt-1 font-mono text-[10px] text-text-secondary">
            Structure is borrowed; wording, claims and offers never are.
          </p>
        </div>

        <div className="flex flex-col gap-2 sm:flex-row">
          <button
            type="button"
            onClick={makeHooks}
            disabled={busy !== null}
            className="btn-ghost flex-1"
          >
            {busy === "hooks" ? "Writing hooks…" : "Write hooks"}
          </button>
          <button
            type="button"
            onClick={() => makeScript()}
            disabled={busy !== null}
            className="btn-primary flex-1"
          >
            {busy === "script" ? "Writing script…" : "Write a full script"}
          </button>
        </div>
      </section>

      {hooks?.hooks?.length > 0 && (
        <section className="card no-print p-5">
          <h2 className="label">Hooks</h2>
          <ul className="mt-3 space-y-3">
            {hooks.hooks.map((hook, index) => (
              <li key={`${hook.line}-${index}`} className="rounded-md border border-border bg-bg p-4">
                <BiText
                  text={hook.line}
                  className="space-y-1 font-display text-lg leading-relaxed text-text-primary"
                />
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  {hook.angle && <span className="chip">{hook.angle}</span>}
                  <button
                    type="button"
                    onClick={() => makeScript(hook.line)}
                    disabled={busy !== null}
                    className="font-mono text-[11px] text-green hover:underline"
                  >
                    write the script from this →
                  </button>
                </div>
                {hook.why && (
                  <BiText
                    text={hook.why}
                    className="mt-2 space-y-1 text-xs leading-relaxed text-text-secondary"
                  />
                )}
              </li>
            ))}
          </ul>
          {hooks.notes && (
            <p className="mt-3 text-xs leading-relaxed text-text-secondary">{hooks.notes}</p>
          )}
        </section>
      )}

      {body && (
        <section className="card print-surface p-5 sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <BiText
                text={body.title || script.title}
                as="h2"
                className="font-display text-xl text-text-primary"
              />
              <p className="mt-1 font-mono text-[11px] text-text-secondary">
                {script.platform} · {body.duration_seconds || duration}s ·{" "}
                {script.brand_voice_used === false ? "neutral voice" : "your brand voice"}
              </p>
            </div>
            {/* The browser already shapes and right-aligns Arabic correctly, so
                print-to-PDF is the export path — no font embedding, no bidi work. */}
            <button
              type="button"
              onClick={() => window.print()}
              className="btn-ghost no-print text-xs"
            >
              Print / save as PDF
            </button>
          </div>

          {body.hook && (
            <div className="print-block mt-5 rounded-md border border-green/25 bg-green/5 p-4">
              <h3 className="label">Hook</h3>
              <BiText
                text={body.hook}
                className="mt-1 space-y-1 font-display text-lg leading-relaxed text-text-primary"
              />
            </div>
          )}

          <div className="mt-5 space-y-3">
            {(body.scenes || []).map((scene, index) => (
              <div
                key={`${scene.timecode}-${index}`}
                className="print-block grid gap-3 rounded-md border border-border p-4 sm:grid-cols-[7rem_1fr]"
              >
                <span className="font-mono text-xs text-green">{scene.timecode}</span>
                <div className="space-y-2">
                  {scene.voiceover && (
                    <BiText
                      text={scene.voiceover}
                      className="space-y-1 text-sm leading-relaxed text-text-primary"
                    />
                  )}
                  {scene.visual && (
                    <BiText
                      text={`🎬 ${scene.visual}`}
                      className="space-y-1 text-xs leading-relaxed text-text-secondary"
                    />
                  )}
                  {scene.on_screen_text && (
                    <BiText
                      text={scene.on_screen_text}
                      className="inline-block rounded bg-white/5 px-2 py-1 text-xs text-text-primary"
                    />
                  )}
                </div>
              </div>
            ))}
          </div>

          {body.cta && (
            <div className="print-block mt-5">
              <h3 className="label">Call to action</h3>
              <BiText text={body.cta} className="space-y-1 text-sm text-text-primary" />
            </div>
          )}

          {body.caption && (
            <div className="print-block mt-5">
              <h3 className="label">Caption</h3>
              <BiText
                text={body.caption}
                className="space-y-1 text-sm leading-relaxed text-text-primary"
              />
              {body.hashtags?.length > 0 && (
                <p dir="auto" className="mt-2 font-mono text-xs text-text-secondary">
                  {body.hashtags.map((tag) => `#${tag}`).join("  ")}
                </p>
              )}
            </div>
          )}
        </section>
      )}

      {history.length > 0 && (
        <section className="card no-print p-5">
          <h2 className="label">Earlier scripts</h2>
          <ul className="mt-3 divide-y divide-border">
            {history.map((entry) => (
              <li key={entry.id}>
                <button
                  type="button"
                  onClick={() => openScript(entry.id)}
                  className="flex w-full items-center justify-between gap-4 py-2.5 text-start
                    hover:text-green"
                >
                  <BiText text={entry.title} className="truncate text-sm" />
                  <span className="shrink-0 font-mono text-[11px] text-text-secondary">
                    {entry.platform} · {formatDate(entry.created_at)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
