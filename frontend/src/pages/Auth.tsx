import { useEffect, useState } from "react";
import {
  Link,
  Navigate,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { api, post } from "../lib/api";
import type { AuthResponse } from "../lib/types";
import { Brand, Button, ErrorState, Loading, useToast } from "../components/UI";
import { useAuth } from "../contexts/AuthContext";
export const loginSchema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});
export const registerSchema = z
  .object({
    name: z.string().min(2, "Enter your full name."),
    email: z.email("Enter a valid email address."),
    password: z
      .string()
      .min(12, "Use at least 12 characters.")
      .max(128, "Use no more than 128 characters."),
    account_type: z.enum(["individual", "organization", "customer", "agent"]),
    organization_name: z.string().optional(),
  })
  .refine(
    (d) => d.account_type !== "organization" || !!d.organization_name?.trim(),
    { message: "Enter your organization name.", path: ["organization_name"] },
  );
export function destination(data: AuthResponse) {
  if (data.memberships.some((m) => !["customer", "agent"].includes(m.role)))
    return "/workspace";
  if (data.user.is_platform_admin) return "/admin";
  if (
    data.memberships.some((m) => ["customer", "agent"].includes(m.role)) ||
    ["customer", "agent"].includes(data.user.account_type || "")
  )
    return "/portal";
  return "/workspace/new";
}
export function AuthPage({
  mode,
}: {
  mode: "login" | "register" | "forgot" | "reset" | "verify" | "invitation";
}) {
  return (
    <div className="auth-layout">
      <aside className="auth-story">
        <Brand light />
        <div>
          <span className="eyebrow">MAKE ROOM FOR BETTER WORK</span>
          <h1>
            Your people.
            <br />
            Your customers.
            <br />
            Your next chapter.
          </h1>
          <p>Bring it all together in one connected workspace.</p>
          <div className="auth-visual">
            <Workflow size={52} strokeWidth={1} />
            <span />
            <div>
              <CheckCircle2 size={19} />
              <span>Everything has a clear next step.</span>
            </div>
          </div>
        </div>
        <div className="auth-story-footer">
          <ShieldCheck size={17} />
          <span>Thoughtful access. Organized operations.</span>
        </div>
      </aside>
      <main className="auth-main">
        <Link to="/" className="auth-back">
          <ArrowLeft size={16} />
          Back to MayaFlow
        </Link>
        <div className="auth-mobile-brand">
          <Brand />
        </div>
        <div className="auth-card">
          {mode === "login" ? (
            <LoginForm />
          ) : mode === "register" ? (
            <RegisterForm />
          ) : mode === "invitation" ? (
            <InvitationForm />
          ) : (
            <RecoveryForm mode={mode} />
          )}
        </div>
        <footer>
          © {new Date().getFullYear()} MayaFlow ·{" "}
          <Link to="/contact">Need help?</Link>
        </footer>
      </main>
    </div>
  );
}
function PasswordInput({
  registration,
  error,
  label = "Password",
}: {
  registration: ReturnType<ReturnType<typeof useForm>["register"]>;
  error?: string;
  label?: string;
}) {
  const [show, setShow] = useState(false);
  return (
    <label className="field">
      {label}
      <div className="password-field">
        <input
          {...registration}
          type={show ? "text" : "password"}
          autoComplete={
            label === "New password" ? "new-password" : "current-password"
          }
          placeholder="Enter your password"
        />
        <button
          type="button"
          onClick={() => setShow(!show)}
          aria-label={show ? "Hide password" : "Show password"}
        >
          {show ? <EyeOff size={17} /> : <Eye size={17} />}
        </button>
      </div>
      {error && <span className="field-error">{error}</span>}
    </label>
  );
}
function LoginForm() {
  const auth = useAuth(),
    navigate = useNavigate(),
    [params] = useSearchParams();
  const [error, setError] = useState("");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof loginSchema>>({
    resolver: zodResolver(loginSchema),
  });
  return (
    <>
      <div className="auth-heading">
        <div className="eyebrow">WELCOME BACK</div>
        <h2>Good to see you again.</h2>
        <p>Log in to your MayaFlow workspace.</p>
      </div>
      <form
        onSubmit={handleSubmit(async ({ email, password }) => {
          setError("");
          try {
            const data = await auth.login(email, password);
            const next = params.get("next");
            navigate(
              next?.startsWith("/") && !next.startsWith("//")
                ? next
                : destination(data),
              { replace: true },
            );
          } catch (e) {
            setError((e as Error).message);
          }
        })}
        noValidate
      >
        <label className="field">
          Email address
          <input
            {...register("email")}
            type="email"
            autoComplete="email"
            placeholder="you@company.com"
          />
          {errors.email && (
            <span className="field-error">{errors.email.message}</span>
          )}
        </label>
        <PasswordInput
          registration={register("password")}
          error={errors.password?.message}
        />
        <div className="auth-form-link">
          <Link to="/forgot-password">Forgot password?</Link>
        </div>
        {error && (
          <div className="form-error" role="alert">
            {error}
          </div>
        )}
        <Button type="submit" busy={isSubmitting} className="full-width">
          Log in
          <ArrowRight size={17} />
        </Button>
      </form>
      <p className="auth-switch">
        New to MayaFlow? <Link to="/register">Create an account</Link>
      </p>
      <div className="auth-security">
        <LockKeyhole size={14} />
        <span>Secure access to the work that matters.</span>
      </div>
    </>
  );
}
function RegisterForm() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const referralCode = params.get("ref") || "";
  const [referralConsent, setReferralConsent] = useState(false);
  const referral = useQuery({
    queryKey: ["public-referral", referralCode],
    queryFn: () =>
      api<{ agent_name: string; organization_name: string }>(
        `/public/referrals/${encodeURIComponent(referralCode)}`,
      ),
    enabled: !!referralCode,
    retry: false,
  });
  const [error, setError] = useState("");
  const {
    register,
    watch,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof registerSchema>>({
    resolver: zodResolver(registerSchema),
    defaultValues: { account_type: "organization" },
  });
  const accountType = watch("account_type");
  return (
    <>
      <div className="auth-heading">
        <div className="eyebrow">A MORE CONNECTED START</div>
        <h2>Create your MayaFlow account.</h2>
        <p>
          {["customer", "agent"].includes(accountType)
            ? "Connect with organizations through your private portal."
            : "Your 30-day trial starts with your new workspace."}
        </p>
      </div>
      <form
        noValidate
        onSubmit={handleSubmit(async (data) => {
          setError("");
          try {
            const result = await post<AuthResponse>("/auth/register", {
              ...data,
              ...(referralCode && referralConsent && referral.data
                ? { referral_code: referralCode, referral_consent: true }
                : {}),
            });
            client.setQueryData(["auth"], result);
            navigate(destination(result), { replace: true });
          } catch (e) {
            setError((e as Error).message);
          }
        })}
      >
        <label className="field">
          I’m joining as
          <select {...register("account_type")}>
            <option value="organization">A business or organization</option>
            <option value="individual">An independent professional</option>
            <option value="customer">A customer</option>
            <option value="agent">An independent agent</option>
          </select>
        </label>
        <div className="form-grid">
          <label className="field">
            Full name
            <input
              {...register("name")}
              autoComplete="name"
              placeholder="Your full name"
            />
            {errors.name && (
              <span className="field-error">{errors.name.message}</span>
            )}
          </label>
          <label className="field">
            Email address
            <input
              {...register("email")}
              autoComplete="email"
              type="email"
              placeholder="you@company.com"
            />
            {errors.email && (
              <span className="field-error">{errors.email.message}</span>
            )}
          </label>
        </div>
        {accountType === "organization" && (
          <label className="field">
            Organization name
            <input
              {...register("organization_name")}
              autoComplete="organization"
              placeholder="Your business name"
            />
            {errors.organization_name && (
              <span className="field-error">
                {errors.organization_name.message}
              </span>
            )}
          </label>
        )}
        <PasswordInput
          registration={register("password")}
          error={errors.password?.message}
          label="New password"
        />
        <small className="field-help">
          Use at least 12 characters. A unique passphrase works well.
        </small>
        {referral.data && (
          <label className="checkbox-field referral-consent">
            <input
              type="checkbox"
              checked={referralConsent}
              onChange={(e) => setReferralConsent(e.target.checked)}
            />
            <span>
              Share my name and email with {referral.data.agent_name} at{" "}
              {referral.data.organization_name} for this referral.
            </span>
          </label>
        )}
        {referralCode && referral.error && (
          <p className="field-help">
            This referral code is unavailable. You can continue with a normal
            account registration.
          </p>
        )}
        {error && (
          <div className="form-error" role="alert">
            {error}
          </div>
        )}
        <Button type="submit" busy={isSubmitting} className="full-width">
          {["customer", "agent"].includes(accountType)
            ? "Create account"
            : "Create your workspace"}
          <ArrowRight size={17} />
        </Button>
        <p className="legal-note">
          By creating an account, you acknowledge this deployment’s{" "}
          <Link to="/terms">service terms</Link> and{" "}
          <Link to="/privacy">privacy information</Link>.
        </p>
      </form>
      <p className="auth-switch">
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </>
  );
}
function RecoveryForm({ mode }: { mode: "forgot" | "reset" | "verify" }) {
  const [params] = useSearchParams(),
    auth = useAuth();
  const [token, setToken] = useState(params.get("token") || "");
  const [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [busy, setBusy] = useState(false),
    [done, setDone] = useState(false),
    [error, setError] = useState("");
  const title =
    mode === "forgot"
      ? "Reset your password."
      : mode === "reset"
        ? "Choose a new password."
        : "Verify your email address.";
  return (
    <>
      <div className="auth-heading">
        <div className="eyebrow">ACCOUNT SECURITY</div>
        <h2>{done ? "You’re all set." : title}</h2>
        <p>
          {done
            ? mode === "forgot"
              ? "If this address has an account, a reset link has been queued for delivery."
              : mode === "reset"
                ? "Your password has been updated. Log in with your new password."
                : "Your email has been verified. You can continue to your account."
            : mode === "forgot"
              ? "Enter your account email. We will send you a secure reset link."
              : mode === "reset"
                ? "Use a unique passphrase with at least 12 characters."
                : "Open the link in your verification email or enter its verification token below."}
        </p>
      </div>
      {done ? (
        <>
          <div className="success-symbol">
            <Mail size={30} />
          </div>
          <Link
            to={mode === "verify" ? "/workspace" : "/login"}
            className="button button-primary full-width"
          >
            {mode === "verify" ? "Continue to workspace" : "Back to login"}
            <ArrowRight size={16} />
          </Link>
        </>
      ) : (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            try {
              await post(
                `/auth/${mode === "forgot" ? "forgot-password" : mode === "reset" ? "reset-password" : "verify-email"}`,
                mode === "forgot"
                  ? { email }
                  : mode === "reset"
                    ? { token, password }
                    : { token },
              );
              if (mode === "verify") await auth.refresh();
              setDone(true);
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          {mode === "forgot" ? (
            <label className="field">
              Email address
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
              />
            </label>
          ) : (
            <>
              <label className="field">
                {mode === "reset" ? "Reset" : "Verification"} token
                <input
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  autoComplete="off"
                  placeholder="Token from your email"
                />
              </label>
              {mode === "reset" && (
                <label className="field">
                  New password
                  <input
                    required
                    type="password"
                    minLength={12}
                    maxLength={128}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="new-password"
                  />
                </label>
              )}
            </>
          )}
          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}
          <Button type="submit" busy={busy} className="full-width">
            {mode === "forgot"
              ? "Send reset link"
              : mode === "reset"
                ? "Save new password"
                : "Verify email"}
            <ArrowRight size={16} />
          </Button>
        </form>
      )}
      <p className="auth-switch">
        <Link to="/login">Back to login</Link>
      </p>
    </>
  );
}
function InvitationForm() {
  const [params] = useSearchParams(),
    auth = useAuth(),
    navigate = useNavigate(),
    toast = useToast();
  const token = params.get("token") || "";
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const invite = useQuery({
    queryKey: ["invitation", token],
    queryFn: () =>
      api<{ organization_name: string; email: string; role: string }>(
        `/invitations/${encodeURIComponent(token)}`,
      ),
    enabled: !!token,
    retry: false,
  });
  if (!token)
    return (
      <ErrorState
        error={
          new Error(
            "This invitation link is incomplete. Please open the complete link from your email.",
          )
        }
      />
    );
  if (invite.isPending) return <Loading />;
  if (invite.error) return <ErrorState error={invite.error} />;
  return (
    <>
      <div className="auth-heading">
        <div className="eyebrow">YOU’RE INVITED</div>
        <h2>Join {invite.data?.organization_name}.</h2>
        <p>
          An invitation for {invite.data?.email} to join as {invite.data?.role}.
        </p>
      </div>
      {auth.data ? (
        <>
          <p>
            You are logged in as <strong>{auth.data.user.email}</strong>.
          </p>
          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}
          <Button
            busy={busy}
            className="full-width"
            onClick={async () => {
              setBusy(true);
              try {
                await post(
                  `/invitations/${encodeURIComponent(token)}/accept`,
                  {},
                );
                await auth.refresh();
                toast("Invitation accepted.");
                navigate(
                  ["customer", "agent"].includes(invite.data?.role || "")
                    ? "/portal"
                    : "/workspace",
                );
              } catch (e) {
                setError((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            Accept invitation
            <ArrowRight size={16} />
          </Button>
        </>
      ) : (
        <>
          <Link
            className="button button-primary full-width"
            to={`/login?next=${encodeURIComponent(`/accept-invitation?token=${token}`)}`}
          >
            Log in to accept
            <ArrowRight size={16} />
          </Link>
          <p className="auth-switch">
            Need an account?{" "}
            <Link to="/register">Register using the invited email</Link>, then
            reopen this invitation.
          </p>
        </>
      )}
    </>
  );
}
export function RequireAuth({
  children,
  admin = false,
}: {
  children: React.ReactNode;
  admin?: boolean;
}) {
  const auth = useAuth(),
    location = useLocation();
  if (auth.loading)
    return (
      <div className="screen-loading">
        <Loading rows={3} />
      </div>
    );
  if (!auth.data)
    return (
      <Navigate
        to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`}
        replace
      />
    );
  if (admin && !auth.data.user.is_platform_admin)
    return (
      <div className="section container">
        <ErrorState
          error={
            new Error(
              "Platform administration is restricted to authorized administrators.",
            )
          }
        />
        <Link to="/workspace" className="button button-secondary">
          Return to your workspace
        </Link>
      </div>
    );
  return <>{children}</>;
}
export function NewWorkspacePage() {
  const auth = useAuth(),
    navigate = useNavigate(),
    toast = useToast();
  const [name, setName] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    document.title = "Create a workspace — MayaFlow";
  }, []);
  return (
    <div className="onboarding-page">
      <Brand />
      <div className="onboarding-card panel">
        <div className="eyebrow">MAKE YOURSELF AT HOME</div>
        <h1>Give your work a workspace.</h1>
        <p>
          Create a private organization for your customers, projects, and team.
          You can update these details later.
        </p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            try {
              const org = await post<{ id: string }>("/orgs", { name });
              await auth.refresh();
              auth.setOrgId(org.id);
              toast("Your workspace is ready.");
              navigate("/workspace");
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <label className="field">
            Workspace name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              minLength={2}
              maxLength={160}
              placeholder="Your company or personal workspace"
            />
          </label>
          {error && <div className="form-error">{error}</div>}
          <Button busy={busy} type="submit">
            Create workspace
            <ArrowRight size={17} />
          </Button>
        </form>
        <Link className="text-link" to="/portal">
          Go to customer or agent portal
          <ArrowRight size={16} />
        </Link>
      </div>
    </div>
  );
}
