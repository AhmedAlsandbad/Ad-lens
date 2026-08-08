import { useEffect, useState } from "react";

/**
 * A scrape of 50 ads takes about 15 seconds, and 1,000 takes minutes. A bare
 * skeleton for that long reads as a hang, so the elapsed seconds and the
 * expected duration are both on screen.
 */
export default function SearchProgress({ depth }) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 250);
    return () => clearInterval(timer);
  }, []);

  const expected = Math.max(15, Math.round((depth / 50) * 15));
  const progress = Math.min(96, (elapsed / expected) * 100);

  return (
    <div className="card p-5">
      <div className="flex items-baseline justify-between gap-4">
        <p className="text-sm text-text-primary">
          Reading the Ad Library for {depth} ads…
        </p>
        <p className="font-mono text-sm tabular-nums text-green">
          {elapsed}s<span className="text-text-secondary"> / ~{expected}s</span>
        </p>
      </div>

      <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-border">
        <div
          className="h-full bg-green transition-[width] duration-300 ease-out"
          style={{ width: `${progress}%` }}
        />
      </div>

      <p className="mt-3 font-mono text-[11px] text-text-secondary">
        The scraper opens the public Ad Library page and reads it. Roughly 15 seconds per 50 ads.
      </p>

      <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, index) => (
          <div key={index} className="space-y-3">
            <div className="skeleton h-9 w-full" />
            <div className="skeleton aspect-square w-full" />
            <div className="skeleton h-8 w-2/3" />
          </div>
        ))}
      </div>
    </div>
  );
}
