// =============================================================================
// Local-only auth for the AdventureWorks DSPy demo.
//
// This used to wrap AWS Amplify / Cognito. The demo ships with
// JWT_AUTH_MODE=local on the API (utilities/jwt.py injects a mock user when
// no Authorization header is present), so the UI no longer needs to fetch
// real tokens, configure Cognito, or handle sign-in redirects.
//
// A fixed `local-mock-token` is returned so any downstream code that still
// reads `idToken.toString()` gets a sensible string.
// =============================================================================

// Minimal AuthSession shape — mirrors the fields our app actually uses
// from the old Amplify `AuthSession`.
export interface AuthSession {
  tokens?: {
    idToken?: { toString: () => string };
    accessToken?: { toString: () => string };
  };
}

const LOCAL_MOCK_TOKEN = 'local-mock-token';

function getAuthSession(): Promise<AuthSession> {
  return Promise.resolve({
    tokens: {
      idToken: {
        toString: () => LOCAL_MOCK_TOKEN,
      },
      accessToken: {
        toString: () => LOCAL_MOCK_TOKEN,
      },
    },
  });
}

function redirectToLoginPage(): void {
  // Local mode: no-op. The backend accepts any (or no) Bearer token.
  // eslint-disable-next-line no-console
  console.log('Local mode: redirectToLoginPage is a no-op');
}

function configureAuth(): void {
  // Local mode: nothing to configure.
  // eslint-disable-next-line no-console
  console.log('Local mode: configureAuth is a no-op');
}

export { getAuthSession, configureAuth, redirectToLoginPage };
