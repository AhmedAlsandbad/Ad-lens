import { NavLink, Outlet, useLocation } from "react-router-dom";
import ErrorBoundary from "./ErrorBoundary";
import SpendCard from "./SpendCard";

const NAV = [
  { to: "/", label: "Search", end: true },
  { to: "/swipe", label: "Swipe file" },
  { to: "/brand", label: "Brand DNA" },
  { to: "/generate", label: "Generate" },
];

export default function Layout() {
  // Remount the boundary on navigation so a crash on one screen does not
  // keep the next one from rendering.
  const { pathname } = useLocation();

  return (
    <div className="flex min-h-full flex-col">
      <header className="no-print sticky top-0 z-30 border-b border-border bg-bg/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <NavLink to="/" className="flex items-baseline gap-2">
            <span className="font-display text-xl text-text-primary">Ad Lens</span>
            <span className="hidden font-mono text-[11px] text-text-secondary sm:inline">
              longevity as a performance proxy
            </span>
          </NavLink>

          <SpendCard refreshKey={pathname} />

          <nav className="-mx-1 flex gap-1 overflow-x-auto">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `whitespace-nowrap rounded-md px-3 py-1.5 text-sm transition-colors ${
                    isActive
                      ? "bg-green/10 text-green"
                      : "text-text-secondary hover:text-text-primary"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        <ErrorBoundary key={pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>

      <footer className="no-print border-t border-border">
        <div className="mx-auto max-w-7xl px-4 py-5 sm:px-6">
          <p className="font-mono text-[11px] leading-relaxed text-text-secondary">
            Reads Meta&apos;s public Ad Library. Spend and revenue are not public and are never
            estimated here. Creative belongs to the advertisers who ran it.
          </p>
        </div>
      </footer>
    </div>
  );
}
