export default function SkeletonCard({ lines = 3, showImage = false }) {
  return (
    <div className="card pgc-card h-100" aria-busy="true" aria-label="Loading content">
      {showImage ? <div className="pgc-skeleton" style={{ height: "180px", borderRadius: "8px 8px 0 0" }} /> : null}
      <div className="card-body">
        <div className="pgc-skeleton mb-3" style={{ height: "20px", width: "65%" }} />
        {Array.from({ length: lines }).map((_, idx) => (
          <div
            key={idx}
            className="pgc-skeleton mb-2"
            style={{ height: "14px", width: idx === lines - 1 ? "45%" : "90%" }}
          />
        ))}
      </div>
    </div>
  );
}
