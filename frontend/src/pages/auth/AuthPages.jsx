import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { apiClient } from "../../api/client";
import FormField from "../../components/FormField";
import { defaultRouteForRole, useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { extractApiError } from "../../utils/formatters";

function AuthCard({ title, subtitle, children, footer }) {
  return (
    <div className="container py-5">
      <div className="row justify-content-center">
        <div className="col-12 col-sm-10 col-md-7 col-lg-5">
          <div className="card pgc-stat-card shadow-sm">
            <div className="card-body p-4">
              <div className="mb-4 text-center">
                <h1 className="h4 fw-bold mb-1">PG Connect</h1>
                <h2 className="h5 text-dark mb-1">{title}</h2>
                {subtitle ? <p className="text-muted small mb-0">{subtitle}</p> : null}
              </div>
              {children}
            </div>
            {footer ? <div className="card-footer bg-white text-center py-3 small">{footer}</div> : null}
          </div>
          <div className="text-center mt-3 small text-muted d-flex justify-content-center gap-3">
            <Link to="/privacy" className="text-decoration-none text-secondary">
              Privacy Policy
            </Link>
            <Link to="/terms" className="text-decoration-none text-secondary">
              Terms and Conditions
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { user, role, login } = useAuth();
  const { showSuccess } = useToast();
  const navigate = useNavigate();

  const [form, setForm] = useState({ email: "", password: "" });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});

  if (user) {
    return <Navigate to={defaultRouteForRole(role)} replace />;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setSubmitting(true);
    try {
      const loggedInUser = await login({ email: form.email.trim(), password: form.password });
      showSuccess(`Welcome back, ${loggedInUser.full_name}`);
      navigate(defaultRouteForRole(loggedInUser.role), { replace: true });
    } catch (err) {
      const parsed = extractApiError(err, "Invalid email or password");
      setError(parsed.message);
      setFieldErrors(parsed.fieldErrors);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard
      title="Sign In"
      subtitle="Enter your PG Connect credentials"
      footer={
        <div className="d-flex flex-column gap-1">
          <span>
            New to PG Connect?{" "}
            <Link to="/register?role=tenant">Create Tenant Account</Link> or{" "}
            <Link to="/register?role=owner">Register PG Business</Link>
          </span>
          <span>
            Invited by your PG owner? <Link to="/activate-tenant">Activate Invited Account</Link>
          </span>
        </div>
      }
    >
      {error ? (
        <div className="alert alert-danger py-2 small" role="alert">
          {error}
        </div>
      ) : null}

      <form onSubmit={handleSubmit} noValidate>
        <FormField
          name="email"
          label="Email Address"
          type="email"
          required
          value={form.email}
          error={fieldErrors.email}
          placeholder="you@example.com"
          onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
        />
        <FormField
          name="password"
          label="Password"
          type="password"
          required
          value={form.password}
          error={fieldErrors.password}
          onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
        />
        <div className="d-flex justify-content-end mb-3">
          <Link to="/forgot-password" className="small">
            Forgot password?
          </Link>
        </div>
        <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
          {submitting ? "Signing in..." : "Sign In"}
        </button>
      </form>
    </AuthCard>
  );
}

export function RegisterTenantForm() {
  const { registerTenant } = useAuth();
  const { showSuccess } = useToast();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone: "",
    password: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setSubmitting(true);
    try {
      const user = await registerTenant({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim() || null,
        password: form.password,
      });
      showSuccess(`Welcome, ${user.full_name}`);
      navigate(defaultRouteForRole(user.role), { replace: true });
    } catch (err) {
      const parsed = extractApiError(err, "Registration failed");
      setError(parsed.message);
      setFieldErrors(parsed.fieldErrors);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      {error ? (
        <div className="alert alert-danger py-2 small" role="alert">
          {error}
        </div>
      ) : null}

      <form onSubmit={handleSubmit} noValidate>
        <FormField
          name="full_name"
          label="Full Name"
          required
          value={form.full_name}
          error={fieldErrors.full_name}
          onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))}
        />
        <FormField
          name="email"
          label="Email Address"
          type="email"
          required
          value={form.email}
          error={fieldErrors.email}
          onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
        />
        <FormField
          name="phone"
          label="Phone Number (optional)"
          value={form.phone}
          error={fieldErrors.phone}
          onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
        />
        <FormField
          name="password"
          label="Password"
          type="password"
          required
          value={form.password}
          error={fieldErrors.password}
          helpText="Minimum 8 characters"
          onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
        />
        <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
          {submitting ? "Creating account..." : "Create Tenant Account"}
        </button>
      </form>
    </>
  );
}

