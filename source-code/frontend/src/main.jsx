import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, ArrowDownToLine, ArrowUp, FileKey, FolderTree, Home, LayoutDashboard, LockKeyhole, Pencil, RefreshCw, ScrollText, Server, ShieldCheck, Terminal as TerminalIcon, Trash2, Upload, Wifi } from 'lucide-react';
import './style.css';

const pages = [['Dashboard', LayoutDashboard], ['SSH Terminal', TerminalIcon], ['SCP Transfer', Wifi], ['SFTP Manager', FolderTree], ['Security Center', ShieldCheck], ['Audit Logs', ScrollText]];

async function api(path, options = {}) {
  const headers = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...(import.meta.env.VITE_API_TOKEN ? { 'X-API-Token': import.meta.env.VITE_API_TOKEN } : {}),
    ...(options.headers || {})
  };
  const response = await fetch('/api' + path, { ...options, headers });
  if (!response.ok) throw Error(await response.text());
  return response.json();
}

function App() {
  const [page, setPage] = useState('Dashboard');
  const [data, setData] = useState(null);
  const [connection, setConnection] = useState(null);
  const [error, setError] = useState('');
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    api('/connection').then(setConnection).catch((e) => setConnection({ connected: false, error: e.message }));
    api('/dashboard').then(setData).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!demo) return undefined;
    let index = 0;
    const timer = setInterval(() => {
      index += 1;
      if (index >= pages.length) {
        clearInterval(timer);
        setDemo(false);
      } else {
        setPage(pages[index][0]);
      }
    }, 50000);
    return () => clearInterval(timer);
  }, [demo]);

  const startDemo = () => { setPage('Dashboard'); setDemo(false); setTimeout(() => setDemo(true), 0); };
  return <div className="app">
    <aside>
      <div className="brand"><div className="logo"><LockKeyhole /></div><div><strong>SecureTransfer</strong><small>SECURE OPS CENTER</small></div></div>
      <div className="nav">{pages.map(([name, Icon]) => <button className={page === name ? 'active' : ''} onClick={() => setPage(name)} key={name}><Icon size={18} />{name}</button>)}</div>
      <div className="server">{connection?.connected ? <><span className="dot" /><div><b>Server online</b><small>SSH connection verified</small></div></> : <><span className="dot offline" /><div><b>Server not connected</b><small>{connection?.error || 'Checking connection…'}</small></div></>}</div>
    </aside>
    <main>
      <header><div><span className="eyebrow">SECURE FILE OPERATIONS</span><h1>{page}</h1></div><div className="operator">{demo && <span className="pill">DEMO RUNNING</span>} {connection?.connected ? <><span className="dot" /> {connection.username} <span className="pill">ED25519</span></> : <span className="muted">SSH not connected</span>}</div></header>
      {error && <div className="alert">Backend unavailable: {error}. Configure .env and start FastAPI.</div>}
      {page === 'Dashboard' && <Dashboard data={data} onStartDemo={startDemo} />}
      {page === 'SSH Terminal' && <Terminal />}
      {page === 'SCP Transfer' && <Transfer connection={connection} />}
      {page === 'SFTP Manager' && <Sftp />}
      {page === 'Security Center' && <Security />}
      {page === 'Audit Logs' && <Audit />}
    </main>
  </div>;
}

function Dashboard({ data, onStartDemo }) {
  const cards = [['CPU', data?.cpu_percent ?? '—', '%'], ['Memory', data?.memory_percent ?? '—', '%'], ['Disk', data?.disk_percent ?? '—', '%'], ['Uptime', data ? `${Math.floor(data.uptime_seconds / 3600)}h` : '—', '']];
  return <><div className="hero"><div><span className="eyebrow cyan">LIVE TELEMETRY</span><h2>Operational overview</h2><p>Real-time signals from the connected Linux host.</p></div><div className="status"><span className="dot" /> SSH {data?.ssh?.value || 'not connected'}</div></div><div className="grid">{cards.map(([label, value, unit]) => <div className="card metric" key={label}><span>{label}</span><strong>{value}<i>{unit}</i></strong><small>live host metric</small></div>)}</div><div className="grid two"><div className="panel"><h3><Server size={18} /> Service health</h3><div className="row"><b>OpenSSH daemon</b><span className={data?.ssh?.active ? 'good' : 'bad'}>{data?.ssh?.value || 'unknown'}</span></div><div className="row"><b>Telemetry source</b><span>{data?.security_source || 'not connected'}</span></div></div><div className="panel"><h3><Activity size={18} /> Demo flow</h3><p className="muted">Each step uses live API/SSH/SFTP data and advances every 50 seconds.</p><button className="primary" onClick={onStartDemo}>Start 5-minute demo</button></div></div></>;
}

