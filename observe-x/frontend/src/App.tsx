import React, { useState, Component, ErrorInfo, ReactNode } from 'react';
import {
  LayoutDashboard,
  Bot,
  SlidersHorizontal,
  Award,
  Cloud,
  KeyRound
} from 'lucide-react';
import { CommandDashboardView } from './components/CommandDashboardView';
import { MultiAgentOrchestratorView } from './components/MultiAgentOrchestratorView';
import { AdaptiveAllocationView } from './components/AdaptiveAllocationView';
import { AccuracyDashboardView } from './components/AccuracyDashboardView';
import { AWSConfigView } from './components/AWSConfigView';
import { NavTab } from './types';

class ViewErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean; errorMsg: string }
> {
  constructor(props: { children: ReactNode }) {
    super(props);
    this.state = { hasError: false, errorMsg: '' };
  }
  static getDerivedStateFromError(error: Error) {
    return { hasError: true, errorMsg: error.message || 'Render error' };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('ErrorBoundary:', error, info);
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="flex-1 flex items-center justify-center p-8">
          <div className="panel-card rounded-lg p-6 max-w-md text-center space-y-3">
            <h2 className="text-sm font-semibold text-red-400">Something went wrong</h2>
            <p className="text-xs text-zinc-400">{this.state.errorMsg}</p>
            <button
              onClick={() => this.setState({ hasError: false, errorMsg: '' })}
              className="px-4 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-md text-xs font-medium"
            >
              Reload
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');

  const navSections: Array<{
    heading?: string;
    items: Array<{ id: NavTab; label: string; icon: any; badge?: string }>;
  }> = [
    {
      items: [{ id: 'dashboard', label: 'Overview', icon: LayoutDashboard }],
    },
    {
      heading: 'Cloud Platforms',
      items: [
        { id: 'aws', label: 'AWS', icon: Cloud, badge: 'Free Tier' },
        { id: 'gcp', label: 'Google Cloud (GCP)', icon: KeyRound },
        { id: 'azure', label: 'Microsoft Azure', icon: KeyRound },
      ],
    },
    {
      heading: 'AI & Scaling',
      items: [
        { id: 'orchestrator', label: 'AI Orchestrator', icon: Bot },
        { id: 'allocation', label: 'Resource Scaling', icon: SlidersHorizontal },
        { id: 'accuracy', label: 'Accuracy & Audit', icon: Award },
      ],
    },
  ];

  const renderView = () => {
    switch (activeTab) {
      case 'dashboard':
        return <CommandDashboardView onNavigate={setActiveTab} />;
      case 'aws':
        return <AWSConfigView providerMode="AWS" />;
      case 'gcp':
        return <AWSConfigView providerMode="GCP" />;
      case 'azure':
        return <AWSConfigView providerMode="AZURE" />;
      case 'orchestrator':
        return <MultiAgentOrchestratorView onNavigate={setActiveTab} />;
      case 'allocation':
        return <AdaptiveAllocationView />;
      case 'accuracy':
        return <AccuracyDashboardView onNavigate={setActiveTab} />;
      default:
        return <CommandDashboardView onNavigate={setActiveTab} />;
    }
  };

  return (
    <div className="flex flex-col h-screen w-full overflow-hidden bg-[#0b0e14] text-zinc-100 antialiased">
      {/* Clean Top Bar */}
      <header className="h-13 px-5 flex items-center justify-between border-b border-[#1e2433] bg-[#0f131c] shrink-0">
        <div className="flex items-center space-x-2.5">
          <div className="w-7 h-7 rounded-md bg-blue-600 flex items-center justify-center text-white">
            <Cloud className="w-4 h-4" />
          </div>
          <span className="font-semibold text-white text-sm tracking-tight">CloudOptimizer</span>
          <span className="text-xs text-zinc-500 hidden sm:inline">• AI Cloud Resource Optimization</span>
        </div>

        <div className="flex items-center space-x-2 text-xs text-zinc-400">
          <span className="w-2 h-2 rounded-full bg-emerald-500" />
          <span>Multi-Agent Engine Ready</span>
        </div>
      </header>

      {/* Main Layout */}
      <div className="flex flex-1 overflow-hidden">
        {/* Organized Sidebar */}
        <aside className="w-56 border-r border-[#1e2433] bg-[#0f131c] flex flex-col justify-between p-3 shrink-0">
          <nav className="space-y-4">
            {navSections.map((sec, sIdx) => (
              <div key={sIdx} className="space-y-1">
                {sec.heading && (
                  <div className="px-3 pt-1 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                    {sec.heading}
                  </div>
                )}
                {sec.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => setActiveTab(item.id)}
                      className={`w-full text-left px-3 py-2 rounded-md text-xs font-medium flex items-center justify-between transition-colors ${
                        isActive
                          ? 'bg-blue-600/15 text-blue-400 border border-blue-500/30'
                          : 'text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.04] border border-transparent'
                      }`}
                    >
                      <span className="flex items-center space-x-2.5 min-w-0">
                        <Icon className="w-4 h-4 shrink-0" />
                        <span className="truncate">{item.label}</span>
                      </span>
                      {item.badge && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400 border border-emerald-500/25 shrink-0">
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>

          <div className="p-3 rounded-md panel-inset text-[11px] text-zinc-500 space-y-1">
            <div className="font-medium text-zinc-300">Active Agents (4)</div>
            <div>Workload • Anomaly</div>
            <div>Resource • Cost</div>
          </div>
        </aside>

        {/* Scrollable Workspace */}
        <main className="flex-1 flex flex-col overflow-hidden">
          <ViewErrorBoundary key={activeTab}>
            <div className="flex-1 overflow-y-auto">
              <div className="w-full">{renderView()}</div>
            </div>
          </ViewErrorBoundary>
        </main>
      </div>
    </div>
  );
};

export default App;
