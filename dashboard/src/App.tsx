import React from 'react';
import LogStream from './components/LogStream';

function App() {
  // Mock group ID for demo
  const groupId = "123456";

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="bg-white border-b border-slate-200 px-6 py-4">
        <div className="max-w-7xl mx-auto flex justify-between items-center">
          <h1 className="text-xl font-bold text-slate-900">Bot Admin Dashboard</h1>
          <div className="flex items-center gap-4">
            <span className="text-sm text-slate-500">Group: {groupId}</span>
            <div className="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center text-blue-600 font-bold">
              A
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto py-8">
        <LogStream groupId={groupId} />
      </main>
    </div>
  );
}

export default App;
