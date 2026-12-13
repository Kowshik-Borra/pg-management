import { useState } from "react";
import { apiClient, unwrapData } from "../api/client";
import { extractApiError } from "../utils/formatters";
import FormField from "./FormField";

export default function EnquiryForm({
  slug,
  propertyName,
  defaultMoveInDate = "",
  sharingOptions = [],
}) {
  const today = new Date().toISOString().slice(0, 10);
  const [form, setForm] = useState({
    visitor_name: "",
    visitor_phone: "",
    visitor_email: "",
    preferred_move_in_date: defaultMoveInDate || today,
    preferred_room_type: "",
    message: "",
    website: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitted, setSubmitted] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setSubmitting(true);
    try {
      const res = await apiClient.post(`/public/properties/${slug}/enquiries`, {
        visitor_name: form.visitor_name.trim(),
        visitor_phone: form.visitor_phone.trim(),
        visitor_email: form.visitor_email.trim() || null,
        preferred_move_in_date: form.preferred_move_in_date,
        preferred_room_type: form.preferred_room_type || null,
        message: form.message.trim() || null,
        website: form.website || null,
      });
      setSubmitted(unwrapData(res));
    } catch (err) {
      const parsed = extractApiError(err, "Unable to submit enquiry");
      setError(parsed.message);
      setFieldErrors(parsed.fieldErrors);
    } finally {
      setSubmitting(false);
    }
  }

  if (submitted) {
    return (
      <div className="border rounded p-3 bg-light" role="status">
        <h3 className="h6 fw-bold text-success mb-2">Enquiry Received</h3>
        <p className="small text-secondary mb-2">
          Your request for <strong>{submitted.property_name || propertyName}</strong> has been sent
          to the PG owner.
        </p>
        <p className="small text-muted mb-3">
          Submitting an enquiry does not automatically reserve a bed. The owner will contact you
          and confirm bed availability before creating a reservation.
        </p>
        <button
          type="button"
          className="btn btn-outline-primary btn-sm w-100"
          onClick={() => {
            setSubmitted(null);
            setForm((f) => ({ ...f, message: "" }));
          }}
        >
          Send Another Enquiry
        </button>
      </div>
    );
  }

  const roomOptions = [
    { value: "", label: "Any Sharing Preference" },
    ...(sharingOptions.length > 0
      ? sharingOptions.map((s) => ({ value: s.room_type, label: s.room_type }))
      : [
          { value: "SINGLE", label: "SINGLE" },
          { value: "DOUBLE", label: "DOUBLE" },
          { value: "TRIPLE", label: "TRIPLE" },
          { value: "SHARED", label: "SHARED" },
        ]),
  ];

  return (
    <form onSubmit={handleSubmit} noValidate aria-label="Booking enquiry form">
      <h3 className="h6 fw-bold mb-3">Request Booking Enquiry</h3>
      {error ? (
        <div className="alert alert-danger py-2 small" role="alert">
          {error}
        </div>
      ) : null}

      <input
        type="text"
        name="website"
        value={form.website}
        onChange={(e) => setForm((f) => ({ ...f, website: e.target.value }))}
        tabIndex={-1}
        autoComplete="off"
        className="visually-hidden"
        aria-hidden="true"
      />

      <FormField
        name="visitor_name"
        label="Your Name"
        required
        value={form.visitor_name}
        error={fieldErrors.visitor_name}
        onChange={(e) => setForm((f) => ({ ...f, visitor_name: e.target.value }))}
      />
      <FormField
        name="visitor_phone"
        label="Phone Number"
        required
        value={form.visitor_phone}
        error={fieldErrors.visitor_phone}
        onChange={(e) => setForm((f) => ({ ...f, visitor_phone: e.target.value }))}
      />
      <FormField
        name="visitor_email"
        label="Email (optional)"
        type="email"
        value={form.visitor_email}
        error={fieldErrors.visitor_email}
        onChange={(e) => setForm((f) => ({ ...f, visitor_email: e.target.value }))}
      />
      <FormField
        name="preferred_move_in_date"
        label="Preferred Move-in Date"
        type="date"
        required
        min={today}
        value={form.preferred_move_in_date}
        error={fieldErrors.preferred_move_in_date}
        onChange={(e) => setForm((f) => ({ ...f, preferred_move_in_date: e.target.value }))}
      />
      <FormField
        name="preferred_room_type"
        label="Preferred Room Type"
        type="select"
        value={form.preferred_room_type}
        error={fieldErrors.preferred_room_type}
        options={roomOptions}
        onChange={(e) => setForm((f) => ({ ...f, preferred_room_type: e.target.value }))}
      />
      <FormField
        name="message"
        label="Questions or Notes (optional)"
        type="textarea"
        rows={2}
        value={form.message}
        error={fieldErrors.message}
        onChange={(e) => setForm((f) => ({ ...f, message: e.target.value }))}
      />

      <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
        {submitting ? "Sending Enquiry..." : "Submit Booking Enquiry"}
      </button>
      <div className="form-text mt-2">
        No online payment required. An enquiry is a contact request, not a confirmed reservation.
      </div>
    </form>
  );
}
