import React from "react";

type State = { error: Error | null };

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State { return { error }; }

  componentDidCatch(error: Error, info: React.ErrorInfo) { console.error("ResQWave render error", error, info); }

  render() {
    if (this.state.error) {
      return <div className="app"><div className="error" role="alert"><h2>ResQWave could not render</h2><p>{this.state.error.message}</p><button type="button" onClick={() => { this.setState({ error: null }); window.location.reload(); }}>Reload dashboard</button><details><summary>Technical detail</summary><pre>{this.state.error.stack}</pre></details></div></div>;
    }
    return this.props.children;
  }
}
