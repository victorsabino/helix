import { useState, useEffect } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { CommandPalette } from '../ui/CommandPalette';

export function Shell() {
  const location = useLocation();
  // Full-width pages: chat-like layouts that need to fill the viewport
  const isFullWidth = location.pathname === '/chat' || location.pathname === '/designer';
  const [cmdOpen, setCmdOpen] = useState(false);

  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setCmdOpen((prev) => !prev);
      }
    }
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, []);

  return (
    <div className="flex h-screen bg-gray-50 text-gray-900 overflow-hidden">
      {cmdOpen && <CommandPalette onClose={() => setCmdOpen(false)} />}
      <Sidebar />
      <div className="flex flex-col flex-1 min-w-0">
        <Header />
        {isFullWidth ? (
          <main className="flex-1 overflow-hidden flex min-w-0">
            <div className="flex flex-1 min-w-0 w-full">
              <Outlet />
            </div>
          </main>
        ) : (
          <main className="flex-1 overflow-y-auto">
            <div className="max-w-5xl mx-auto px-6 py-6">
              <Outlet />
            </div>
          </main>
        )}
      </div>
    </div>
  );
}
