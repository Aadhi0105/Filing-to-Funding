"use client";

import { useActionState, useState, type FormEvent } from "react";
import { createAuthClient } from "better-auth/react";
import { Button } from "../../components/ui/button";
import { renameWorkspace } from "./actions";

const auth = createAuthClient({ basePath: "/workspace/api" });

export function HostedWorkspaceSignIn({ denied }: { denied: boolean }) {
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(denied);

  async function signIn() {
    setPending(true);
    setFailed(false);
    try {
      const result = await auth.signIn.social({ provider: "google" });
      if (!result.error && result.data?.url) {
        window.location.assign(result.data.url);
        return;
      }
    } catch {
      // Present the same message for an unavailable or denied sign-in.
    }
    setFailed(true);
    setPending(false);
  }

  return (
    <section className="panel analyst-card" aria-labelledby="workspace-auth-heading">
      <h2 id="workspace-auth-heading">Sign in</h2>
      <p>Use the Google account approved for this pilot.</p>
      {failed && <p role="alert" className="analyst-error">Sign-in could not be completed. Check your account or contact the pilot owner.</p>}
      <Button type="button" variant="primary" disabled={pending} onClick={signIn}>
        {pending ? "Opening Google…" : "Continue with Google"}
      </Button>
    </section>
  );
}

export function WorkspaceSignIn() {
  const [register, setRegister] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const email = String(fields.get("email")).trim().toLowerCase();
    const password = String(fields.get("password"));
    setPending(true);
    setError("");
    try {
      const response = register
        ? await auth.signUp.email({ name: "Analyst", email, password })
        : await auth.signIn.email({ email, password });
      if (!response.error) {
        window.location.replace("/workspace");
        return;
      }
      setError(response.error.status === 429
        ? "Too many attempts. Wait a minute and try again."
        : register ? "The account could not be created. Try signing in or use a different email."
          : "Sign-in failed. Check your email and password.");
    } catch {
      setError("The account service is unavailable. Try again.");
    }
    setPending(false);
  }

  return (
    <section className="panel analyst-card" aria-labelledby="workspace-auth-heading">
      <h2 id="workspace-auth-heading">{register ? "Create an account" : "Sign in"}</h2>
      <p>Use a test email and a password unique to this local pilot.</p>
      <form key={String(register)} className="analyst-form" method="post" onSubmit={submit}>
        <div className="field">
          <label htmlFor="analyst-email">Email</label>
          <input id="analyst-email" name="email" type="email" autoComplete="username" maxLength={254} required />
        </div>
        <div className="field">
          <label htmlFor="analyst-password">Password</label>
          <input id="analyst-password" name="password" type="password"
            autoComplete={register ? "new-password" : "current-password"}
            minLength={register ? 12 : undefined} maxLength={128} required />
        </div>
        {register && <p className="analyst-hint">Use at least 12 characters.</p>}
        {error && <p role="alert" className="analyst-error">{error}</p>}
        <div className="analyst-buttons">
          <Button type="submit" variant="primary" disabled={pending}>
            {pending ? "Please wait…" : register ? "Create account" : "Sign in"}
          </Button>
          <Button type="button" disabled={pending} onClick={() => { setRegister(!register); setError(""); }}>
            {register ? "Back to sign in" : "Create an account"}
          </Button>
        </div>
      </form>
    </section>
  );
}

export function WorkspaceSettings({ name, email }: { name: string; email: string }) {
  const [draft, setDraft] = useState(name);
  const [state, save, saving] = useActionState(renameWorkspace, {});
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState("");

  async function signOut() {
    setSigningOut(true);
    setError("");
    try {
      const response = await auth.signOut();
      if (!response.error) {
        window.location.replace("/workspace");
        return;
      }
    } catch {
      // Keep the current session visible until the server confirms sign-out.
    }
    setError("Sign-out could not be confirmed. Try again.");
    setSigningOut(false);
  }

  return (
    <section className="panel analyst-card" aria-labelledby="workspace-settings-heading">
      <h2 id="workspace-settings-heading">{state.name ?? name}</h2>
      <p className="analyst-email">Signed in as {email}</p>
      <form className="analyst-form" action={save}>
        <div className="field">
          <label htmlFor="workspace-name">Workspace name</label>
          <input id="workspace-name" name="name" maxLength={80} required
            value={draft} onChange={(event) => setDraft(event.target.value)} />
        </div>
        {state.error && <p role="alert" className="analyst-error">{state.error}</p>}
        {state.name && draft.trim() === state.name && !state.error && <p role="status">Workspace name saved.</p>}
        <div className="analyst-buttons">
          <Button type="submit" variant="primary" disabled={saving || signingOut}>
            {saving ? "Saving…" : "Save name"}
          </Button>
          <Button type="button" disabled={saving || signingOut} onClick={signOut}>
            {signingOut ? "Signing out…" : "Sign out"}
          </Button>
        </div>
        {error && <p role="alert" className="analyst-error">{error}</p>}
      </form>
    </section>
  );
}
