const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const dateFormatter = new Intl.DateTimeFormat("en-IN", {
  day: "2-digit",
  month: "short",
  year: "numeric",
});

const dateTimeFormatter = new Intl.DateTimeFormat("en-IN", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatINR(value) {
  if (value === null || value === undefined || value === "") {
    return inrFormatter.format(0);
  }
  const num = Number(value);
  if (Number.isNaN(num)) {
    return inrFormatter.format(0);
  }
  return inrFormatter.format(num);
}

export function formatDate(value) {
  if (!value) return "-";
  const parsed =
    typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)
      ? new Date(`${value}T00:00:00`)
      : new Date(value);
  if (Number.isNaN(parsed.getTime())) return String(value);
  return dateFormatter.format(parsed);
}

export function formatDateTime(value) {
  if (!value) return "-";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return String(value);
  return dateTimeFormatter.format(parsed);
}

export function extractApiError(err, fallback = "An unexpected error occurred") {
  const data = err?.response?.data;
  const fieldErrors = {};

  if (!data) {
    return {
      message: err?.message || fallback,
      errorCode: "NETWORK_ERROR",
      fieldErrors,
    };
  }

  let message = data.message || fallback;
  const errorCode = data.error_code || "API_ERROR";

  if (Array.isArray(data.detail)) {
    const msgs = [];
    for (const item of data.detail) {
      const loc = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : null;
      if (loc && typeof loc === "string") {
        fieldErrors[loc] = item.msg;
      }
      if (item.msg) {
        msgs.push(loc ? `${loc}: ${item.msg}` : item.msg);
      }
    }
    if (msgs.length > 0) {
      message = msgs.join("; ");
    }
  } else if (typeof data.detail === "string" && !data.message) {
    message = data.detail;
  }

  if (data.errors && typeof data.errors === "object") {
    for (const [k, v] of Object.entries(data.errors)) {
      fieldErrors[k] = Array.isArray(v) ? v.join(", ") : String(v);
    }
  }

  return { message, errorCode, fieldErrors };
}
