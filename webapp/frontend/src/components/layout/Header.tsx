import { useNavigate, useLocation } from 'react-router-dom';
import { Home, LogOut } from 'lucide-react';
import { useAuth } from '../../auth/AuthContext';

export default function Header() {
  const navigate = useNavigate();
  const location = useLocation();
  const { email, logout, authRequired } = useAuth();
  const isHome = location.pathname === '/';

  return (
    <header className="border-b border-border bg-card sticky top-0 z-50">
      <div className="mx-auto flex max-w-[1200px] items-center gap-4 px-6 py-4">
        <h1
          className="cursor-pointer text-xl font-bold text-text"
          onClick={() => navigate('/')}
        >
          AI 문서 자동화
        </h1>
        <div className="ml-auto flex items-center gap-3">
          {!isHome && (
            <button
              onClick={() => navigate('/')}
              className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-text-secondary hover:bg-bg transition-colors"
            >
              <Home size={16} />
              홈으로
            </button>
          )}
          {authRequired && email && (
            <>
              <span className="text-xs text-text-secondary">{email}</span>
              <button
                onClick={logout}
                className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-text-secondary hover:bg-bg transition-colors"
              >
                <LogOut size={16} />
                로그아웃
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
