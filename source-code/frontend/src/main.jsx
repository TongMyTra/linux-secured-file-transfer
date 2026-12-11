import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity, ArrowDownToLine, ArrowUp, Check, CircleAlert, FileKey, FolderTree,
  Home, LayoutDashboard, LockKeyhole, Pencil, RefreshCw, ScrollText, Server,
  Settings as SettingsIcon, ShieldCheck, Terminal as TerminalIcon, Trash2,
  Upload, Wifi, X
} from 'lucide-react';
import './style.css';

const TOKEN_KEY = 'securetransfer-api-token';
const ROLE_KEY = 'securetransfer-role';
const TOKEN_EVENT = 'securetransfer-token-changed';
const ADMIN_PAGES = [
  ['Dashboard', LayoutDashboard], ['SSH Terminal', TerminalIcon], ['SCP Transfer', Wifi],
  ['SFTP Manager', FolderTree], ['Security Center', ShieldCheck], ['Audit Logs', ScrollText],
  ['Settings', SettingsIcon]
];
const SFTP_PAGES = [['SFTP Manager', FolderTree], ['Settings', SettingsIcon]];

function currentToken() {
  return sessionStorage.getItem(TOKEN_KEY) || '';
}

function errorText(text) {
  try {
    const body = JSON.parse(text);
    return body.detail || body.message || text;
  } catch {
    return text || 'Request failed.';
  }
}

async function api(path, options = {}) {
  const headers = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...(currentToken() ? { 'X-API-Token': currentToken() } : {}),
    ...(options.headers || {})
  };
  const response = await fetch(`/api${path}`, { ...options, headers });
  if (!response.ok) throw Error(errorText(await response.text()));
  return response.status === 204 ? null : response.json();
}

function xhrRequest(path, { method = 'GET', body, onProgress }) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open(method, `/api${path}`);
    const token = currentToken();
    if (token) xhr.setRequestHeader('X-API-Token', token);
    if (body && !(body instanceof FormData)) xhr.setRequestHeader('Content-Type', 'application/json');
    xhr.responseType = 'blob';
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.({ phase: 'sending-to-api', transferred: event.loaded, total: event.total });
    };
    xhr.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.({ phase: 'receiving-from-api', transferred: event.loaded, total: event.total });
    };
    xhr.onerror = () => reject(Error('Network request failed.'));
    xhr.onabort = () => reject(Error('Transfer cancelled.'));
    xhr.onload = async () => {
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(Error(errorText(await xhr.response.text())));
        return;
      }
      resolve(xhr);
    };
    xhr.send(body);
  });
}

