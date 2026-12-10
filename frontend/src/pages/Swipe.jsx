import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import AnalysisDrawer from "../components/AnalysisDrawer";
import SavedAdCard from "../components/SavedAdCard";
import { useToast } from "../components/Toast";
import { api } from "../lib/api";
import { formatCount } from "../lib/format";

export default function Swipe() {
  const toast = useToast();
  const [ads, setAds] = useState([]);
  const [tags, setTags] = useState([]);
  const [activeTag, setActiveTag] = useState(null);
  const [sort, setSort] = useState("saved");
  const [loading, setLoading] = useState(true);

  const [drawerAd, setDrawerAd] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [analysing, setAnalysing] = useState(false);
  const [analysisError, setAnalysisError] = useState(null);

  // Reading the swipe file is a local database query — free, unlike a search,
  // so loading it on mount costs nothing.
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [list, tagList] = await Promise.all([
        api.swipe({ tag: activeTag, sort }),
        api.swipeTags(),
      ]);
      setAds(list.ads);
      setTags(tagList.tags);
    } catch (err) {
      toast(err.message, "error");
    } finally {
      setLoading(false);
    }
  }, [activeTag, sort, toast]);

  useEffect(() => {
    load();
  }, [load]);

  // The ad whose analysis the drawer is waiting for. Analyses take seconds;
  // without this, opening ad A then ad B lets A's late reply land under B.
  const analysisFor = useRef(null);

  async function openAnalysis(ad, refresh = false) {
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
    } finally {
      if (analysisFor.current === ad.id) setAnalysing(false);
    }
  }

  async function mutate(action, successMessage) {
    try {
      await action();
      if (successMessage) toast(successMessage, "success");
      await load();
    } catch (err) {
      toast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-display text-2xl text-text-primary">Swipe file</h1>
          <p className="mt-1 font-mono text-[11px] text-text-secondary">
            {formatCount(ads.length)} saved
            {activeTag ? ` · filtered by “${activeTag}”` : ""}
          </p>
        </div>

        <label className="sm:w-52">
          <span className="label">Sort</span>
          <select
            className="field"
            value={sort}
            onChange={(event) => setSort(event.target.value)}
          >
            <option value="saved">Recently saved</option>
            <option value="longevity">Longest running</option>
            <option value="recent">Newest ad</option>
          </select>
        </label>
      </header>

      {tags.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveTag(null)}
            className={`chip ${activeTag === null ? "border-green/40 text-green" : ""}`}
          >
            all
          </button>
          {tags.map(({ tag, count }) => (
            <button
              key={tag}
              type="button"
              onClick={() => setActiveTag(activeTag === tag ? null : tag)}
              className={`chip ${activeTag === tag ? "border-green/40 text-green" : ""}`}
            >
              <span dir="auto">{tag}</span>
              <span className="opacity-60">{count}</span>
            </button>
          ))}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="skeleton h-80 w-full" />
          ))}
        </div>
      ) : ads.length === 0 ? (
        <div className="card p-8 text-center">
          <p className="font-display text-lg text-text-primary">Nothing saved yet.</p>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-text-secondary">
            Save an ad from a search and it lands here with its analysis attached. Creative URLs
            are signed by Meta and expire, so older saves may lose their images — the copy, the
            tags and the analysis stay.
          </p>
          <Link to="/" className="btn-primary mt-5 inline-flex">
            Go to search
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {ads.map((saved) => (
            <SavedAdCard
              key={saved.id}
              saved={saved}
              onOpenAnalysis={openAnalysis}
              onTags={(next) => mutate(() => api.setTags(saved.id, next))}
              onNotes={(notes) => mutate(() => api.setNotes(saved.id, notes))}
              onDelete={() => mutate(() => api.deleteSaved(saved.id), "Removed from the swipe file")}
            />
          ))}
        </div>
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
        onRefresh={() => drawerAd && openAnalysis(drawerAd, true)}
      />
    </div>
  );
}
