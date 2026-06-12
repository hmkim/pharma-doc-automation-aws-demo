import {
  CognitoUserPool,
  CognitoUser,
  AuthenticationDetails,
  CognitoUserSession,
} from 'amazon-cognito-identity-js';

// These are injected at build time or read from the page
const POOL_ID = import.meta.env.VITE_COGNITO_POOL_ID || '';
const CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID || '';

let userPool: CognitoUserPool | null = null;

function getPool(): CognitoUserPool {
  if (!userPool) {
    if (!POOL_ID || !CLIENT_ID) {
      throw new Error('Cognito 설정이 없습니다. VITE_COGNITO_POOL_ID / VITE_COGNITO_CLIENT_ID 환경변수를 확인하세요.');
    }
    userPool = new CognitoUserPool({
      UserPoolId: POOL_ID,
      ClientId: CLIENT_ID,
    });
  }
  return userPool;
}

export function getCurrentSession(): Promise<CognitoUserSession | null> {
  return new Promise((resolve) => {
    try {
      const user = getPool().getCurrentUser();
      if (!user) return resolve(null);
      user.getSession((err: Error | null, session: CognitoUserSession | null) => {
        if (err || !session?.isValid()) return resolve(null);
        resolve(session);
      });
    } catch {
      resolve(null);
    }
  });
}

export async function getIdToken(): Promise<string | null> {
  const session = await getCurrentSession();
  return session?.getIdToken().getJwtToken() || null;
}

export function signIn(email: string, password: string): Promise<CognitoUserSession> {
  return new Promise((resolve, reject) => {
    const user = new CognitoUser({ Username: email, Pool: getPool() });
    const authDetails = new AuthenticationDetails({ Username: email, Password: password });

    user.authenticateUser(authDetails, {
      onSuccess: (session) => resolve(session),
      onFailure: (err) => reject(err),
      newPasswordRequired: (_userAttributes) => {
        // For demo: auto-complete new password challenge with same password
        user.completeNewPasswordChallenge(password, {}, {
          onSuccess: (session) => resolve(session),
          onFailure: (err) => reject(err),
        });
      },
    });
  });
}

export function signOut(): void {
  try {
    const user = getPool().getCurrentUser();
    if (user) user.signOut();
  } catch {
    // ignore
  }
}

export function isConfigured(): boolean {
  return !!(POOL_ID && CLIENT_ID);
}
