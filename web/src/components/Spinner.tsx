export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span className="spinner" role="progressbar" aria-label={label}>
      <span className="sr-only">{label}</span>
    </span>
  );
}

export function PageLoading() {
  return (
    <div className="loading">
      <Spinner />
    </div>
  );
}
