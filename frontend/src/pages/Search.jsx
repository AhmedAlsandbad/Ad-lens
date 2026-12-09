import { useRef, useState } from "react";
import AdCard from "../components/AdCard";
import AnalysisDrawer from "../components/AnalysisDrawer";
import EmptyState from "../components/EmptyState";
import SearchControls, { costOf } from "../components/SearchControls";
import SearchProgress from "../components/SearchProgress";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { formatCost, formatCount, formatTotal } from "../lib/format";

const DEFAULT_FORM = {
  q: "",
  country: "EG",
  format: "all",
  // The Ad Library's own default. Matching it keeps our counts in agreement
  // with what the user sees in their own browser.
  status: "active",
  sort: "relevance",
  limit: 50,
};

export default function Search() {
  const toast = useToast();
  const [form, setForm] = useState(DEFAULT_FORM);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [savedIds, setSavedIds] = useState(() => new Set());
  const [drawerAd, setDrawerAd] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [analysing, setAnalysing] = useState(false);
  const [analysisError, setAnalysisError] = useState(null);

  async function saveAd(ad) {
    try {
      await api.saveAd(ad.id, form.q ? [form.q.trim().toLowerCase()] : []);
      setSavedIds((current) => new Set(current).add(ad.id));
      toast("Saved to the swipe file", "success");
    } catch (err) {
      if (err.status === 409) {
        setSavedIds((current) => new Set(current).add(ad.id));
        toast("Already in the swipe file", "info");
        return;
      }
      toast(err.message, "error");
    }
  }

  // The ad whose analysis the drawer is waiting for. Analyses take seconds;
  // without this, opening ad A then ad B lets A's late reply land under B.
  const analysisFor = useRef(null);

  async function runAnalysis(ad, refresh = false) {
    const switching = analysisFor.current !== ad.id;
    analysisFor.current = ad.id;
    setDrawerAd(ad);
    setAnalysing(true);
    setAnalysisError(null);
    if (refresh || switching) setAnalysis(null);
    try {
      const data = await api.analyzeAd(ad.id, refresh);
      if (analysisFor.current !== ad.id) return;
      setAnalysis(data);
    } catch (err) {
      if (analysisFor.current !== ad.id) return;
      setAnalysisError(err.message);
      toast(err.message, "error");
    } finally {
      if (analysisFor.current === ad.id) setAnalysing(false);
    }
  }

  // There is deliberately no useEffect running a search on mount. Every search
  // is a paid scrape, and an effect here would spend money on every page load
  // and on every hot reload during development.
  async function runSearch(overrides = {}) {
    const params = { ...form, ...overrides };
    setForm(params);
    setLoading(true);
    setError(null);
    try {
      const data = await api.searchAds(params);
      setResult(data);
      if (data.ads.length === 0) {
        toast("No ads came back. Try a broader keyword, or set status to All ads.", "info");
      }
    } catch (err) {
      setError(err.message);
      toast(err.message, "error");
    } finally {
      setLoading(false);
    }
  }

  const total = result ? formatTotal(result.total_available, result.total_capped) : null;

  return (
    <div className="space-y-6">
      <SearchControls
        value={form}
        onChange={setForm}
        onSubmit={() => runSearch()}
        loading={loading}
      />

      {error && (
        <div className="card border-danger/40 p-4 text-sm text-danger" role="alert">
          {error}
        </div>
      )}

      {loading && <SearchProgress depth={form.limit} />}

      {!loading && !result && <EmptyState onStarter={(starter) => runSearch(starter)} />}

      {!loading && result && (
        <>
          <div className="flex flex-col gap-2 border-b border-border pb-4 sm:flex-row sm:items-baseline sm:justify-between">
            <p className="text-sm text-text-primary">
              Showing <span className="font-mono tnum">{formatCount(result.ads.length)}</span>
              {total && (
                <>
                  {" of "}
                  <span className="font-mono tnum">{total}</span> in the Ad Library
                </>
              )}
              {result.query && (
                <span dir="auto" className="text-text-secondary">
                  {" "}
                  for “{result.query}”
                </span>
              )}
            </p>
            <p className="font-mono text-[11px] text-text-secondary">
              {result.source === "apify"
                ? `scraped ${formatCount(result.limit)} · cost ≈ ${formatCost(
                    result.estimated_cost_usd ?? costOf(result.limit),
                  )}`
                : "offline sample · nothing was spent"}
            </p>
          </div>

          {result.note && (
            <p className="rounded-md border border-amber/30 bg-amber/5 p-3 text-xs leading-relaxed text-amber">
              {result.note}
            </p>
          )}

          {result.ads.length === 0 ? (
            <div className="card p-8 text-center">
              <p className="font-display text-lg text-text-primary">Nothing matched.</p>
              <p className="mt-2 text-sm text-text-secondary">
                The Ad Library has no ads for that keyword in this country with this status.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {result.ads.map((ad) => (
                <AdCard
                  key={ad.id}
                  ad={ad}
                  onAnalyze={(target) => runAnalysis(target)}
                  onSave={saveAd}
                  saved={savedIds.has(ad.id)}
                  busy={analysing && drawerAd?.id === ad.id}
                />
              ))}
            </div>
          )}
        </>
      )}

      <AnalysisDrawer
        open={Boolean(drawerAd)}
        ad={drawerAd}
        result={analysis}
        loading={analysing}
        error={analysisError}
        onClose={() => {
          analysisFor.current = null;
          setDrawerAd(null);
          setAnalysis(null);
          setAnalysing(false);
          setAnalysisError(null);
        }}
        onRefresh={() => drawerAd && runAnalysis(drawerAd, true)}
      />
    </div>
  );
}
