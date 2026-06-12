import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { getCurrentSession, signIn, signOut, getIdToken, isConfigured } from './cognito';

interface AuthState {
  isAuthenticated: boolean;
  isLoading: boolean;
  email: string | null;
  error: string | null;
}

interface AuthContextType extends AuthState {
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  getToken: () => Promise<string | null>;
  authRequired: boolean;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const authRequired = isConfigured();
  const [state, setState] = useState<AuthState>({
    isAuthenticated: !authRequired, // If no Cognito config, auto-authenticate
    isLoading: authRequired,
    email: null,
    error: null,
  });

  useEffect(() => {
    if (!authRequired) return;

    getCurrentSession().then((session) => {
      if (session) {
        const payload = session.getIdToken().decodePayload();
        setState({
          isAuthenticated: true,
          isLoading: false,
          email: payload.email || null,
          error: null,
        });
      } else {
        setState((s) => ({ ...s, isLoading: false }));
      }
    });
  }, [authRequired]);

  const login = async (email: string, password: string) => {
    setState((s) => ({ ...s, isLoading: true, error: null }));
    try {
      const session = await signIn(email, password);
      const payload = session.getIdToken().decodePayload();
      setState({
        isAuthenticated: true,
        isLoading: false,
        email: payload.email || email,
        error: null,
      });
    } catch (err: any) {
      let message = '로그인에 실패했습니다.';
      if (err?.code === 'NotAuthorizedException') message = '이메일 또는 비밀번호가 올바르지 않습니다.';
      else if (err?.code === 'UserNotFoundException') message = '등록되지 않은 사용자입니다.';
      else if (err?.message) message = err.message;
      setState((s) => ({ ...s, isLoading: false, error: message }));
      throw err;
    }
  };

  const logout = () => {
    signOut();
    setState({ isAuthenticated: false, isLoading: false, email: null, error: null });
  };

  return (
    <AuthContext.Provider value={{ ...state, login, logout, getToken: getIdToken, authRequired }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
