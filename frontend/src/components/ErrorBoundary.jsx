import { Component } from "react";

/**
 * One bad render must not leave a black page with no explanation.
 * Errors are shown with the message, not swallowed into a generic apology.
 */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("Ad Lens crashed:", error, info);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    return (
      <div className="mx-auto max-w-2xl p-6">
        <div className="card border-danger/40 p-6">
          <h1 className="font-display text-xl text-text-primary">This screen stopped working.</h1>
          <p className="mt-2 text-sm leading-relaxed text-text-secondary">
            Nothing was lost — saved ads, analyses and your brand voice all live in the database.
          </p>
          <pre className="mt-4 overflow-x-auto rounded border border-border bg-bg p-3 font-mono text-xs text-danger">
            {String(error?.message || error)}
          </pre>
          <div className="mt-5 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => this.setState({ error: null })}
              className="btn-ghost text-xs"
            >
              Try again
            </button>
            <button
              type="button"
              onClick={() => window.location.assign("/")}
              className="btn-primary text-xs"
            >
              Back to search
            </button>
          </div>
        </div>
      </div>
    );
  }
}
