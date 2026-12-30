import { BrandMark } from "../components/Shared";

interface LandingProps {
  onOpenApp: () => void;
}

const STEPS = [
  { num: "01", title: "Sign in once", body: "Connect your Telegram user account with a phone number. Bot accounts cannot place calls." },
  { num: "02", title: "Set up a call", body: "Enter a @username and an optional greeting. Every call automatically opens with an AI disclosure." },
  { num: "03", title: "Talk naturally", body: "Whisper transcribes the caller, GPT-OSS chooses tools and replies, and Kokoro speaks locally on CPU." },
  { num: "04", title: "Review locally", body: "Read live transcripts, type lines mid-call, save caller messages, and inspect call history." },
];

const FEATURES = [
  { title: "Turn detection", body: "Waits for pauses before replying so the assistant does not interrupt the other person." },
  { title: "Non-blocking tools", body: "Built-in actions, custom UI tools, and Python plugins run off the audio loop." },
  { title: "Plain local files", body: "No database server or Docker required. History, messages, and schedules live in data/." },
  { title: "First-run setup check", body: "Verifies Python 3.12+, API keys, Telegram login, Kokoro model files, and FFmpeg." },
];

const PRIVACY = [
  { title: "Loopback only", body: "Binds to 127.0.0.1, checks Host headers, and protects state-changing routes against cross-site requests." },
  { title: "Mandatory disclosure", body: "Every call states it is an AI assistant and that the call is transcribed, even with a custom greeting." },
  { title: "Restricted custom tools", body: "No shell, eval, or arbitrary file access. API tools require HTTPS, fixed hosts, and block redirects with keys." },
  { title: "One manual call at a time", body: "No bulk or automated dialing. Secrets stay in .env and are redacted from logs." },
];

function ArrowRight() {
  return (
    <svg
      className="btn-arrow"
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}

export function Landing({ onOpenApp }: LandingProps) {
  return (
    <div className="landing">
      <nav className="landing-nav" aria-label="Primary">
        <a href="/" style={{ display: "inline-flex", alignItems: "center", gap: 9, fontWeight: 600 }}>
          <BrandMark />
          <span>OpenCall</span>
        </a>
        <div className="landing-links">
          <a href="#how" className="hide-sm">How it works</a>
          <a href="#features" className="hide-sm">Features</a>
          <a href="#privacy" className="hide-sm">Privacy</a>
          <a href="#setup" className="hide-sm">Setup</a>
          <button type="button" className="btn btn-primary btn-sm" onClick={onOpenApp}>
            <span>Open console</span>
            <ArrowRight />
          </button>
        </div>
      </nav>

      <header className="landing-hero">
        <div className="hero-lockup">
          <div className="hero-logo" aria-hidden="true">
            <svg
              width="66"
              height="66"
              viewBox="0 0 120 120"
              fill="none"
              stroke="currentColor"
              strokeWidth="7"
              strokeLinejoin="round"
              strokeLinecap="round"
            >
              <rect x="43" y="29" width="34" height="62" rx="7" />
              <path d="M13 24 L107 96 L107 24 L13 96 Z" />
            </svg>
          </div>
          <div className="hero-copy">
            <h1>OpenCall</h1>
            <p>AI voice calls for Telegram, run locally from your browser.</p>
          </div>
        </div>
        <div className="hero-actions">
          <button type="button" className="btn btn-primary" onClick={onOpenApp}>
            <span>Open console</span>
            <ArrowRight />
          </button>
          <a href="#setup" className="btn btn-secondary">
            <span>Quick setup</span>
          </a>
        </div>
      </header>

      <section id="how" className="landing-section">
        <div className="landing-section-label">How it works</div>
        <h2>From setup to live call in four steps.</h2>
        <div className="grid-4">
          {STEPS.map((s) => (
            <div className="card card-padded" key={s.num}>
              <div className="mono" style={{ fontSize: 12, color: "var(--brand-text)", marginBottom: 8 }}>
                {s.num}
              </div>
              <h3 className="card-title">{s.title}</h3>
              <p className="card-desc" style={{ marginTop: 6 }}>{s.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="features" className="landing-section">
        <div className="landing-section-label">Features</div>
        <h2>Clear controls for every part of a call.</h2>
        <div className="grid-2">
          {FEATURES.map((f) => (
            <div className="card card-padded" key={f.title}>
              <h3 className="card-title">{f.title}</h3>
              <p className="card-desc" style={{ marginTop: 6 }}>{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="privacy" className="landing-section">
        <div className="landing-section-label">Privacy &amp; consent</div>
        <h2>Clear boundaries by default.</h2>
        <div className="grid-2">
          {PRIVACY.map((p) => (
            <div className="card card-padded" key={p.title}>
              <h3 className="card-title">{p.title}</h3>
              <p className="card-desc" style={{ marginTop: 6 }}>{p.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="setup" className="landing-section">
        <div className="landing-section-label">Setup</div>
        <h2>Two commands to get started.</h2>
        <div className="grid-2">
          <div className="card card-padded" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h3 className="card-title">1. Install &amp; fetch models</h3>
            <p className="card-desc">Creates the Python 3.12 environment, downloads Kokoro int8 weights, and builds the UI.</p>
            <pre className="code-block">./scripts/setup.sh</pre>
          </div>
          <div className="card card-padded" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h3 className="card-title">2. Log in once and run</h3>
            <p className="card-desc">Add keys to <span className="mono">.env</span>, sign in with your phone number, then start the server.</p>
            <pre className="code-block">./scripts/run.sh</pre>
          </div>
        </div>
      </section>

      <footer className="landing-footer">
        <span>OpenCall · MIT License (see THIRD_PARTY_NOTICES.md for LGPL deps)</span>
        <span className="mono">127.0.0.1 · macOS Apple Silicon &amp; Linux</span>
      </footer>
    </div>
  );
}