function Terminal() {
  const [command, setCommand] = useState('whoami'); const [output, setOutput] = useState('SecureTransfer remote shell\n$ '); const [busy, setBusy] = useState(false);
  async function run(event) { event.preventDefault(); setBusy(true); try { const result = await api('/terminal', { method: 'POST', body: JSON.stringify({ command }) }); setOutput((value) => `${value} ${command}\n${result.output}\n$ `); } catch (e) { setOutput((value) => `${value} ${command}\n[ERROR] ${e.message}\n$ `); } finally { setBusy(false); } }
  return <div className="panel terminal"><div className="termhead"><span><i className="dot" /> SSH session · host-key verified</span><span>ED25519 · encrypted</span></div><pre>{output}</pre><form onSubmit={run}><span>$</span><input value={command} onChange={(e) => setCommand(e.target.value)} aria-label="command" /><button disabled={busy}>{busy ? '...' : 'Run'}</button></form><small className="muted">Allow-list: whoami, hostname, uptime, id, pwd, df -h, free -h, systemctl is-active ssh, sshd -T</small></div>;
}

function Transfer({ connection }) {
  const [file, setFile] = useState(null); const [result, setResult] = useState('waiting for transfer'); const [busy, setBusy] = useState(false);
  async function send() { if (!file || !connection?.home) return; setBusy(true); const form = new FormData(); form.append('file', file); try { const response = await api(`/scp/upload?remote_path=${encodeURIComponent(`${connection.home}/${file.name}`)}`, { method: 'POST', body: form }); setResult(`${response.sha256} · ${response.protocol}`); } catch (e) { setResult(`ERROR: ${e.message}`); } finally { setBusy(false); } }
  return <div className="grid two"><div className="panel drop"><Upload size={34} /><h3>Upload with SCP</h3><p className="muted">{file ? file.name : 'Select a file to transfer over SSH.'}</p><input type="file" onChange={(e) => setFile(e.target.files[0])} /><button className="primary" onClick={send} disabled={!file || !connection?.connected || busy}>{busy ? 'Transferring…' : 'Transfer file'}</button></div><div className="panel"><h3><FileKey size={18} /> Integrity contract</h3><p className="muted">SHA-256 is calculated locally and verified on the remote host.</p><div className="hash">SHA-256 <strong>{result}</strong></div></div></div>;
}

