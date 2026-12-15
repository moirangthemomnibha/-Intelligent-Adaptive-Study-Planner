import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import "./AuthPages.css";

function GoogleGlyph() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59A14.5 14.5 0 0 1 9.77 24c0-1.6.27-3.14.76-4.59l-7.98-6.19A23.94 23.94 0 0 0 0 24c0 3.88.93 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.46-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}

export default function LoginPage({ onLogin, onNavigate }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);

  const [googleClientId, setGoogleClientId] = useState(
    () => import.meta.env.VITE_GOOGLE_CLIENT_ID || ""
  );
  const [googleStatus, setGoogleStatus] = useState("loading");
  const [googleError, setGoogleError] = useState("");
  const [loginError, setLoginError] = useState("");

  const onLoginRef = useRef(onLogin);

  useEffect(() => {
    onLoginRef.current = onLogin;
  }, [onLogin]);

  // Resolve the Google client id: build-time env first, otherwise ask the API.
  useEffect(() => {
    if (import.meta.env.VITE_GOOGLE_CLIENT_ID) return;

    let cancelled = false;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    api.getGoogleConfig(controller.signal)
      .then((data) => {
        if (cancelled) return;
        if (data?.enabled && data?.client_id) setGoogleClientId(data.client_id);
        else setGoogleStatus("unconfigured");
      })
      .catch(() => {
        if (!cancelled) {
          setGoogleStatus("error");
          setGoogleError("Google sign-in configuration could not be loaded. You can sign in with email.");
        }
      })
      .finally(() => clearTimeout(timeout));
    return () => {
      cancelled = true;
      clearTimeout(timeout);
      controller.abort();
    };
  }, []);

  // Load Google Identity Services and draw the button once we have a client id.
  useEffect(() => {
    if (!googleClientId) return undefined;

    let cancelled = false;

    async function handleCredential(response) {
      if (cancelled || !response?.credential) return;
      try {
        setGoogleLoading(true);
        setGoogleError("");

        const data = await api.googleLogin(response.credential);
        if (cancelled) return;

        api.saveToken(data.access_token);
        localStorage.setItem("remember_me", "true");

        onLoginRef.current(data);
      } catch (error) {
        setGoogleError(error.message);
      } finally {
        setGoogleLoading(false);
      }
    }

    function renderButton() {
      if (cancelled || !window.google?.accounts?.id) return;

      const slot = document.getElementById("google-signin-button");

      if (!slot) return;

      const theme =
        document.documentElement.getAttribute("data-theme") === "light"
          ? "outline"
          : "filled_black";

      window.google.accounts.id.initialize({
        client_id: googleClientId,
        callback: handleCredential,
        auto_select: false,
        ux_mode: "popup",
      });

      window.google.accounts.id.renderButton(slot, {
        theme,
        size: "large",
        shape: "rectangular",
        text: "continue_with",
        logo_alignment: "center",
        width: Math.min(344, Math.max(200, slot.clientWidth || 300)),
      });

      setGoogleStatus("ready");
    }

    if (window.google?.accounts?.id) {
      renderButton();
      return () => { cancelled = true; };
    }

    const existing = document.querySelector("script[data-gsi]");
    const script = existing || document.createElement("script");
    function handleLoadFailure() {
      if (cancelled) return;
      script.remove();
      setGoogleStatus("error");
      setGoogleError("Google sign-in could not load. Check your internet connection and reload, or sign in with email.");
    }
    const timeout = setTimeout(handleLoadFailure, 10000);
    const loaded = () => {
      clearTimeout(timeout);
      if (window.google?.accounts?.id) renderButton();
      else handleLoadFailure();
    };
    script.addEventListener("load", loaded);
    script.addEventListener("error", handleLoadFailure);
    if (!existing) {
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.dataset.gsi = "true";
      document.head.appendChild(script);
    }

    return () => {
      cancelled = true;
      clearTimeout(timeout);
      script.removeEventListener("load", loaded);
      script.removeEventListener("error", handleLoadFailure);
    };
  }, [googleClientId]);

  const handleLogin = async (e) => {
    e.preventDefault();

    try {
      setLoading(true);
      setLoginError("");

      const data = await api.login({ email, password });

      api.saveToken(data.access_token);
      localStorage.setItem("remember_me", String(rememberMe));

      onLogin(data);
    } catch (error) {
      setLoginError(error.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-brand">
        <img
          src="/study_planner_branding.png"
          alt="Intelligent Adaptive Study Planner"
        />
      </div>

      <section className="auth-card">
        <div className="auth-heading">
          <h1>Welcome Back 🌸</h1>
          <p>Sign in to continue your learning journey.</p>
        </div>

        {loginError && (
          <p className="auth-message error-message">{loginError}</p>
        )}

        <form onSubmit={handleLogin}>
          <div className="auth-field">
            <label htmlFor="login-email">Email Address</label>
            <input
              id="login-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Enter your email address"
              autoComplete="username"
              required
            />
          </div>

          <div className="auth-field">
            <label htmlFor="login-password">Password</label>

            <div className="password-wrapper">
              <input
                id="login-password"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                autoComplete="current-password"
                required
              />

              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword((previous) => !previous)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
          </div>

          <div className="auth-options">
            <label className="remember-option">
              <input
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
              />
              <span>Remember me</span>
            </label>

            <button
              type="button"
              className="auth-link"
              onClick={() => onNavigate("forgot")}
            >
              Forgot password?
            </button>
          </div>

          <button type="submit" className="auth-submit" disabled={loading}>
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="auth-divider">
          <span>OR</span>
        </div>

        <div className="google-signin-container">
          {googleStatus === "unconfigured" ? (
            <>
              <button type="button" className="google-fallback" disabled>
                <GoogleGlyph />
                Continue with Google
              </button>

              <p className="google-hint">
                Google sign-in is not configured yet. Add GOOGLE_CLIENT_ID to
                backend/.env and restart the backend.
              </p>
            </>
          ) : (
            <>
              <div id="google-signin-button" className="google-button-slot" />

              {googleStatus === "loading" && (
                <p className="google-hint">Loading Google sign-in…</p>
              )}

              {googleLoading && (
                <p className="google-hint">Signing you in with Google…</p>
              )}

              {googleError && (
                <p className="auth-message error-message">{googleError}</p>
              )}
            </>
          )}
        </div>

        <div className="auth-footer">
          Don't have an account?{" "}
          <button
            type="button"
            className="auth-link"
            onClick={() => onNavigate("register")}
          >
            Create account
          </button>
        </div>
      </section>
    </main>
  );
}
