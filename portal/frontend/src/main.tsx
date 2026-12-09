import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import "./workspace.css";

const links = [
  ["JupyterHub", "https://jupyter.dataengineerlab.online", "Ноутбуки и PySpark"],
  ["Airflow", "https://airflow.dataengineerlab.online", "DAG и расписания"],
  ["Kafka UI", "https://kafka-admin.dataengineerlab.online", "Topics и consumer groups"],
];

function App() {
  const [token] = useState(() => location.pathname.startsWith("/invite/") ? location.pathname.split("/")[2] : "");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [file, setFile] = useState<File>();
  const [loggedIn, setLoggedIn] = useState(false);
  const [loginUser, setLoginUser] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [profile, setProfile] = useState<{username:string,links:Record<string,string>} | null>(null);
  const [activeService, setActiveService] = useState("JupyterHub");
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
    const body = new FormData(); body.append("file", file);
    const response = await fetch("/api/dags/upload", { method: "POST", credentials: "include", body });
    const data = await response.json(); setMessage(response.ok ? `DAG опубликован в Airflow: ${data.filename}` : data.detail || "Ошибка публикации");
  }
  async function login(event: React.FormEvent) {
    event.preventDefault();
    const response = await fetch("/api/login", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: loginUser, password: loginPassword }) });
    if (!response.ok) { setMessage("Неверный логин или пароль"); return; }
    setLoggedIn(true); setMessage("");
    const me = await fetch("/api/me", { credentials: "include" }); setProfile(await me.json());
  }
  if (token) return <main className="shell"><section className="hero"><p className="eyebrow">DATA ENGINEERING LAB</p><h1>Создай аккаунт</h1><p>Ссылка одноразовая. После регистрации получишь доступ к учебным сервисам.</p><form onSubmit={register} className="form"><input placeholder="Логин" value={username} onChange={e => setUsername(e.target.value)} required /><input placeholder="Пароль (12+ символов)" type="password" value={password} onChange={e => setPassword(e.target.value)} minLength={12} required /><button type="submit">Зарегистрироваться</button></form><p>{message}</p></section></main>;
  if (!loggedIn) return <main className="shell"><section className="hero"><p className="eyebrow">DATA ENGINEERING LAB</p><h1>Войти в кабинет</h1><form onSubmit={login} className="form"><input placeholder="Логин" value={loginUser} onChange={e => setLoginUser(e.target.value)} required /><input placeholder="Пароль" type="password" value={loginPassword} onChange={e => setLoginPassword(e.target.value)} required /><button type="submit">Войти</button></form><p>{message}</p></section></main>;
  const activeLink = links.find(([name]) => name === activeService) || links[0];
  const activeUrl = profile?.links[activeService === "JupyterHub" ? "jupyterhub" : activeService === "Airflow" ? "airflow" : "kafka_ui"] || activeLink[1];
  return <main className="shell"><header><span className="logo">DE</span><span>Student Portal</span><button onClick={() => { setLoggedIn(false); fetch("/api/logout", { method: "POST", credentials: "include" }); }}>Выйти</button></header>
    <section className="hero"><p className="eyebrow">DATA ENGINEERING LAB</p><h1>Твоё рабочее пространство</h1><p>Запускай ноутбуки, изучай потоки Kafka и проверяй DAG в одном кабинете.</p></section>
    <nav className="workspace-tabs" aria-label="Сервисы">{links.map(([name]) => <button className={activeService === name ? "workspace-tab active" : "workspace-tab"} onClick={() => setActiveService(name)} key={name}>{name}</button>)}</nav>
    <section className="workspace-panel"><div><p className="eyebrow">ACTIVE SERVICE</p><h2>{activeLink[0]}</h2><p>{activeLink[2]}</p></div><a className="open-service" href={activeUrl}>Открыть сервис ↗</a></section>
    <section className="grid">{links.map(([name, url, text]) => <a className="card" href={profile?.links[name === "JupyterHub" ? "jupyterhub" : name === "Airflow" ? "airflow" : "kafka_ui"] || url} key={name}><span className="card-icon">↗</span><h2>{name}</h2><p>{text}</p><small>Открыть сервис</small></a>)}</section>
    <section className="upload"><div><p className="eyebrow">AIRFLOW</p><h2>Проверить DAG</h2><p>Загрузи Python-файл. Портал проверит синтаксис до публикации.</p><p>{message}</p></div><label className="upload-button">Выбрать .py файл<input type="file" accept=".py" onChange={e => setFile(e.target.files?.[0])} /></label><button onClick={upload}>Проверить</button></section>
  </main>;
}

createRoot(document.getElementById("root")!).render(<App />);
