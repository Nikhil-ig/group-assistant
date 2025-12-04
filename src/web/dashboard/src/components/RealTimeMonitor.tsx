// import { useEffect, useRef, useState } from 'react';
// import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';

// interface LogEntry {
//     timestamp: string;
//     action: string;
//     user: string;
//     details: string;
// }

// export const RealTimeMonitor = ({ groupId }: { groupId: string }) => {
//     const [logs, setLogs] = useState<LogEntry[]>([]);
//     const wsRef = useRef<WebSocket | null>(null);

//     useEffect(() => {
//         const token = localStorage.getItem('jwt_token');
//         const ws = new WebSocket(
//             `${import.meta.env.VITE_API_URL}/ws/logs/${groupId}?token=${token}`
//         );

//         ws.onmessage = (event) => {
//             const log = JSON.parse(event.data);
//             setLogs(prev => [log, ...prev.slice(0, 49)]);
//         };

//         wsRef.current = ws;
//         return () => ws.close();
//     }, [groupId]);

//     const chartData = logs.map((log, i) => ({
//         time: new Date(log.timestamp).toLocaleTimeString(),
//         actions: log.action === 'MODERATION' ? 1 : 0,
//         messages: 1
//     })).reverse();

//     return (
//         <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
//             <div className="bg-white p-4 rounded-lg shadow">
//                 <h3 className="font-bold mb-2">Real-time Activity</h3>
//                 <ResponsiveContainer width="100%" height={200}>
//                     <LineChart data={chartData}>
//                         <XAxis dataKey="time" />
//                         <YAxis />
//                         <Tooltip />
//                         <Line type="monotone" dataKey="messages" stroke="#3b82f6" />
//                         <Line type="monotone" dataKey="actions" stroke="#ef4444" />
//                     </LineChart>
//                 </ResponsiveContainer>
//             </div>

//             <div className="bg-white p-4 rounded-lg shadow">
//                 <h3 className="font-bold mb-2">Recent Actions</h3>
//                 <div className="space-y-2 max-h-48 overflow-y-auto">
//                     {logs.map((log, i) => (
//                         <div key={i} className="text-sm p-2 border rounded">
//                             <span className="font-medium">{log.user}</span>: {log.details}
//                         </div>
//                     ))}
//                 </div>
//             </div>
//         </div>
//     );
// };