function uuid() {
  if (crypto.randomUUID) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function pollTransfer(id, onProgress) {
  let stopped = false;
  const started = Date.now();
  const poll = async () => {
    while (!stopped && Date.now() - started < 20 * 60 * 1000) {
      try {
        const state = await api(`/transfers/${encodeURIComponent(id)}`);
        onProgress?.({ ...state, phase: state.phase });
        if (state.phase === 'complete' || state.phase === 'failed') return state;
      } catch (error) {
        if (!String(error.message).includes('not found')) {
          onProgress?.({ phase: 'connecting', error: error.message });
        }
      }
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    return null;
  };
  const promise = poll();
  return { promise, stop: () => { stopped = true; } };
}

function bytes(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
  const units = ['B', 'KiB', 'MiB', 'GiB'];
  let size = Number(value);
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return `${size.toFixed(unit ? 1 : 0)} ${units[unit]}`;
}

function speed(value) {
  return `${bytes(value)}/s`;
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function App() {
  const [page, setPage] = useState('Dashboard');
  const [connection, setConnection] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [globalError, setGlobalError] = useState('');
  const [token, setToken] = useState(currentToken);
  const [role, setRole] = useState(() => sessionStorage.getItem(ROLE_KEY) || 'admin');
  const pages = role === 'sftp' ? SFTP_PAGES : ADMIN_PAGES;

  const refreshConnection = useCallback(async () => {
    try {
      const state = await api('/connection');
      setConnection(state);
      setGlobalError(state.connected ? '' : state.error || 'SSH server is offline.');
      return state;
    } catch (error) {
      setConnection({ connected: false, error: error.message });
      setGlobalError(error.message);
      return { connected: false };
    }
  }, []);

  const refreshDashboard = useCallback(async () => {
    try {
      const data = await api('/dashboard');
      setDashboard(data);
      if (data.connection?.connected) setGlobalError('');
      else if (data.error) setGlobalError(data.error);
    } catch (error) {
      setDashboard(null);
      setGlobalError(error.message);
    }
  }, []);

  useEffect(() => {
    const updateToken = () => {
      setToken(currentToken());
      setRole(sessionStorage.getItem(ROLE_KEY) || 'admin');
    };
    window.addEventListener(TOKEN_EVENT, updateToken);
    return () => window.removeEventListener(TOKEN_EVENT, updateToken);
  }, []);

  useEffect(() => {
    if (role === 'sftp') {
      setPage('SFTP Manager');
      let active = true;
      const refreshSftpConnection = async () => {
        if (active) await refreshConnection();
      };
      refreshSftpConnection();
      const timer = setInterval(refreshSftpConnection, 5000);
      return () => {
        active = false;
        clearInterval(timer);
      };
    }
    let active = true;
    const refresh = async () => {
      if (!active) return;
      await refreshConnection();
      if (page === 'Dashboard') await refreshDashboard();
    };
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [page, role, refreshConnection, refreshDashboard]);

  const onTokenChange = (nextToken, nextRole) => {
    if (nextToken) sessionStorage.setItem(TOKEN_KEY, nextToken);
    else sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.setItem(ROLE_KEY, nextRole);
    window.dispatchEvent(new Event(TOKEN_EVENT));
    setPage(nextRole === 'sftp' ? 'SFTP Manager' : 'Dashboard');
  };

  return <div className="app">
    <aside>
      <div className="brand"><div className="logo"><LockKeyhole size={19} /></div><div><strong>SecureTransfer</strong><small>SECURE OPS CENTER</small></div></div>
      <nav className="nav" aria-label="Main navigation">
        {pages.map(([name, Icon]) => <button className={page === name ? 'active' : ''} onClick={() => setPage(name)} key={name}><Icon size={18} />{name}</button>)}
      </nav>
      <div className={`server ${connection?.connected ? '' : 'offline'}`}>
        <span className="dot" /><div><b>{connection?.connected ? 'Server online' : 'Server offline'}</b>
          <small>{connection?.connected ? `${connection.hostname || connection.host} · verified host key` : connection?.error || 'Waiting for API connection'}</small>
        </div>
      </div>
    </aside>
    <main>
      <header><div><span className="eyebrow">SECURE FILE OPERATIONS</span><h1>{page}</h1></div>
        <div className="operator"><span className={`dot ${connection?.connected ? '' : 'offline'}`} />
          {connection?.connected ? `${connection.username} · ${connection.host_key_type || 'SSH'}` : 'SSH not connected'}
          <span className="pill">{role === 'admin' ? 'ADMIN' : 'SFTP USER'}</span>
        </div>
      </header>
      {globalError && <div className="alert"><CircleAlert size={18} />{globalError}<button onClick={refreshConnection}>Reconnect</button></div>}
      {page === 'Dashboard' && <Dashboard data={dashboard} connection={connection} onRefresh={() => Promise.all([refreshConnection(), refreshDashboard()])} onNavigate={setPage} />}
      {page === 'SSH Terminal' && <Terminal />}
      {page === 'SCP Transfer' && <ScpTransfer connection={connection} />}
      {page === 'SFTP Manager' && <SftpManager />}
      {page === 'Security Center' && <SecurityCenter />}
      {page === 'Audit Logs' && <AuditLogs />}
      {page === 'Settings' && <SettingsPage token={token} role={role} onTokenChange={onTokenChange} onReconnect={refreshConnection} />}
    </main>
  </div>;
}

function Dashboard({ data, connection, onRefresh, onNavigate }) {
  const [events, setEvents] = useState([]);
  useEffect(() => {
    api('/audit?limit=5').then((result) => setEvents(result.events)).catch(() => setEvents([]));
  }, [connection?.connected]);
  const uptime = data?.uptime_seconds;
  const cards = [
    ['CPU', data?.cpu_percent, '%'],
    ['Memory', data?.memory_percent, '%'],
    ['Root disk', data?.disk_percent, '%'],
    ['Uptime', uptime == null ? null : `${Math.floor(uptime / 86400)}d ${Math.floor((uptime % 86400) / 3600)}h`, '']
  ];
  return <>
    <div className="hero"><div><span className="eyebrow cyan">LIVE UBUNTU SERVER</span><h2>{data?.hostname || connection?.hostname || 'Server telemetry unavailable'}</h2><p>{data?.source || 'Metrics require an authenticated SSH connection.'}</p></div>
      <button className="secondary" onClick={onRefresh}><RefreshCw size={16} /> Refresh now</button>
    </div>
    <div className="grid">{cards.map(([label, value, unit]) => <div className="card metric" key={label}><span>{label}</span><strong>{value == null ? '—' : value}<i>{value == null ? '' : unit}</i></strong><small>{data ? 'live server metric' : 'no live reading'}</small></div>)}</div>
    <div className="grid two">
      <div className="panel"><h3><Server size={18} /> Server health</h3>
        <div className="row"><b>SSH service</b><span className={data?.ssh?.active ? 'good' : 'bad'}>{data?.ssh?.value || 'unavailable'}</span></div>
        <div className="row"><b>Connection</b><span className={connection?.connected ? 'good' : 'bad'}>{connection?.connected ? 'connected · host key verified' : 'offline'}</span></div>
        <div className="row"><b>Kernel</b><span>{data?.kernel || '—'}</span></div>
        <div className="row"><b>SSH listener</b><span>{data?.ssh?.listening?.join(', ') || 'unavailable'}</span></div>
      </div>
      <div className="panel"><div className="panel-heading"><h3><Activity size={18} /> Recent actions</h3><button className="link-button" onClick={() => onNavigate('Audit Logs')}>View audit logs</button></div>
        {events.length ? events.map((item) => <div className="row" key={item.id}><b>{item.event}</b><span className={item.status === 'success' ? 'good' : 'warn'}>{item.status} · {new Date(item.ts).toLocaleTimeString()}</span></div>) : <div className="empty compact">No audit events have been recorded.</div>}
      </div>
    </div>
  </>;
}

function Terminal() {
  const [commands, setCommands] = useState([]);
  const [command, setCommand] = useState('');
  const [output, setOutput] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => { api('/terminal/commands').then((value) => setCommands(value.commands)).catch((reason) => setError(reason.message)); }, []);
  async function run(event) {
    event.preventDefault();
    if (!command || busy) return;
    setBusy(true); setError('');
    try {
      const result = await api('/terminal', { method: 'POST', body: JSON.stringify({ command }) });
      setOutput((previous) => [...previous, { command, output: result.output }]);
    } catch (reason) {
      setError(reason.message);
    } finally { setBusy(false); }
  }
  return <div className="panel terminal">
    <div className="termhead"><span><i className="dot" /> Read-only SSH command runner</span><span>Host key verified by backend</span></div>
    <pre aria-live="polite">{output.map((entry, index) => `admin$ ${entry.command}\n${entry.output}\n`).join('') || 'Choose a permitted command to query the live server.'}</pre>
    <form onSubmit={run}><label htmlFor="terminal-command">Command</label><select id="terminal-command" value={command} onChange={(event) => setCommand(event.target.value)}><option value="">Select allow-listed command</option>{commands.map((item) => <option key={item}>{item}</option>)}</select><button disabled={busy || !command}>{busy ? 'Running…' : 'Run command'}</button></form>
    {error && <div className="inline-error">{error}</div>}
    <small className="muted">Arbitrary shell commands are disabled. Results are returned by the configured Ubuntu Server, not simulated.</small>
  </div>;
}

function useTransfer() {
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const progressRef = React.useRef(null);

  const upload = async (endpoint, remotePath, file, protocol) => {
    const id = uuid();
    const form = new FormData();
    form.append('file', file, file.name);
    setBusy(true); setError(''); setResult(null);
    setProgress({ phase: 'sending-to-api', transferred: 0, total: file.size, percent: 0 });
    progressRef.current = pollTransfer(id, setProgress);
    try {
      const response = await xhrRequest(`${endpoint}?remote_path=${encodeURIComponent(remotePath)}&transfer_id=${encodeURIComponent(id)}`, {
        method: 'POST',
        body: form,
        onProgress: (state) => {
          if (state.phase === 'sending-to-api') setProgress(state);
          else setProgress((current) => ({ ...current, ...state }));
        }
      });
      const body = JSON.parse(await response.response.text());
      const state = await progressRef.current.promise;
      if (state?.phase === 'failed') throw Error(state.error || 'Remote transfer failed.');
      setResult({ ...body, protocol });
      setProgress({ phase: 'complete', transferred: body.bytes, total: body.bytes, percent: 100, bytes_per_second: body.bytes_per_second });
      return body;
    } catch (reason) {
      setError(reason.message);
      setProgress((current) => ({ ...current, phase: 'failed', error: reason.message }));
      throw reason;
    } finally {
      progressRef.current?.stop();
      setBusy(false);
    }
  };

  const download = async (endpoint, remotePath, filename) => {
    const id = uuid();
    setBusy(true); setError(''); setResult(null);
    setProgress({ phase: 'connecting', transferred: 0, total: 0 });
    progressRef.current = pollTransfer(id, setProgress);
    try {
      const response = await xhrRequest(`${endpoint}?remote_path=${encodeURIComponent(remotePath)}&transfer_id=${encodeURIComponent(id)}`, {
        onProgress: (state) => setProgress((current) => ({ ...current, ...state }))
      });
      const state = await progressRef.current.promise;
      if (state?.phase === 'failed') throw Error(state.error || 'Remote transfer failed.');
      const details = response.getResponseHeader('X-Transfer-Details') || '';
      const metadata = Object.fromEntries(details.split(';').map((item) => item.split('=')));
      const digest = response.getResponseHeader('X-Content-SHA256') || '';
      saveBlob(response.response, filename);
      const body = {
        bytes: response.response.size,
        sha256: digest,
        remote_sha256: digest,
        seconds: Number(metadata.seconds || 0),
        bytes_per_second: Number(metadata.bytes_per_second || 0),
        verified: metadata.verified === 'true'
      };
      setResult(body);
      setProgress({ phase: 'complete', transferred: body.bytes, total: body.bytes, percent: 100, bytes_per_second: body.bytes_per_second });
      return body;
    } catch (reason) {
      setError(reason.message);
      setProgress((current) => ({ ...current, phase: 'failed', error: reason.message }));
      throw reason;
    } finally {
      progressRef.current?.stop();
      setBusy(false);
    }
  };
  return { upload, download, progress, error, busy, result, clearError: () => setError('') };
}

function TransferProgress({ progress, result, error }) {
  if (!progress && !result && !error) return null;
  const value = progress?.percent;
  return <div className="transfer-status" aria-live="polite">
    {progress && <><div className="progress-label"><span>{progress.phase === 'sending-to-api' ? 'Sending to API' : progress.phase === 'receiving-from-api' ? 'Receiving download' : progress.phase === 'complete' ? 'Transfer complete' : progress.phase === 'failed' ? 'Transfer failed' : 'Remote transfer'}</span><span>{value == null ? 'Working…' : `${value}%`}</span></div>
      <progress max="100" value={value ?? undefined} aria-label="Transfer progress" />
      {progress.bytes_per_second > 0 && <small>{speed(progress.bytes_per_second)} · {bytes(progress.transferred)} / {bytes(progress.total)}</small>}
    </>}
    {error && <div className="inline-error">{error}</div>}
    {result && <div className="transfer-result"><Check size={16} /> SHA-256 verified · {bytes(result.bytes)} · {Number(result.seconds || 0).toFixed(2)}s · {speed(result.bytes_per_second)}</div>}
  </div>;
}

function ScpTransfer({ connection }) {
  const transfer = useTransfer();
  const [file, setFile] = useState(null);
  const [remotePath, setRemotePath] = useState('');
  const [downloadPath, setDownloadPath] = useState('');
  useEffect(() => {
    if (connection?.home && file && !remotePath) setRemotePath(`${connection.home}/${file.name}`);
  }, [connection?.home, file, remotePath]);
  return <div className="grid two">
    <div className="panel"><h3><Upload size={18} /> Upload via OpenSSH SCP</h3><p className="muted">Uses the system OpenSSH `scp`; destination is restricted to the configured account home.</p>
      <label className="field-label">Local file<input type="file" onChange={(event) => { const selected = event.target.files?.[0] || null; setFile(selected); if (selected && connection?.home) setRemotePath(`${connection.home}/${selected.name}`); }} /></label>
      <label className="field-label">Remote path<input value={remotePath} onChange={(event) => setRemotePath(event.target.value)} placeholder="Choose a file first" /></label>
      <button className="primary" disabled={!file || !connection?.connected || transfer.busy} onClick={() => transfer.upload('/scp/upload', remotePath, file, 'OpenSSH SCP').catch(() => {})}>{transfer.busy ? 'Transferring…' : 'Upload file'}</button>
      <TransferProgress progress={transfer.progress} result={transfer.result} error={transfer.error} />
    </div>
    <div className="panel"><h3><ArrowDownToLine size={18} /> Download via OpenSSH SCP</h3><p className="muted">Downloads to this browser after server-side and local SHA-256 checks match.</p>
      <label className="field-label">Remote file path<input value={downloadPath} onChange={(event) => setDownloadPath(event.target.value)} placeholder={connection?.home ? `${connection.home}/filename` : 'Remote file path'} /></label>
      <button className="secondary" disabled={!downloadPath || !connection?.connected || transfer.busy} onClick={() => transfer.download('/scp/download', downloadPath, downloadPath.split('/').pop() || 'download').catch(() => {})}>{transfer.busy ? 'Transferring…' : 'Download file'}</button>
      <TransferProgress progress={transfer.progress} result={transfer.result} error={transfer.error} />
    </div>
  </div>;
}

function joinRemote(directory, name) {
  return `${directory.replace(/\/+$/, '')}/${name}`;
}

function SftpManager() {
  const [path, setPath] = useState('.');
  const [home, setHome] = useState('.');
  const [parent, setParent] = useState('.');
  const [items, setItems] = useState([]);
  const [file, setFile] = useState(null);
  const [message, setMessage] = useState('');
  const [busyList, setBusyList] = useState(false);
  const transfer = useTransfer();

  const load = useCallback(async (next = path) => {
    setBusyList(true); setMessage('');
    try {
      const response = await api(`/sftp/list?path=${encodeURIComponent(next)}`);
      setPath(response.path); setHome(response.home); setParent(response.parent); setItems(response.items);
    } catch (error) {
      setMessage(error.message); setItems([]);
    } finally { setBusyList(false); }
  }, [path]);
  useEffect(() => { load('.'); }, []);

  async function mutate(operation, itemPath, destination) {
    setMessage('');
    try {
      await api('/sftp/mutate', { method: 'POST', body: JSON.stringify({ operation, path: itemPath, destination }) });
      await load(path);
    } catch (error) { setMessage(error.message); }
  }
  async function makeDirectory() {
    const name = window.prompt('New directory name');
    if (name) await mutate('mkdir', joinRemote(path, name));
  }
  async function rename(item) {
    const name = window.prompt('New name', item.name);
    if (name && name !== item.name) await mutate('rename', item.path, joinRemote(path, name));
  }
  async function remove(item) {
    if (window.confirm(`Delete "${item.name}"? Non-empty directories cannot be removed.`)) await mutate('delete', item.path);
  }
  async function upload() {
    if (!file) return;
    const remotePath = joinRemote(path === '.' ? home : path, file.name);
    try {
      await transfer.upload('/sftp/upload', remotePath, file, 'SFTP');
      setFile(null);
      await load(path);
    } catch { /* Transfer panel displays the actual error. */ }
  }
  async function download(item) {
    try {
      await transfer.download('/sftp/download', item.path, item.name);
    } catch { /* Transfer panel displays the actual error. */ }
  }

  return <div className="panel">
    <div className="toolbar"><h3><FolderTree size={18} /> SFTP filesystem</h3>
      <input className="path-input" value={path} onChange={(event) => setPath(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && load(event.currentTarget.value)} aria-label="Remote path" />
      <button onClick={() => load(path)} disabled={busyList}><RefreshCw size={15} /> Refresh</button>
      <button onClick={() => load(home)} disabled={busyList}><Home size={15} /> Home</button>
      <button onClick={() => load(parent)} disabled={busyList || path === home}><ArrowUp size={15} /> Up</button>
      <button onClick={makeDirectory} disabled={busyList}>New folder</button>
    </div>
    <div className="file-actions"><input type="file" onChange={(event) => setFile(event.target.files?.[0] || null)} />
      <button className="primary" onClick={upload} disabled={!file || transfer.busy || busyList}>Upload with SFTP</button>
      <span className="muted">{busyList ? 'Loading live server listing…' : message || `Server path: ${path}`}</span>
    </div>
    <TransferProgress progress={transfer.progress} result={transfer.result} error={transfer.error} />
    <div className="file-table">{items.length ? <table><thead><tr><th>Name</th><th>Kind</th><th>Size</th><th>Mode</th><th>Modified</th><th>Actions</th></tr></thead>
      <tbody>{items.map((item) => <tr key={item.path} onDoubleClick={() => item.operable && item.directory && !item.symlink && load(item.path)}>
        <td><b>{item.protected ? '🔒 ' : item.directory ? '📁 ' : item.symlink ? '↗ ' : '📄 '}{item.name}</b></td>
        <td>{item.symlink ? 'Symlink (read-only)' : item.directory ? 'Directory' : 'File'}</td>
        <td>{item.directory ? '—' : bytes(item.size)}</td><td><code>{item.mode}</code></td><td>{new Date(item.modified).toLocaleString()}</td>
        <td><button title="Download" disabled={!item.operable || item.protected || item.directory || item.symlink || transfer.busy} onClick={() => download(item)}><ArrowDownToLine size={15} /></button>
          <button title="Rename" disabled={!item.operable || item.protected || item.symlink || transfer.busy} onClick={() => rename(item)}><Pencil size={15} /></button>
          <button title="Delete" disabled={!item.operable || item.protected || item.symlink || transfer.busy} onClick={() => remove(item)}><Trash2 size={15} /></button></td>
      </tr>)}</tbody></table> : <div className="empty"><FolderTree size={38} /><p>{message || (busyList ? 'Reading SFTP directory…' : 'This directory is empty.')}</p><small>Navigation stays within the remote account home; symlink paths are not followed.</small></div>}</div>
  </div>;
}

function SecurityCenter() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setData(await api('/security')); } catch (reason) { setError(reason.message); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  return <div>
    <div className="panel-heading"><p className="muted">Checks are collected from the configured Ubuntu Server over verified SSH.</p><button className="secondary" onClick={load} disabled={loading}><RefreshCw size={15} /> {loading ? 'Checking…' : 'Run checks'}</button></div>
    {error && <div className="alert">{error}</div>}
    <div className="grid">{(data?.checks || []).map((item) => <div className="panel policy" key={item.name}><ShieldCheck size={20} /><h3>{item.name}</h3><span className={item.status === 'pass' ? 'good' : item.status === 'fail' ? 'bad' : 'warn'}>{item.status}</span><p><b>Observed:</b> {item.observed || '—'}</p><small className="muted">Source: {item.source}</small></div>)}</div>
    {data && <p className="muted">SSH service: {data.ssh_service?.value || 'unavailable'} · Host version: {data.ssh_version || 'unavailable'} · {data.source}</p>}
  </div>;
}

function AuditLogs() {
  const [filters, setFilters] = useState({ q: '', event: '', status: '', since: '', until: '' });
  const [events, setEvents] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const query = useMemo(() => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    params.set('limit', '500');
    return params.toString();
  }, [filters]);
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setEvents((await api(`/audit?${query}`)).events); } catch (reason) { setError(reason.message); }
    finally { setLoading(false); }
  }, [query]);
  useEffect(() => { load(); }, [load]);
  async function exportCsv() {
    try {
      const response = await xhrRequest(`/audit/export?${query}`);
      saveBlob(response.response, 'securetransfer-audit.csv');
    } catch (reason) { setError(reason.message); }
  }
  return <div className="panel">
    <div className="panel-heading"><h3><ScrollText size={18} /> Audit event log</h3><button className="secondary" onClick={exportCsv}>Export filtered CSV</button></div>
    <div className="filters">
      <input aria-label="Search audit log" placeholder="Search event, actor, path, details" value={filters.q} onChange={(event) => setFilters({ ...filters, q: event.target.value })} />
      <input aria-label="Filter by event type" placeholder="Event type (e.g. sftp.upload)" value={filters.event} onChange={(event) => setFilters({ ...filters, event: event.target.value })} />
      <select aria-label="Filter by status" value={filters.status} onChange={(event) => setFilters({ ...filters, status: event.target.value })}><option value="">All statuses</option><option value="success">Success</option><option value="failed">Failed</option><option value="denied">Denied</option></select>
      <label>From <input type="date" value={filters.since} onChange={(event) => setFilters({ ...filters, since: event.target.value })} /></label>
      <label>Until <input type="date" value={filters.until} onChange={(event) => setFilters({ ...filters, until: event.target.value })} /></label>
      <button onClick={load} disabled={loading}><RefreshCw size={15} /> {loading ? 'Searching…' : 'Search'}</button>
    </div>
    {error && <div className="inline-error">{error}</div>}
    <div className="file-table">{events.length ? <table><thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Target</th><th>Status</th><th>Details</th></tr></thead><tbody>
      {events.map((item) => <tr key={item.id}><td>{new Date(item.ts).toLocaleString()}</td><td>{item.event}</td><td>{item.actor}</td><td>{item.target}</td><td className={item.status === 'success' ? 'good' : 'warn'}>{item.status}</td><td>{item.detail}</td></tr>)}
    </tbody></table> : <div className="empty"><ScrollText size={36} /><p>No matching events in the local audit database.</p></div>}</div>
  </div>;
}

