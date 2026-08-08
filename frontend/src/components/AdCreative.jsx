import { useState } from "react";

/**
 * The creative. Image, or video with a play affordance.
 *
 * CDN URLs are used exactly as they arrived — they carry signature
 * parameters, and editing any of them turns the image into a 403. They also
 * expire, so a broken creative is expected on an older saved ad and is shown
 * as a plain note rather than a broken-image icon.
 */
export default function AdCreative({ ad, className = "" }) {
  const [failed, setFailed] = useState(false);
  const [playing, setPlaying] = useState(false);

  const poster = ad.video_preview_image || ad.image_urls?.[0] || null;
  const isVideo = Boolean(ad.video_url) || ad.display_format === "VIDEO";

  if (!poster && !ad.video_url) {
    return (
      <div
        className={`flex aspect-square items-center justify-center border-y border-border
          bg-black/40 ${className}`}
      >
        <span className="font-mono text-xs text-text-secondary">no creative</span>
      </div>
    );
  }

  if (isVideo && playing && ad.video_url) {
    return (
      <video
        className={`w-full bg-black ${className}`}
        src={ad.video_url}
        poster={poster || undefined}
        controls
        autoPlay
        playsInline
        onError={() => setPlaying(false)}
      />
    );
  }

  return (
    <div className={`relative border-y border-border bg-black/40 ${className}`}>
      {failed || !poster ? (
        <div className="flex aspect-square items-center justify-center px-6 text-center">
          <span className="font-mono text-xs leading-relaxed text-text-secondary">
            creative expired
            <br />
            <span className="opacity-60">Meta&apos;s signed URLs don&apos;t last</span>
          </span>
        </div>
      ) : (
        <img
          src={poster}
          alt=""
          loading="lazy"
          className="w-full object-cover"
          onError={() => setFailed(true)}
        />
      )}

      {isVideo && (
        <button
          type="button"
          onClick={() => (ad.video_url ? setPlaying(true) : window.open(ad.snapshot_url, "_blank"))}
          className="absolute inset-0 flex items-center justify-center bg-black/20
            transition-colors hover:bg-black/40"
          aria-label={ad.video_url ? "Play video" : "Open the video in the Ad Library"}
        >
          <span
            className="flex h-14 w-14 items-center justify-center rounded-full border
              border-white/30 bg-black/60 backdrop-blur-sm"
          >
            <svg viewBox="0 0 24 24" className="ms-1 h-6 w-6 fill-white" aria-hidden="true">
              <path d="M8 5v14l11-7z" />
            </svg>
          </span>
        </button>
      )}

      {isVideo && (
        <span
          className="absolute left-2 top-2 rounded bg-black/70 px-1.5 py-0.5 font-mono text-[10px]
            uppercase tracking-wider text-white/80"
        >
          video
        </span>
      )}
    </div>
  );
}
