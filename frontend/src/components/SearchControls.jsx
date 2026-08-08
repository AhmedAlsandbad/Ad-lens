import { formatCost } from "../lib/format";

export const COUNTRIES = [
  { code: "EG", name: "Egypt" },
  { code: "SA", name: "Saudi Arabia" },
  { code: "AE", name: "United Arab Emirates" },
  { code: "KW", name: "Kuwait" },
  { code: "QA", name: "Qatar" },
  { code: "BH", name: "Bahrain" },
  { code: "OM", name: "Oman" },
  { code: "JO", name: "Jordan" },
  { code: "MA", name: "Morocco" },
  { code: "IQ", name: "Iraq" },
  { code: "GB", name: "United Kingdom" },
  { code: "US", name: "United States" },
];

export const DEPTHS = [50, 100, 250, 500, 1000];

// Roughly $0.75 per 1,000 ads scraped.
export const costOf = (depth) => depth * 0.00075;

export default function SearchControls({ value, onChange, onSubmit, loading }) {
  const set = (patch) => onChange({ ...value, ...patch });

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
      className="card p-4 sm:p-5"
    >
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="flex-1">
          <label className="label" htmlFor="query">
            Keyword
          </label>
          <input
            id="query"
            dir="auto"
            className="field"
            placeholder="perfume · عطور · skincare · abaya"
            value={value.q}
            onChange={(event) => set({ q: event.target.value })}
          />
        </div>

        <div className="sm:w-52">
          <label className="label" htmlFor="country">
            Country
          </label>
          <select
            id="country"
            className="field"
            value={value.country}
            onChange={(event) => set({ country: event.target.value })}
          >
            {COUNTRIES.map((country) => (
              <option key={country.code} value={country.code}>
                {country.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div>
          <label className="label" htmlFor="status">
            Status
          </label>
          <select
            id="status"
            className="field"
            value={value.status}
            onChange={(event) => set({ status: event.target.value })}
          >
            {/* Active first, because that is what the Ad Library itself shows
                by default. Matching it is what makes our counts agree with
                what you see in your own browser. */}
            <option value="active">Active only</option>
            <option value="all">All ads</option>
            <option value="inactive">Stopped only</option>
          </select>
        </div>

        <div>
          <label className="label" htmlFor="format">
            Format
          </label>
          <select
            id="format"
            className="field"
            value={value.format}
            onChange={(event) => set({ format: event.target.value })}
          >
            <option value="all">All formats</option>
            <option value="video">Video</option>
            <option value="image">Image</option>
          </select>
        </div>

        <div>
          <label className="label" htmlFor="sort">
            Sort
          </label>
          <select
            id="sort"
            className="field"
            value={value.sort}
            onChange={(event) => set({ sort: event.target.value })}
          >
            <option value="relevance">Relevance</option>
            <option value="longevity">Longest running</option>
            <option value="recent">Newest</option>
          </select>
        </div>

        <div>
          <label className="label" htmlFor="limit">
            Depth
          </label>
          <select
            id="limit"
            className="field"
            value={value.limit}
            onChange={(event) => set({ limit: Number(event.target.value) })}
          >
            {DEPTHS.map((depth) => (
              <option key={depth} value={depth}>
                {depth} ads · ≈{formatCost(costOf(depth))}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="font-mono text-[11px] leading-relaxed text-text-secondary">
          Each search scrapes the live Ad Library and costs about{" "}
          <span className="text-text-primary">{formatCost(costOf(value.limit))}</span> at this depth.
          Nothing is spent until you press Search.
        </p>
        <button type="submit" disabled={loading} className="btn-primary sm:w-40">
          {loading ? "Scraping…" : "Search"}
        </button>
      </div>
    </form>
  );
}
