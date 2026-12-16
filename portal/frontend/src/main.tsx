import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { sparkUiUrl } from "./spark-ui";
import { ClickHouseConsole } from "./ClickHouseConsole";
import { Theory } from "./Theory";
import "./styles.css";
import "./workspace.css";
import "./checker.css";
import "./auth.css";

const links = [
  ["JupyterHub", "https://jupyter.dataengineerlab.online", "Ноутбуки и PySpark"],
  ["Spark UI", "about:blank", "Задания и стадии Spark"],
  ["Airflow", "https://airflow.dataengineerlab.online", "DAG и расписания"],
  ["ClickHouse", "about:blank", "SQL-консоль"],
  ["Теория", "about:blank", "Материалы курса"],
];

function ServiceIcon({ name }: { name: string }) {
  const icons: Record<string, string> = {
    JupyterHub: "◉",
    "Spark UI": "ϟ",
    Airflow: "✈",
    ClickHouse: "▥",
    "Теория": "▤",
  };
  const classes: Record<string, string> = { JupyterHub: "jupyterhub", "Spark UI": "spark", Airflow: "airflow", ClickHouse: "clickhouse", "Теория": "theory" };
  return <span className={`service-icon service-icon-${classes[name]}`} aria-hidden="true">{icons[name]}</span>;
}

function apiError(response: Response, data: any, registration = false) {
  if (response.status === 409) return "Этот логин уже занят. Выберите другой.";
  if (response.status === 422) return registration
    ? "Логин: 3–32 символа, латинские буквы, цифры, точка и подчёркивание; первый символ — буква."
    : "Проверьте введённые данные.";
  if (typeof data?.detail === "string") return data.detail;
  return "Не удалось выполнить операцию. Попробуйте ещё раз.";
}

function App() {
  const [token] = useState(() => location.pathname.startsWith("/invite/") ? location.pathname.split("/")[2] : "");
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
    setMessage(apiError(response, data, true));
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
  if (token) return <main className="auth-shell"><section className="auth-card"><div className="auth-brand"><span className="logo">DE</span><span>DATA ENGINEERING LAB</span></div><p className="auth-kicker">INVITATION</p><h1>Создай аккаунт</h1><p className="auth-subtitle">Твой доступ к Jupyter, Airflow и Kafka начинается здесь.</p><form onSubmit={register} className="auth-form"><label>Логин<input placeholder="например, Student.One_1" value={username} onChange={e => setUsername(e.target.value)} pattern="[A-Za-z][A-Za-z0-9._]{2,31}" title="3–32 символа: латинские буквы, цифры, точка и подчёркивание; первый символ — буква" required /></label><label>Пароль<input placeholder="Минимум 12 символов" type="password" value={password} onChange={e => setPassword(e.target.value)} minLength={12} required /></label><button type="submit">Создать аккаунт <span>→</span></button></form>{message && <p className="auth-message" role="alert">{message}</p>}</section></main>;
  if (!loggedIn) return <main className="auth-shell"><section className="auth-card"><div className="auth-brand"><span className="logo">DE</span><span>DATA ENGINEERING LAB</span></div><p className="auth-kicker">STUDENT PORTAL</p><h1>С возвращением</h1><p className="auth-subtitle">Войди, чтобы продолжить работу в своём workspace.</p><form onSubmit={login} className="auth-form"><label>Логин<input placeholder="Твой логин" value={loginUser} onChange={e => setLoginUser(e.target.value)} required /></label><label>Пароль<input placeholder="Твой пароль" type="password" value={loginPassword} onChange={e => setLoginPassword(e.target.value)} required /></label><button type="submit">Войти в workspace <span>→</span></button></form>{message && <p className="auth-message">{message}</p>}<p className="auth-footnote">Используй данные, полученные по invite-ссылке.</p></section></main>;
  const activeLink = links.find(([name]) => name === activeService) || links[0];
  const activeUrl = activeService === "Spark UI"
    ? sparkUiUrl(profile?.username)
    : profile?.links[activeService === "JupyterHub" ? "jupyterhub" : "airflow"] || activeLink[1];
  return <main className="workspace-shell"><header className="workspace-header"><span className="logo">DE</span><span>Student Workspace</span><span className="workspace-user">{profile?.username}</span><button onClick={() => { setLoggedIn(false); fetch("/api/logout", { method: "POST", credentials: "include" }); }}>Выйти</button></header>
    <div className="workspace-layout"><nav className="workspace-sidebar" aria-label="Сервисы workspace"><p className="sidebar-title">WORKSPACE</p>{links.map(([name]) => <button className={activeService === name ? "sidebar-item active" : "sidebar-item"} aria-current={activeService === name ? "page" : undefined} onClick={() => setActiveService(name)} key={name}><ServiceIcon name={name} />{name}</button>)}<button className={activeService === "DAG Checker" ? "sidebar-item active" : "sidebar-item"} aria-current={activeService === "DAG Checker" ? "page" : undefined} onClick={() => setActiveService("DAG Checker")}><span className="service-icon" aria-hidden="true">✓</span>DAG Checker</button></nav>
      <section className="workspace-main">
        {activeService === "Теория" ? <Theory /> : activeService === "ClickHouse" ? (profile && <ClickHouseConsole key={profile.username} username={profile.username} />) : <>
        {activeService === "DAG Checker" ? <section className="checker-panel"><p className="eyebrow">AIRFLOW</p><h1>DAG Checker</h1><p>Проверь и опубликуй Python DAG в Airflow.</p><div className={file ? "file-status ready" : "file-status"}>{file ? `Файл выбран: ${file.name} (${Math.ceil(file.size / 1024)} КБ)` : "Файл ещё не выбран"}</div><p className="upload-message">{message || "Выбери .py файл, чтобы начать"}</p><div className="checker-actions"><label className="upload-button">Выбрать .py файл<input type="file" accept=".py" onChange={e => { setFile(e.target.files?.[0]); setMessage(""); }} /></label><button className="checker-button" onClick={upload} disabled={!file || uploading}>{uploading ? "Публикация..." : "Проверить и опубликовать"}</button></div></section> : <section className="service-frame"><div className="frame-toolbar"><span>{activeLink[0]}</span><a href={activeUrl}>Открыть отдельно ↗</a></div><iframe title={activeLink[0]} src={activeUrl} /></section>}
        </>}
      </section></div>
  </main>;
}

createRoot(document.getElementById("root")!).render(<App />);