export function RegisterPage() {
  const [params, setParams] = useSearchParams();
  const { user, role } = useAuth();
  const initialMode = params.get("role") === "owner" ? "owner" : "tenant";
  const [mode, setMode] = useState(initialMode);

  if (user) {
    return <Navigate to={defaultRouteForRole(role)} replace />;
  }

  function switchMode(nextMode) {
    setMode(nextMode);
    setParams({ role: nextMode }, { replace: true });
  }

  if (mode === "owner") {
    return <RegisterOwnerPage onSwitchToTenant={() => switchMode("tenant")} />;
  }

  return (
    <AuthCard
      title="Create Tenant Account"
      subtitle="Sign up with email and password to access your tenant portal"
      footer={
        <span>
          Already have an account? <Link to="/login">Sign In</Link>
        </span>
      }
    >
      <div className="btn-group w-100 mb-3" role="group" aria-label="Account type">
        <button
          type="button"
          className="btn btn-primary btn-sm"
          aria-pressed="true"
          onClick={() => switchMode("tenant")}
        >
          Tenant Account
        </button>
        <button
          type="button"
          className="btn btn-outline-secondary btn-sm"
          aria-pressed="false"
          onClick={() => switchMode("owner")}
        >
          PG Owner Business
        </button>
      </div>
      <RegisterTenantForm />
    </AuthCard>
  );
}