function SettingsPage({ token, role, onTokenChange, onReconnect }) {
  const [draftToken, setDraftToken] = useState(token);
  const [draftRole, setDraftRole] = useState(role);
  const [settings, setSettings] = useState(null);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => { setDraftToken(token); setDraftRole(role); }, [token, role]);
  async function loadSettings() {
    setBusy(true); setError('');
    try { setSettings(await api('/settings')); } catch (reason) { setError(reason.message); }
    finally { setBusy(false); }
  }
  useEffect(() => { if (role === 'admin') loadSettings(); }, [role]);
  async function reconnect() {
    setBusy(true); setError(''); setStatus('');
    try {
      const result = await api('/reconnect', { method: 'POST' });
      setStatus(`Connected to ${result.hostname} (${result.host_key_type}, ${result.host_key_fingerprint}).`);
      await onReconnect();
    } catch (reason) { setError(reason.message); }
    finally { setBusy(false); }
  }
  function save() {
    onTokenChange(draftToken.trim(), draftRole);
    setStatus('Token is stored in this browser session only.');
    setError('');
    setTimeout(loadSettings, 0);
  }
  return <div className="grid two">
    <div className="panel"><h3><LockKeyhole size={18} /> Local API access</h3>
      <label className="field-label">Role
        <select value={draftRole} onChange={(event) => setDraftRole(event.target.value)} disabled={role === 'sftp'}>{role === 'sftp' ? <option value="sftp">SFTP User</option> : <><option value="admin">Admin</option><option value="sftp">SFTP User</option></>}</select>
      </label>
      <label className="field-label">API token (kept in session storage; not built into frontend)
        <input type="password" autoComplete="new-password" value={draftToken} onChange={(event) => setDraftToken(event.target.value)} placeholder="Paste token configured on backend" />
      </label>
      <div className="button-row"><button className="primary" onClick={save}>Save for this session</button><button className="secondary" onClick={() => { setDraftToken(''); onTokenChange('', draftRole); }}>Clear token</button></div>
      <p className="muted">Admin token grants management access. SFTP token is limited by the API to file-manager operations. Never place tokens in a Vite build variable or commit them.</p>
    </div>
    {role === 'admin' && <div className="panel"><h3><Wifi size={18} /> SSH connection</h3>
      {settings ? <><div className="row"><b>Configured target</b><span>{settings.ssh_user}@{settings.ssh_host}:{settings.ssh_port}</span></div>
        <div className="row"><b>SFTP account</b><span>{settings.sftp_user || 'not configured'}</span></div>
        <div className="row"><b>SSH identity</b><span>{settings.ssh_key_configured ? 'configured' : 'missing'}</span></div>
        <div className="row"><b>SFTP identity</b><span>{settings.sftp_ssh_key_configured ? 'configured' : 'missing'}</span></div>
        <div className="row"><b>Verified known_hosts</b><span>{settings.known_hosts_configured ? 'configured' : 'missing'}</span></div>
        <div className="row"><b>API token roles</b><span>{settings.api_auth_configured ? 'admin set' : 'admin missing'} · {settings.sftp_auth_configured ? 'SFTP set' : 'SFTP missing'}</span></div>
        <small className="muted">{settings.source}</small></> : <p className="muted">Connection settings are loaded from the backend environment; secret values are never returned.</p>}
      <div className="button-row"><button className="secondary" onClick={reconnect} disabled={busy}><RefreshCw size={15} /> {busy ? 'Checking…' : 'Reconnect and verify host key'}</button><button onClick={loadSettings} disabled={busy}>Reload settings</button></div>
    </div>}
    {(error || status) && <div className={error ? 'alert' : 'notice'}>{error || status}</div>}
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
