import { useSearchParams } from 'react-router-dom';

const MESSAGES: Record<string, string> = {
  unauthorized: 'This Google account is not authorised to use this application. Please sign in with an approved account or contact your administrator.',
  email_unverified: 'Your Google account e-mail is not verified, so we could not sign you in.',
  auth_failed: 'Sign-in could not be completed. Please try again.',
};

/** Explains authentication callback errors and starts a fresh Google sign-in via the API. */
export function LoginPage() {
  const [sp] = useSearchParams();
  const err = sp.get('error');
  const msg = err ? MESSAGES[err] ?? MESSAGES.auth_failed : null;
  return (
    <div className="flex min-h-screen items-center justify-center bg-page p-4">
      <div className="w-full max-w-[420px] overflow-hidden rounded-card border border-line bg-white shadow-card">
        <div className="bg-navy px-8 py-7 text-center text-white">
          <div className="text-[22px] font-extrabold">◈ SUPERTECH COMPUTER</div>
          <div className="mt-1 text-[10px] tracking-[2px] text-navy-muted">DUBAI</div>
        </div>
        <div className="p-8 max-sm:p-5">
          <h1 className="!mb-1 text-center !text-[22px]">Sales Intelligence Platform</h1>
          <p className="sub mb-6 text-center">Sign in with your approved Google account to continue.</p>
          {msg && <div className="alert alert-error" role="alert">{msg}</div>}
          <button className="btn btn-primary w-full !py-3 text-sm" onClick={() => { window.location.href = '/api/auth/google/login'; }}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 18 18" className="mr-2"><path fill="#fff" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.7-1.57 2.68-3.88 2.68-6.62zM9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 0 0 9 18zM3.97 10.72A5.4 5.4 0 0 1 3.68 9c0-.6.1-1.18.29-1.72V4.95H.96A9 9 0 0 0 0 9c0 1.45.35 2.83.96 4.05l3.01-2.33zM9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58A9 9 0 0 0 .96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58z" /></svg>
            Continue with Google
          </button>
          <p className="sub mt-5 text-center">Access is limited to approved users. There is no registration.</p>
        </div>
      </div>
    </div>
  );
}
