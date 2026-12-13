import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiClient, unwrapData } from "../../api/client";
import EnquiryForm from "../../components/EnquiryForm";
import LoadingSpinner from "../../components/LoadingSpinner";
import PublicLayout from "../../components/PublicLayout";
import { extractApiError } from "../../utils/formatters";

export default function PublicEnquiryPage() {
  const { slug } = useParams();
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!slug) return;
    let active = true;
    setLoading(true);
    apiClient
      .get(`/public/properties/${slug}`)
      .then((res) => {
        if (active) setDetail(unwrapData(res));
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Property listing not found").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  return (
    <PublicLayout>
      <div className="container py-4" style={{ maxWidth: "680px" }}>
        <div className="mb-3 small">
          <Link to={`/pgs/${slug}`} className="text-decoration-none text-secondary">
            Back to Property Details
          </Link>
        </div>

        {loading ? (
          <LoadingSpinner label="Loading property..." />
        ) : error || !detail ? (
          <div className="alert alert-danger">{error || "Listing unavailable"}</div>
        ) : (
          <div className="card pgc-card p-4">
            <h1 className="h4 fw-bold mb-1">Enquire About {detail.name}</h1>
            <p className="text-secondary small mb-4">
              {[detail.locality, detail.city].filter(Boolean).join(", ")} ({detail.available_beds} of{" "}
              {detail.total_beds} beds available)
            </p>
            <EnquiryForm
              slug={detail.slug}
              propertyName={detail.name}
              sharingOptions={detail.sharing_options}
            />
          </div>
        )}
      </div>
    </PublicLayout>
  );
}
