import { useEffect, useRef, useState } from 'react';
import ClaudeTerminalPage from './pages/ClaudeTerminalPage';
import ObserverPage from './pages/ObserverPage';
import { WorkbenchPage } from './types/navigation';

const pages: Array<[WorkbenchPage, string]> = [
  ['claude', 'Claude 运行'],
  ['transcript', '原始 Transcript'],
  ['workflow', '工作流可视化'],
  ['execution', 'Agent 详细执行工作流'],
];

function Workbench() {
  const [page, setPage] = useState<WorkbenchPage>('claude');
  const [observerOpened, setObserverOpened] = useState(false);
  const [requestedSessionId, setRequestedSessionId] = useState<string | null>(null);
  const [sessionRequestVersion, setSessionRequestVersion] = useState(0);
  const activeTab = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    activeTab.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [page]);

  const navigate = (nextPage: WorkbenchPage, sessionId?: string) => {
    if (sessionId) {
      setRequestedSessionId(sessionId);
      setSessionRequestVersion((version) => version + 1);
    }
    if (nextPage !== 'claude') setObserverOpened(true);
    setPage(nextPage);
  };

  return (
    <div className="workbench flex flex-col overflow-hidden text-ink">
      <header className="workbench-header">
        <div className="workbench-brand">
          <span className="workbench-mark" role="img" aria-label="AgentVAST">
            <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
              <path d="M12 8v4m-6 4v-4h12v4" />
              <rect x="9" y="3" width="6" height="5" rx="1" />
              <rect x="3" y="16" width="6" height="5" rx="1" />
              <rect x="15" y="16" width="6" height="5" rx="1" />
            </svg>
          </span>
          <span className="workbench-wordmark" aria-hidden="true">AgentVAST</span>
        </div>

        <nav aria-label="主导航" className="workbench-nav">
          {pages.map(([value, label]) => (
            <button
              key={value}
              ref={page === value ? activeTab : undefined}
              type="button"
              aria-current={page === value ? 'page' : undefined}
              onClick={() => navigate(value)}
              className="workbench-nav-button"
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="flex-1 min-h-0">
        <div className={page === 'claude' ? 'h-full' : 'hidden'}>
          <ClaudeTerminalPage onNavigate={navigate} visible={page === 'claude'} />
        </div>
        {observerOpened && (
          <div className={page === 'claude' ? 'hidden' : 'h-full'}>
            <ObserverPage
              view={page === 'transcript' ? 'raw' : page === 'execution' ? 'execution' : 'semantic'}
              onViewChange={(view) => navigate(view === 'raw' ? 'transcript' : view === 'execution' ? 'execution' : 'workflow')}
              requestedSessionId={requestedSessionId}
              sessionRequestVersion={sessionRequestVersion}
            />
          </div>
        )}
      </main>
    </div>
  );
}

export default Workbench;
