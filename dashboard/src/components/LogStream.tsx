import React, { useEffect, useState, useRef, useMemo } from 'react';
import { PieChart, Pie, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import { Activity, AlertTriangle, CheckCircle, Info } from 'lucide-react';

interface LogEntry {
  id: string;
  action: string;
  timestamp: number;
  details: string;
  level: 'info' | 'warning' | 'error' | 'success';
}

const ACTION_COLORS: Record<string, string> = {
  'delete': '#ef4444',
  'warn': '#f59e0b',
  'ban': '#dc2626',
  'kick': '#ea580c',
  'config_update': '#3b82f6',
  'premium_activated': '#8b5cf6'
};

const LogStream = ({ groupId }: { groupId: string }) => {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    // In real app, get token from auth context
    const token = localStorage.getItem('auth_token');
    const ws = new WebSocket(
      `ws://localhost:8000/ws/logs/${groupId}?token=${token}`
    );
    
    ws.onmessage = (event) => {
      try {
        const newLog = JSON.parse(event.data);
        setLogs(prev => [newLog, ...prev.slice(0, 499)]); // Keep last 500
      } catch (e) {
        console.error("Failed to parse log", e);
      }
    };
    
    wsRef.current = ws;
    
    return () => ws.close();
  }, [groupId]);

  // Real-time visualization
  const chartData = useMemo(() => {
    const actions = logs.reduce((acc, log) => {
      acc[log.action] = (acc[log.action] || 0) + 1;
      return acc;
    }, {} as Record<string, number>);
    
    return Object.entries(actions).map(([action, count]) => ({
      action,
      count,
      fill: ACTION_COLORS[action] || '#94a3b8'
    }));
  }, [logs]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 p-6">
      <div className="lg:col-span-2 bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="p-4 border-b border-slate-100 flex justify-between items-center">
          <h3 className="font-semibold text-slate-800 flex items-center gap-2">
            <Activity className="w-4 h-4 text-blue-500" />
            Live Activity Feed
          </h3>
          <span className="text-xs font-mono text-slate-400">
            {wsRef.current?.readyState === 1 ? 'CONNECTED' : 'CONNECTING...'}
          </span>
        </div>
        <div className="h-[600px] overflow-y-auto p-4 space-y-3">
          {logs.map((log, i) => (
            <div key={i} className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 hover:bg-slate-100 transition-colors">
              <LogIcon level={log.level} />
              <div className="flex-1 min-w-0">
                <div className="flex justify-between items-start">
                  <span className="font-medium text-sm text-slate-900">{log.action}</span>
                  <span className="text-xs text-slate-400 font-mono">
                    {new Date(log.timestamp * 1000).toLocaleTimeString()}
                  </span>
                </div>
                <p className="text-sm text-slate-600 mt-1 break-words">{log.details}</p>
              </div>
            </div>
          ))}
          {logs.length === 0 && (
            <div className="text-center py-20 text-slate-400">
              Waiting for events...
            </div>
          )}
        </div>
      </div>
      
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
        <h3 className="font-semibold text-slate-800 mb-4">Action Distribution</h3>
        <div className="h-[300px]">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie 
                data={chartData} 
                dataKey="count" 
                nameKey="action" 
                cx="50%" 
                cy="50%" 
                innerRadius={60} 
                outerRadius={80} 
                paddingAngle={5}
              >
                {chartData.map((entry, index) => (
                  <Cell key={`cell-${index}`} fill={entry.fill} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>
        <div className="mt-4 space-y-2">
          {chartData.map(item => (
            <div key={item.action} className="flex items-center justify-between text-sm">
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 rounded-full" style={{ backgroundColor: item.fill }} />
                <span className="text-slate-600 capitalize">{item.action.replace('_', ' ')}</span>
              </div>
              <span className="font-mono font-medium">{item.count}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

const LogIcon = ({ level }: { level: string }) => {
  switch (level) {
    case 'error': return <AlertTriangle className="w-5 h-5 text-red-500 mt-0.5" />;
    case 'warning': return <AlertTriangle className="w-5 h-5 text-amber-500 mt-0.5" />;
    case 'success': return <CheckCircle className="w-5 h-5 text-green-500 mt-0.5" />;
    default: return <Info className="w-5 h-5 text-blue-500 mt-0.5" />;
  }
};

export default LogStream;
