import { useEffect, useState } from "react";
import { marked } from "marked";

const lessons = [
  ["README.md", "О программе"],
  ["01-kafka-avro.md", "Kafka и Avro"],
  ["02-clickhouse-streaming.md", "ClickHouse Streaming"],
  ["03-data-quality.md", "Качество данных"],
  ["04-business-marts.md", "Бизнес-витрины"],
  ["05-clickhouse-storage.md", "Хранение в ClickHouse"],
  ["06-airflow-s3.md", "Airflow и S3"],
  ["07-spark-streaming.md", "Spark Streaming"],
  ["08-stateful-processing.md", "Stateful Processing"],
  ["09-checkpoint-recovery.md", "Checkpoint и Recovery"],
  ["10-reconciliation-latency.md", "Reconciliation и Latency"],
  ["streaming_lab_assignment_v3.md", "Практическое задание v3"],
] as const;

export function Theory() {
  const [selected, setSelected] = useState<string>(lessons[0][0]);
  const [content, setContent] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setContent("");
    fetch(`/theory/${selected}`)
      .then(response => response.ok ? response.text() : Promise.reject(new Error("Материал не найден")))
      .then(setContent)
      .catch(error => setError(error.message));
  }, [selected]);

  return <section className="theory-panel">
    <div className="theory-heading">
      <p className="eyebrow">DATA ENGINEERING LAB</p>
      <h1>Теория</h1>
      <p>Материалы курса по потоковой обработке, качеству данных и оркестрации.</p>
    </div>
    <div className="theory-layout">
      <nav className="theory-nav" aria-label="Разделы теории">
        {lessons.map(([file, title], index) => <button key={file} className={selected === file ? "theory-link active" : "theory-link"} onClick={() => { setSelected(file); setError(""); }}><span>{index === 0 ? "⌂" : String(index).padStart(2, "0")}</span>{title}</button>)}
      </nav>
      <article className="theory-content" aria-live="polite">{error ? <p>{error}</p> : <div className="markdown-body" dangerouslySetInnerHTML={{ __html: marked.parse(content, { async: false }) as string }} />}</article>
    </div>
  </section>;
}
