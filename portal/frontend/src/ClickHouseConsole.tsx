import React, { useState } from "react";
import "./clickhouse.css";

type QueryResult = {
  meta?: { name: string; type?: string }[];
  data?: Record<string, unknown>[];
  rows?: number;
  rows_before_limit_at_least?: number;
  truncated?: boolean;
  statistics?: { elapsed?: number };
  text?: string;
};

function cell(value: unknown): string {
  return value == null ? "NULL" : typeof value === "object" ? JSON.stringify(value) : String(value);
}

export function ClickHouseConsole({ username }: { username: string }) {
  const [sql, setSql] = useState("SELECT currentDatabase(), version();");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  async function run() {
    if (running || !sql.trim()) return;
    setRunning(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch("/api/clickhouse/query", {
        method: "POST", credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : "Не удалось выполнить запрос");
      }
      setResult(data.result && typeof data.result === "object" && !Array.isArray(data.result)
        ? data.result : { text: JSON.stringify(data.result) });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ошибка сети");
    } finally {
      setRunning(false);
    }
  }

  return <section className="clickhouse-panel">
    <h1>ClickHouse</h1>
    <p>База по умолчанию: <code>student_{username}</code></p>
    <p className="sql-note">Общий аккаунт имеет доступ ко всем базам. Запросы изменения данных выполняются сразу.</p>
    <label htmlFor="clickhouse-sql">SQL — один запрос за запуск</label>
    <textarea id="clickhouse-sql" value={sql} onChange={event => setSql(event.target.value)}
      spellCheck={false} maxLength={32768} disabled={running}
      onKeyDown={event => { if ((event.ctrlKey || event.metaKey) && event.key === "Enter") { event.preventDefault(); void run(); } }} />
    <div className="sql-actions"><button onClick={() => void run()} disabled={running || !sql.trim()}>
      {running ? "Выполняется…" : "Выполнить SQL"}
    </button><span>Ctrl/Cmd + Enter · по умолчанию до 1000 строк, 10 секунд</span></div>
    {error && <pre className="sql-error" role="alert">{error}</pre>}
    <div aria-live="polite">{result && <>
      <p>{result.rows !== undefined ? `Получено строк: ${result.rows}` : "Запрос выполнен"}
        {result.statistics?.elapsed !== undefined && ` · ${result.statistics.elapsed.toFixed(3)} с`}</p>
      {(result.truncated || result.rows_before_limit_at_least !== undefined) && <p>Результат может быть ограничен. Используй LIMIT для просмотра частями.</p>}
      {Array.isArray(result.meta) && Array.isArray(result.data) ? <div className="sql-results"><table>
        <thead><tr>{result.meta.map((column, index) => <th key={index} title={column.type}>{column.name}</th>)}</tr></thead>
        <tbody>{result.data.map((row, index) => <tr key={index}>{result.meta!.map((column, col) => <td key={col}>{cell(row[column.name])}</td>)}</tr>)}</tbody>
      </table></div> : <pre className="sql-output">{result.text ?? JSON.stringify(result, null, 2)}</pre>}
    </>}</div>
  </section>;
}
