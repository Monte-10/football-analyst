import { Component, type ReactNode } from "react";
import { ErrorBox } from "./ui";

/** One broken widget must not blank the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: unknown }> {
  state = { error: null as unknown };

  static getDerivedStateFromError(error: unknown) {
    return { error };
  }

  render() {
    return this.state.error ? <ErrorBox error={this.state.error} /> : this.props.children;
  }
}
