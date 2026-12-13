export default function FormField({
  id,
  name,
  label,
  type = "text",
  value,
  onChange,
  error = null,
  required = false,
  placeholder = "",
  helpText = "",
  disabled = false,
  options = null,
  rows = 3,
  min,
  max,
  step,
  className = "mb-3",
}) {
  const fieldId = id || `field-${name}`;
  const errorId = `${fieldId}-error`;
  const controlClass = `${type === "select" ? "form-select" : "form-control"}${
    error ? " is-invalid" : ""
  }`;

  return (
    <div className={className}>
      {label ? (
        <label htmlFor={fieldId} className="form-label fw-medium">
          {label}
          {required ? <span className="text-danger ms-1">*</span> : null}
        </label>
      ) : null}

      {type === "select" ? (
        <select
          id={fieldId}
          name={name}
          className={controlClass}
          value={value ?? ""}
          onChange={onChange}
          required={required}
          disabled={disabled}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
        >
          {(options || []).map((opt) => (
            <option key={String(opt.value)} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      ) : type === "textarea" ? (
        <textarea
          id={fieldId}
          name={name}
          className={controlClass}
          value={value ?? ""}
          onChange={onChange}
          required={required}
          placeholder={placeholder}
          disabled={disabled}
          rows={rows}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
        />
      ) : (
        <input
          id={fieldId}
          name={name}
          type={type}
          className={controlClass}
          value={value ?? ""}
          onChange={onChange}
          required={required}
          placeholder={placeholder}
          disabled={disabled}
          min={min}
          max={max}
          step={step}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
        />
      )}

      {helpText && !error ? <div className="form-text">{helpText}</div> : null}
      {error ? (
        <div id={errorId} className="invalid-feedback d-block">
          {error}
        </div>
      ) : null}
    </div>
  );
}
