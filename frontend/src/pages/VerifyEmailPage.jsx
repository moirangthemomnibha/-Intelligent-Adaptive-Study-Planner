import { useState } from "react";
import { api } from "../api/client";
import "./AuthPages.css";

export default function VerifyEmailPage({ onNavigate }) {
  const storedDevCode = (localStorage.getItem("development_otp") || "")
    .replace(/\D/g, "")
    .slice(0, 6);

  const email = localStorage.getItem("pending_verification_email");

  const [otp, setOtp] = useState(storedDevCode);
  const [devCode, setDevCode] = useState(storedDevCode);
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const [message, setMessage] = useState(null);

  function rememberDevCode(code) {
    if (!code) return;

    localStorage.setItem("development_otp", code);
    setDevCode(code);
    setOtp(code);
  }

  async function handleVerify(e) {
    e.preventDefault();

    if (!email) {
      setMessage({
        type: "error",
        text: "Registration email not found. Please register again.",
      });
      return;
    }

    try {
      setLoading(true);
      setMessage(null);

      await api.verifyEmail({ email, otp });

      localStorage.removeItem("pending_verification_email");
      localStorage.removeItem("development_otp");

      setMessage({
        type: "success",
        text: "Email verified. Taking you to the sign-in page…",
      });

      setTimeout(() => onNavigate("login"), 900);
    } catch (error) {
      setMessage({ type: "error", text: error.message });
    } finally {
      setLoading(false);
    }
  }

  async function handleResend() {
    if (!email) {
      setMessage({
        type: "error",
        text: "Registration email not found. Please register again.",
      });
      return;
    }

    try {
      setResending(true);
      setMessage(null);

      const result = await api.resendOTP({ email });

      rememberDevCode(result?.development_otp);

      setMessage({
        type: "success",
        text: "A new verification code has been sent.",
      });
    } catch (error) {
      setMessage({ type: "error", text: error.message });
    } finally {
      setResending(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-brand">
        <img
          src="/study_planner_branding.png"
          alt="Intelligent Adaptive Study Planner"
        />
      </div>

      <section className="auth-card auth-card-narrow">
        <div className="auth-heading">
          <h1>Verify Your Email 🌸</h1>
          <p>Enter the six-digit verification code sent to</p>
        </div>

        <p className="auth-email">{email || "Email not found"}</p>

        {devCode && (
          <div className="auth-note" role="status">
            <strong>Development mode</strong>
            <span>
              No mail server is configured, so your code is shown here:{" "}
              <code>{devCode}</code>
            </span>
          </div>
        )}

        {message && (
          <p className={`auth-message ${message.type}-message`}>
            {message.text}
          </p>
        )}

        <form onSubmit={handleVerify}>
          <div className="auth-field">
            <label htmlFor="verify-otp">Verification Code</label>

            <input
              id="verify-otp"
              className="auth-otp-input"
              type="text"
              value={otp}
              onChange={(e) =>
                setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))
              }
              placeholder="000000"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              required
            />
          </div>

          <button
            type="submit"
            className="auth-submit"
            disabled={loading || otp.length !== 6 || !email}
          >
            {loading ? "Verifying..." : "Verify Email"}
          </button>
        </form>

        <div className="auth-actions">
          <button
            type="button"
            className="auth-secondary"
            onClick={handleResend}
            disabled={resending || !email}
          >
            {resending ? "Sending a new code..." : "Resend verification code"}
          </button>
        </div>

        <div className="auth-footer">
          Wrong email?{" "}
          <button
            type="button"
            className="auth-link"
            onClick={() => onNavigate("register")}
          >
            Register again
          </button>
        </div>
      </section>
    </main>
  );
}