function Sftp() {
  const [path, setPath] = useState('.'); const [home, setHome] = useState('.'); const [parent, setParent] = useState('.'); const [items, setItems] = useState([]); const [file, setFile] = useState(null); const [message, setMessage] = useState('Connecting to SFTP…'); const [busy, setBusy] = useState(false);
  async function load(next = path) { setBusy(true); try { const response = await api(`/sftp/list?path=${encodeURIComponent(next)}`); setPath(response.path); setHome(response.home); setParent(response.parent); setItems(response.items); setMessage('Live remote listing'); } catch (e) { setMessage(`SFTP error: ${e.message}`); setItems([]); } finally { setBusy(false); } }
  useEffect(() => { load('.'); }, []);
  async function mutate(operation, itemPath, destination) { try { await api('/sftp/mutate', { method: 'POST', body: JSON.stringify({ operation, path: itemPath, destination }) }); await load(path); } catch (e) { setMessage(`SFTP error: ${e.message}`); } }
  async function mkdir() { const name = prompt('Folder name'); if (name) await mutate('mkdir', `${path}/${name}`); }
  async function rename(item) { const name = prompt('New name', item.name); if (name) await mutate('rename', item.path, `${path}/${name}`); }
  async function remove(item) { if (confirm(`Delete ${item.name}?`)) await mutate('delete', item.path); }
  async function download(item) { try { const headers = import.meta.env.VITE_API_TOKEN ? { 'X-API-Token': import.meta.env.VITE_API_TOKEN } : {}; const response = await fetch(`/api/sftp/download?remote_path=${encodeURIComponent(item.path)}`, { headers }); if (!response.ok) throw Error(await response.text()); const blob = await response.blob(); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = item.name; anchor.click(); URL.revokeObjectURL(url); } catch (e) { setMessage(`Download error: ${e.message}`); } }
  async function upload() { if (!file) return; try { const form = new FormData(); form.append('file', file); await api(`/sftp/upload?remote_path=${encodeURIComponent(`${path}/${file.name}`)}`, { method: 'POST', body: form }); setFile(null); await load(path); } catch (e) { setMessage(`Upload error: ${e.message}`); } }
  return <div className="panel"><div className="toolbar"><h3><FolderTree size={18} /> Remote filesystem</h3><input className="path-input" value={path} onChange={(e) => setPath(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load(e.currentTarget.value)} aria-label="remote path" /><button onClick={() => load(path)} disabled={busy}><RefreshCw size={15} /> Refresh</button><button onClick={() => load(home)}><Home size={15} /> Home</button><button onClick={() => load(parent)} disabled={path === home}><ArrowUp size={15} /> Up</button><button onClick={mkdir}>New folder</button></div><div className="file-actions"><input type="file" onChange={(e) => setFile(e.target.files[0])} /><button className="primary" onClick={upload} disabled={!file || busy}>Upload</button><span className="muted">{message}</span></div><div className="file-table">{items.length ? <table><thead><tr><th>Name</th><th>Size</th><th>Permissions</th><th>Modified</th><th>Actions</th></tr></thead><tbody>{items.map((item) => <tr key={item.path} onDoubleClick={() => item.directory && load(item.path)}><td><b>{item.protected ? '🔒 ' : item.directory ? '📁 ' : '📄 '}{item.name}</b></td><td>{item.directory ? '—' : `${item.size} B`}</td><td><code>{item.mode}</code></td><td>{new Date(item.modified).toLocaleString()}</td><td><button title={item.protected ? 'Protected file' : 'Download'} disabled={item.protected || item.directory} onClick={() => download(item)}><ArrowDownToLine size={15} /></button><button title="Rename" disabled={item.protected} onClick={() => rename(item)}><Pencil size={15} /></button><button title="Delete" disabled={item.protected} onClick={() => remove(item)}><Trash2 size={15} /></button></td></tr>)}</tbody></table> : <div className="empty"><FolderTree size={38} /><p>{message}</p><small>Double-click a folder to open it. Parent navigation is limited to the SFTP home.</small></div>}</div></div>;
}

function Security() { const [data, setData] = useState(null); const [error, setError] = useState(''); useEffect(() => { api('/security').then(setData).catch((e) => setError(e.message)); }, []); return error ? <div className="alert">Security Center error: {error}</div> : <div className="grid">{(data?.checks || []).map((item) => <div className="panel policy" key={item.name}><ShieldCheck size={20} /><h3>{item.name}</h3><span className={item.status === 'pass' ? 'good' : item.status === 'fail' ? 'bad' : 'warn'}>{item.status}</span><p className="muted">Source: {item.source}</p></div>)}</div>; }

function Audit() { const [data, setData] = useState(null); const [error, setError] = useState(''); useEffect(() => { api('/audit').then(setData).catch((e) => setError(e.message)); }, []); if (error) return <div className="alert">Audit Logs error: {error}</div>; return <div className="panel"><h3><ScrollText size={18} /> Security event stream</h3>{data?.events?.length ? <table><thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Status</th><th>Detail</th></tr></thead><tbody>{data.events.map((item) => <tr key={item.id}><td>{new Date(item.ts).toLocaleString()}</td><td>{item.event}</td><td>{item.actor}</td><td className={item.status === 'success' ? 'good' : 'bad'}>{item.status}</td><td>{item.detail}</td></tr>)}</tbody></table> : <div className="empty"><ScrollText size={38} /><p>No events recorded yet.</p><small>Actions are appended to SQLite audit storage.</small></div>}</div>; }

createRoot(document.getElementById('root')).render(<App />);