export function RegisterOwnerPage({ onSwitchToTenant = null } = {}) {
  const { registerOwner } = useAuth();
  const { showSuccess } = useToast();

  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone: "",
    password: "",
    business_name: "",
    city: "",
    state: "",
    pincode: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [registered, setRegistered] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setSubmitting(true);
    try {
      const data = await registerOwner({
        ...form,
        email: form.email.trim(),
        phone: form.phone.trim() || null,
        city: form.city.trim() || null,
        state: form.state.trim() || null,
        pincode: form.pincode.trim() || null,
      });
      setRegistered(data);
      showSuccess("Registration submitted");
    } catch (err) {
      const parsed = extractApiError(err, "Registration failed");
      setError(parsed.message);
      setFieldErrors(parsed.fieldErrors);
    } finally {
      setSubmitting(false);
    }
  }

  if (registered) {
    return (
      <AuthCard title="Registration Received" subtitle="Account approval status">
        <div className="alert alert-success">
          Your owner account for <strong>{form.business_name}</strong> was registered with status{" "}
          <strong>{registered.approval_status}</strong>. Once approved by Super Admin, you can sign in.
        </div>
        <Link to="/login" className="btn btn-primary w-100">
          Back to Sign In
        </Link>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="PG Owner Registration"
      subtitle="Create your PG business account"
      footer={
        <span>
          Already have an account? <Link to="/login">Sign In</Link>
        </span>
      }
    >
      {onSwitchToTenant ? (
        <div className="btn-group w-100 mb-3" role="group" aria-label="Account type">
          <button
            type="button"
            className="btn btn-outline-secondary btn-sm"
            aria-pressed="false"
            onClick={onSwitchToTenant}
          >
            Tenant Account
          </button>
          <button type="button" className="btn btn-primary btn-sm" aria-pressed="true">
            PG Owner Business
          </button>
        </div>
      ) : null}
      {error ? (
        <div className="alert alert-danger py-2 small" role="alert">
          {error}
        </div>
      ) : null}

      <form onSubmit={handleSubmit}>
        <FormField
          name="full_name"
          label="Full Name"
          required
          value={form.full_name}
          error={fieldErrors.full_name}
          onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))}
        />
        <FormField
          name="email"
          label="Email"
          type="email"
          required
          value={form.email}
          error={fieldErrors.email}
          onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
        />
        <FormField
          name="phone"
          label="Phone"
          value={form.phone}
          error={fieldErrors.phone}
          onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
        />
        <FormField
          name="password"
          label="Password"
          type="password"
          required
          value={form.password}
          error={fieldErrors.password}
          helpText="Minimum 8 characters"
          onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
        />
        <FormField
          name="business_name"
          label="PG Business Name"
          required
          value={form.business_name}
          error={fieldErrors.business_name}
          onChange={(e) => setForm((f) => ({ ...f, business_name: e.target.value }))}
        />
        <div className="row">
          <div className="col-md-6">
            <FormField
              name="city"
              label="City"
              value={form.city}
              error={fieldErrors.city}
              onChange={(e) => setForm((f) => ({ ...f, city: e.target.value }))}
            />
          </div>
          <div className="col-md-6">
            <FormField
              name="state"
              label="State"
              value={form.state}
              error={fieldErrors.state}
              onChange={(e) => setForm((f) => ({ ...f, state: e.target.value }))}
            />
          </div>
        </div>
        <FormField
          name="pincode"
          label="Pincode"
          value={form.pincode}
          error={fieldErrors.pincode}
          onChange={(e) => setForm((f) => ({ ...f, pincode: e.target.value }))}
        />
        <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
          {submitting ? "Submitting..." : "Register PG Account"}
        </button>
      </form>
    </AuthCard>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [doneMsg, setDoneMsg] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await apiClient.post("/auth/forgot-password", { email: email.trim() });
      setDoneMsg(
        "If an account matches that email, password reset instructions have been generated."
      );
    } catch (err) {
      setError(extractApiError(err).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard
      title="Forgot Password"
      subtitle="Request a password reset token"
      footer={<Link to="/login">Back to Sign In</Link>}
    >
      {doneMsg ? <div className="alert alert-info small">{doneMsg}</div> : null}
      {error ? <div className="alert alert-danger small">{error}</div> : null}
      <form onSubmit={handleSubmit}>
        <FormField
          name="email"
          label="Email"
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
          {submitting ? "Sending..." : "Send Reset Request"}
        </button>
      </form>
      <div className="mt-3 text-center small">
        Have a token? <Link to="/reset-password">Reset Password</Link>
      </div>
    </AuthCard>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { showSuccess } = useToast();
  const [token, setToken] = useState(params.get("token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await apiClient.post("/auth/reset-password", { token: token.trim(), new_password: newPassword });
      showSuccess("Password updated. Please sign in.");
      navigate("/login", { replace: true });
    } catch (err) {
      setError(extractApiError(err).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard
      title="Reset Password"
      subtitle="Enter your reset token and new password"
      footer={<Link to="/login">Back to Sign In</Link>}
    >
      {error ? <div className="alert alert-danger small">{error}</div> : null}
      <form onSubmit={handleSubmit}>
        <FormField
          name="token"
          label="Reset Token"
          required
          value={token}
          onChange={(e) => setToken(e.target.value)}
        />
        <FormField
          name="new_password"
          label="New Password"
          type="password"
          required
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
        />
        <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
          {submitting ? "Updating..." : "Reset Password"}
        </button>
      </form>
    </AuthCard>
  );
}

export function ActivateTenantPage() {
  const [params] = useSearchParams();
  const { activateTenant } = useAuth();
  const { showSuccess } = useToast();
  const navigate = useNavigate();

  const tokenFromUrl = params.get("token") || "";
  const emailFromUrl = params.get("email") || "";
  const [form, setForm] = useState({
    token: tokenFromUrl,
    email: emailFromUrl,
    full_name: "",
    password: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setSubmitting(true);
    try {
      const user = await activateTenant({
        token: form.token.trim(),
        email: form.email.trim() || undefined,
        full_name: form.full_name.trim() || undefined,
        password: form.password,
      });
      showSuccess("Tenant account activated!");
      navigate(defaultRouteForRole(user.role), { replace: true });
    } catch (err) {
      const parsed = extractApiError(err, "Activation failed");
      setError(parsed.message);
      setFieldErrors(parsed.fieldErrors);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard
      title="Activate Tenant Account"
      subtitle={
        tokenFromUrl
          ? "Set a password for your invited PG Connect account"
          : "Use the invitation link or token provided by your PG owner"
      }
      footer={
        <div className="d-flex flex-column gap-1">
          <Link to="/login">Back to Sign In</Link>
          <Link to="/register?role=tenant">New tenant without an owner invite? Create Account</Link>
        </div>
      }
    >
      {error ? <div className="alert alert-danger small">{error}</div> : null}
      {tokenFromUrl ? (
        <div className="alert alert-light border small mb-3">
          Invitation verified{emailFromUrl ? ` for ${emailFromUrl}` : ""}. Choose a password below
          to finish activating your account.
        </div>
      ) : null}
      <form onSubmit={handleSubmit}>
        {!tokenFromUrl ? (
          <FormField
            name="token"
            label="Invitation Token"
            required
            value={form.token}
            error={fieldErrors.token}
            onChange={(e) => setForm((f) => ({ ...f, token: e.target.value }))}
          />
        ) : null}
        {!emailFromUrl ? (
          <FormField
            name="email"
            label="Email (optional if encoded)"
            type="email"
            value={form.email}
            error={fieldErrors.email}
            onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
          />
        ) : null}
        <FormField
          name="full_name"
          label="Full Name (optional)"
          value={form.full_name}
          error={fieldErrors.full_name}
          onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))}
        />
        <FormField
          name="password"
          label="Choose Password"
          type="password"
          required
          value={form.password}
          error={fieldErrors.password}
          helpText="Minimum 8 characters"
          onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
        />
        <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
          {submitting ? "Activating..." : "Activate Account"}
        </button>
      </form>
    </AuthCard>
  );
}

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const tokenFromUrl = searchParams.get("token") || "";
  const [token, setToken] = useState(tokenFromUrl);
  const [status, setStatus] = useState(tokenFromUrl ? "verifying" : "idle");
  const [message, setMessage] = useState("");
  const [resendEmail, setResendEmail] = useState("");
  const [resending, setResending] = useState(false);
  const { showSuccess, showError } = useToast();

  useEffect(() => {
    if (!tokenFromUrl) return;
    let active = true;
    (async () => {
      setStatus("verifying");
      setMessage("");
      try {
        await apiClient.post("/auth/verify-email", { token: tokenFromUrl });
        if (!active) return;
        setStatus("verified");
        setMessage("Your email address has been verified.");
      } catch (err) {
        if (!active) return;
        const parsed = extractApiError(err);
        setStatus("error");
        setMessage(parsed.message || "Verification link is invalid or expired.");
      }
    })();
    return () => {
      active = false;
    };
  }, [tokenFromUrl]);

  const handleManualVerify = async (e) => {
    e.preventDefault();
    if (!token.trim()) return;
    setStatus("verifying");
    setMessage("");
    try {
      await apiClient.post("/auth/verify-email", { token: token.trim() });
      setStatus("verified");
      setMessage("Your email address has been verified.");
    } catch (err) {
      const parsed = extractApiError(err);
      setStatus("error");
      setMessage(parsed.message || "Verification token is invalid or expired.");
    }
  };

  const handleResend = async (e) => {
    e.preventDefault();
    if (!resendEmail.trim()) return;
    setResending(true);
    try {
      await apiClient.post("/auth/resend-verification", { email: resendEmail.trim() });
      showSuccess("If an unverified account matches that email, a fresh link has been sent.");
    } catch (err) {
      showError(extractApiError(err).message);
    } finally {
      setResending(false);
    }
  };

  return (
    <AuthCard
      title="Email Verification"
      subtitle="Confirm your email address to keep account recovery enabled."
      footer={<Link to="/login">Back to Sign In</Link>}
    >
      {status === "verifying" ? (
        <div className="alert alert-light border small">Verifying your email link...</div>
      ) : null}
      {status === "verified" ? (
        <div className="alert alert-success small">
          {message}{" "}
          <Link to="/login" className="fw-semibold">
            Sign in to continue
          </Link>
        </div>
      ) : null}
      {status === "error" ? <div className="alert alert-danger small">{message}</div> : null}

      {status !== "verified" ? (
        <>
          <form onSubmit={handleManualVerify} className="mb-3">
            <FormField
              name="token"
              label="Verification Token"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
            <button type="submit" className="btn btn-primary w-100" disabled={status === "verifying"}>
              {status === "verifying" ? "Verifying..." : "Verify Email"}
            </button>
          </form>
          <hr className="my-3" />
          <form onSubmit={handleResend}>
            <FormField
              name="resendEmail"
              label="Need a fresh verification email?"
              type="email"
              value={resendEmail}
              placeholder="name@example.com"
              onChange={(e) => setResendEmail(e.target.value)}
            />
            <button type="submit" className="btn btn-outline-secondary w-100" disabled={resending}>
              {resending ? "Sending..." : "Resend Verification Link"}
            </button>
          </form>
        </>
      ) : null}
    </AuthCard>
  );
}
