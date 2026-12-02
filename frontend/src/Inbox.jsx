import React from "react";
import { Button, Icon, published, statuses, workplace } from "./ui";
import { post } from "./studio";
import Prescore from "./Prescore";
export default function Inbox({
  state,
  openCv,
  selected,
  choose,
  edit,
  setEdit,
  filters,
  setFilters,
  act,
  busy,
}) {
  const jobs = state.jobs;
  const byId = new Map(jobs.map(j => [j.id,j]));
  const pool = filters.scope === "all" ? jobs : state.search.ids.map(id => byId.get(id)).filter(Boolean);
  const visible = pool.filter((j) => {
    const age = Date.now() - Date.parse(j.published_at);
    return (
      (!filters.days || (age >= 0 && age < Number(filters.days) * 86400000)) &&
      (!filters.status || j.status === filters.status) &&
      [j.title, j.company, j.source]
        .join(" ")
        .toLowerCase()
        .includes(filters.query.toLowerCase())
    );
  });
  const selectFilter = (name) => ({
    value: filters[name],
    onChange: (e) => setFilters({ ...filters, [name]: e.target.value }),
  });
  const job = jobs.find((j) => j.id === selected);
  function importJob() {
    const url = window.prompt("Ссылка на вакансию");
    if (url?.trim()) act(() => post("import", { url: url.trim() }));
  }
  return (
    <section id="inbox" className="section">
      <div className="stats">
        {[
          ["briefcase", "Все вакансии", jobs.length],
          [
            "file",
            "Черновики",
            jobs.filter((j) => j.status === "draft" && j.draft).length,
          ],
          [
            "check",
            "Проверено",
            jobs.filter((j) => j.status === "reviewed").length,
          ],
        ].map(([icon, label, value]) => (
          <div className="stat" key={label}>
            <Icon name={icon} />
            <span className="muted">{label}</span>
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      <div className="toolbar">
        <select aria-label="Область поиска" {...selectFilter("scope")}>
          <option value="matches">По профилю ({state.search.ids.length})</option>
          <option value="all">Все сохранённые</option>
        </select>
        <input
          aria-label="Поиск"
          placeholder="Компания, должность, источник…"
          {...selectFilter("query")}
        />
        <select aria-label="Статус" {...selectFilter("status")}>
          <option value="">Все статусы</option>
          {Object.entries(statuses).map(([s, label]) => (
            <option key={s} value={s}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label="Свежесть" {...selectFilter("days")}>
          <option value="">Сначала свежие</option>
          <option value="1">За 24 часа</option>
          <option value="7">За 7 дней</option>
        </select>
        <Button icon="plus" onClick={importJob} disabled={busy}>
          Добавить ссылку
        </Button>
      </div>
      <div className="workspace">
        <div className="list">
          {visible.map((j) => (
            <button
              key={j.id}
              className={"job " + (j.id === selected ? "selected" : "")}
              aria-pressed={j.id === selected}
              onClick={() => choose(j.id)}
            >
              <span className="job-head">
                <span className="badge">{statuses[j.status] || j.status}</span>
                <Icon name="arrow" />
              </span>
              <span className="job-title">{j.title}</span>
              <span className="muted">{j.company || j.source}</span>
              <small className="muted">{published(j)}</small>
            </button>
          ))}
          {!visible.length && (
            <div className="panel empty">
              {jobs.length
                ? "Нет вакансий по этим фильтрам"
                : "Запусти сбор или добавь ссылку на вакансию."}
            </div>
          )}
        </div>
        <div className="panel detail">
          {job ? (
            <Detail job={job} {...{ state, edit, setEdit, act, busy, openCv }} />
          ) : (
            <div className="empty">
              <div className="empty-visual">
                <Icon name="briefcase" />
              </div>
              Выбери вакансию, чтобы открыть письмо.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
function Detail({ job, state, edit, setEdit, act, busy, openCv }) {
  const draft = edit?.draft ?? job.draft ?? "",
    status = edit?.status ?? job.status;
  const attempt = state.applications.find((a) => a.job_id === job.id);
  const change = (values) => setEdit({ draft, status, ...values });
  const save = async () => {
    await post("job", { id: job.id, draft, status });
    setEdit(null);
  };
  return (
    <>
      <span className="job-source">{job.source}</span>
      <h2>{job.title}</h2>
      <p className="muted">
        {published(job)} · Найдено{" "}
        {new Date(job.created).toLocaleDateString("ru-RU")}
      </p>
      <a href={job.url} target="_blank" rel="noreferrer">
        Открыть вакансию ↗
      </a>
      <p className="muted">
        {[job.company, workplace(job)].filter(Boolean).join(" · ")}
      </p>
      <Button icon="file" onClick={() => openCv(job.id)}>CV под вакансию</Button>
      <Prescore key={state.search.owner + job.id} jobId={job.id} owner={state.search.owner} />
      {state.search.owner === 1 && <>
      {job.error && <p>{job.error}</p>}
      <textarea
        aria-label="Черновик письма"
        value={draft}
        disabled={busy}
        onChange={(e) => change({ draft: e.target.value })}
      />
      <div className="actions">
        <Button
          icon="send"
          className="primary"
          disabled={
            busy ||
            state.application.running ||
            job.status === "applied" ||
            status === "applied"
          }
          onClick={() =>
            act(async () => {
              await save();
              await post("apply", { id: job.id });
            }, "Открываю форму отклика")
          }
        >
          Откликнуться
        </Button>
        <Button
          icon="save"
          disabled={busy}
          onClick={() => act(save, "Сохранено")}
        >
          Сохранить
        </Button>
        <Button
          icon="copy"
          onClick={() =>
            act(() => navigator.clipboard.writeText(draft), "Скопировано")
          }
        >
          Копировать
        </Button>
        <select
          aria-label="Статус вакансии"
          disabled={busy}
          value={status}
          onChange={(e) => change({ status: e.target.value })}
        >
          {Object.entries(statuses).map(([s, label]) => (
            <option key={s} value={s}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {attempt && (
        <>
          <p className="muted">
            {attempt.state} · {attempt.message}
          </p>
          {!state.application.running &&
            !["submitted", "failed", "cancelled"].includes(attempt.state) &&
            ["submitted", "not_sent"].map((result, i) => (
              <Button
                key={result}
                disabled={busy}
                onClick={() =>
                  act(() => post("apply/resolve", { id: job.id, result }))
                }
              >
                {i ? "Проверил — не отправлено" : "Проверил — отправлено"}
              </Button>
            ))}
        </>
      )}
      </>}
      <details>
        <summary>Описание вакансии</summary>
        <pre>{job.description}</pre>
      </details>
    </>
  );
}
