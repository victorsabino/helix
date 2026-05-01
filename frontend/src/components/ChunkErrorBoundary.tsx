import { Component, type ReactNode } from 'react';

type Props = { children: ReactNode };
type State = { error: Error | null };

// Catches failures from React.lazy dynamic imports (most commonly after a
// deploy invalidates old chunk hashes and a stale tab tries to load a chunk
// that no longer exists). Without this, a chunk-load rejection tears down the
// entire React tree to a blank page. With it, the user sees a clear reload
// prompt and the app recovers on refresh.
export class ChunkErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error) {
    // eslint-disable-next-line no-console
    console.error('ChunkErrorBoundary caught:', error);
  }

  private isChunkLoadError(err: Error): boolean {
    const msg = (err.message || '').toLowerCase();
    const name = err.name || '';
    return (
      name === 'ChunkLoadError' ||
      msg.includes('failed to fetch dynamically imported module') ||
      msg.includes('loading chunk') ||
      msg.includes('importing a module script failed')
    );
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    const isChunk = this.isChunkLoadError(error);
    return (
      <div
        className="flex h-full w-full items-center justify-center p-6"
        role="alert"
      >
        <div className="max-w-md space-y-4 text-center">
          <h2 className="text-lg font-semibold text-gray-900">
            {isChunk ? 'Update available' : 'Something went wrong'}
          </h2>
          <p className="text-sm text-gray-600">
            {isChunk
              ? 'A newer version of the app is available. Reload to continue.'
              : error.message || 'An unexpected error occurred.'}
          </p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="rounded-md bg-blue-500 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600"
          >
            Reload page
          </button>
        </div>
      </div>
    );
  }
}
