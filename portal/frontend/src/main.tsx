import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import "./workspace.css";
import "./checker.css";
import "./auth.css";

const links = [
  ["JupyterHub", "https://jupyter.dataengineerlab.online", "Ноутбуки и PySpark"],
  ["Airflow", "https://airflow.dataengineerlab.online", "DAG и расписания"],
  ["Kafka UI", "https://kafka-admin.dataengineerlab.online", "Topics и consumer groups"],
];

function App() {
  const [token] = useState(() => location.pathname.startsWith("/invite/") ? location.pathname.split("/")[2] : "");
  const [oidcEnabled, setOidcEnabled] = useState<boolean | null>(null);
  const [authConfigError, setAuthConfigError] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [file, setFile] = useState<File>();
  const [uploading, setUploading] = useState(false);
  const [loggedIn, setLoggedIn] = useState(false);
  const [loginUser, setLoginUser] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [profile, setProfile] = useState<{username:string,links:Record<string,string>} | null>(null);
  const [activeService, setActiveService] = useState("JupyterHub");
  useEffect(() => {
    fetch("/api/auth/config", { credentials: "include" })
      .then(response => { if (!response.ok) throw new Error("auth config"); return response.json(); })
      .then(data => setOidcEnabled(data.oidc_enabled))
      .catch(() => setAuthConfigError(true));
  }, []);
  useEffect(() => {
    if (token) return;
    fetch("/api/me", { credentials: "include" })
      .then(response => response.ok ? response.json() : null)
      .then(data => {
        if (data) {
          setProfile(data);
          setLoggedIn(true);
        }
      })
      .catch(() => undefined);
  }, [token]);
  async function register(event: React.FormEvent) {
    event.preventDefault();
    const response = await fetch(`/api/invites/${token}/register`, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, password }) });
    const data = await response.json();
    if (response.ok) {
      window.location.replace("/");
      return;
    }
    setMessage(data.detail || "Ошибка регистрации");
  }
  async function upload() {
    if (!file) return;
    setUploading(true);
    setMessage(`Отправка ${file.name}...`);
    const body = new FormData(); body.append("file", file);
    try {
      const response = await fetch("/api/dags/upload", { method: "POST", credentials: "include", body });
      const data = await response.json();
      setMessage(response.ok ? `✓ DAG опубликован в Airflow: ${data.dag_id || data.filename}` : `Ошибка: ${data.detail || "не удалось опубликовать DAG"}`);
    } catch {
      setMessage("Ошибка сети: не удалось отправить файл");
    } finally {
      setUploading(false);
    }
  }
  async function login(event: React.FormEvent) {
    event.preventDefault();
    const response = await fetch("/api/login", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: loginUser, password: loginPassword }) });
    if (!response.ok) { setMessage("Неверный логин или пароль"); return; }
    setLoggedIn(true); setMessage("");
    const me = await fetch("/api/me", { credentials: "include" }); setProfile(await me.json());
  }
  if (oidcEnabled === null) return <main className="auth-shell"><section className="auth-card"><h1>{authConfigError ? "Не удалось загрузить вход" : "Загрузка…"}</h1>{authConfigError && <button onClick={() => window.location.reload()}>Повторить</button>}</section></main>;
  if (oidcEnabled && (!loggedIn || token)) return <main className="auth-shell"><section className="auth-card"><div className="auth-brand"><span className="logo">DE</span><span>DATA ENGINEERING LAB</span></div><p className="auth-kicker">STUDENT PORTAL</p><h1>Единый вход</h1><p className="auth-subtitle">Одна учётная запись для портала, Jupyter, Airflow и Kafka UI.</p><a className="upload-button" href="/api/auth/login">Войти</a><p className="auth-footnote">За новой учётной записью обратись к администратору курса.</p></section></main>;
  if (token) return <main className="auth-shell"><section className="auth-card"><div className="auth-brand"><span className="logo">DE</span><span>DATA ENGINEERING LAB</span></div><p className="auth-kicker">INVITATION</p><h1>Создай аккаунт</h1><p className="auth-subtitle">Твой доступ к Jupyter, Airflow и Kafka начинается здесь.</p><form onSubmit={register} className="auth-form"><label>Логин<input placeholder="например, studentone" value={username} onChange={e => setUsername(e.target.value)} required /></label><label>Пароль<input placeholder="Минимум 12 символов" type="password" value={password} onChange={e => setPassword(e.target.value)} minLength={12} required /></label><button type="submit">Создать аккаунт <span>→</span></button></form>{message && <p className="auth-message">{message}</p>}</section></main>;
  if (!loggedIn) return <main className="auth-shell"><section className="auth-card"><div className="auth-brand"><span className="logo">DE</span><span>DATA ENGINEERING LAB</span></div><p className="auth-kicker">STUDENT PORTAL</p><h1>С возвращением</h1><p className="auth-subtitle">Войди, чтобы продолжить работу в своём workspace.</p><form onSubmit={login} className="auth-form"><label>Логин<input placeholder="Твой логин" value={loginUser} onChange={e => setLoginUser(e.target.value)} required /></label><label>Пароль<input placeholder="Твой пароль" type="password" value={loginPassword} onChange={e => setLoginPassword(e.target.value)} required /></label><button type="submit">Войти в workspace <span>→</span></button></form>{message && <p className="auth-message">{message}</p>}<p className="auth-footnote">Используй данные, полученные по invite-ссылке.</p></section></main>;
  const activeLink = links.find(([name]) => name === activeService) || links[0];
  const activeUrl = profile?.links[activeService === "JupyterHub" ? "jupyterhub" : activeService === "Airflow" ? "airflow" : "kafka_ui"] || activeLink[1];
  return <main className="workspace-shell"><header className="workspace-header"><span className="logo">DE</span><span>Student Workspace</span><span className="workspace-user">{profile?.username}</span><button onClick={async () => { const response = await fetch("/api/logout", { method: "POST", credentials: "include" }); if (!response.ok) { setMessage("Не удалось выйти, попробуй ещё раз"); return; } const data = await response.json(); setLoggedIn(false); if (data.logout_url) window.location.assign(data.logout_url); }}>Выйти</button></header>
    <div className="workspace-layout"><nav className="workspace-sidebar" aria-label="Сервисы workspace"><p className="sidebar-title">WORKSPACE</p>{links.map(([name]) => <button className={activeService === name ? "sidebar-item active" : "sidebar-item"} aria-current={activeService === name ? "page" : undefined} onClick={() => setActiveService(name)} key={name}><span>{name === "JupyterHub" ? "▣" : name === "Airflow" ? "◈" : "◌"}</span>{name}</button>)}<button className={activeService === "DAG Checker" ? "sidebar-item active" : "sidebar-item"} aria-current={activeService === "DAG Checker" ? "page" : undefined} onClick={() => setActiveService("DAG Checker")}><span>✓</span>DAG Checker</button></nav>
      <section className="workspace-main">
        {activeService === "DAG Checker" ? <section className="checker-panel"><p className="eyebrow">AIRFLOW</p><h1>DAG Checker</h1><p>Проверь и опубликуй Python DAG в Airflow.</p><div className={file ? "file-status ready" : "file-status"}>{file ? `Файл выбран: ${file.name} (${Math.ceil(file.size / 1024)} КБ)` : "Файл ещё не выбран"}</div><p className="upload-message">{message || "Выбери .py файл, чтобы начать"}</p><div className="checker-actions"><label className="upload-button">Выбрать .py файл<input type="file" accept=".py" onChange={e => { setFile(e.target.files?.[0]); setMessage(""); }} /></label><button className="checker-button" onClick={upload} disabled={!file || uploading}>{uploading ? "Публикация..." : "Проверить и опубликовать"}</button></div></section> : <section className="service-frame"><div className="frame-toolbar"><span>{activeLink[0]}</span><a href={activeUrl}>Открыть отдельно ↗</a></div><iframe title={activeLink[0]} src={activeUrl} /></section>}
      </section></div>
  </main>;
}

createRoot(document.getElementById("root")!).render(<App />);
