import React, { useState } from "react";
import { Button, Field } from "./ui";

const textFields = {
  name: "Имя профиля", keywords: "Фильтр заголовков (через запятую)",
  office_cities: "Города для офиса", hybrid_cities: "Города для гибрида",
  prescore_roles: "Целевые должности для оценки", profile: "Подтверждённый опыт",
  cv_path: "Путь к PDF-резюме на этом компьютере", prescore_annual_pln: "Минимум PLN в год (необязательно)",
};
const modes = { office: "Офис", hybrid: "Гибрид", remote: "Удалёнка", unknown: "Включать вакансии без данных о формате или городе" };

export default function ReviewSettings({ data, busy, action }) {
  const [form, setForm] = useState(null);
  const [creating, setCreating] = useState(false);
  function open(create) {
    setCreating(create);
    if (!create) return setForm({ ...data.config });
    const empty = { size: 30, days: 14, office: true, hybrid: true, remote: true, unknown: true };
    for (const k of Object.keys(textFields)) empty[k] = "";
    setForm(empty);
  }
  function change(key, value) { setForm(prev => ({ ...prev, [key]: value })); }
  return <div>
    <div className="actions">
      <Field label="Профиль поиска">
        <select value={data.owner} disabled={busy} onChange={e => action("state", {owner: Number(e.target.value)})}>
          {data.profiles.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </Field>
      <Button disabled={busy} onClick={() => open(false)}>Настройки поиска</Button>
      <Button disabled={busy} onClick={() => open(true)}>Создать профиль</Button>
    </div>
    {form && <form className="panel" onSubmit={async e => {
      e.preventDefault();
      if (await action("profile", {config: form, create: creating})) setForm(null);
    }}>
      <h3>{creating ? "Новый профиль поиска" : "Настройки поиска вакансий"}</h3>
      <p className="muted">Города, формат и ключевые слова применяются к выдаче этого профиля. Источники вакансий общие для этой установки и доступны во вкладке «Настройки».</p>
      <div className="row">
        {Object.entries(textFields).map(([key, label]) => <Field key={key} label={label}>
          {key === "profile"
            ? <textarea value={form[key]} onChange={e => change(key,e.target.value)} />
            : <input required={key === "name"} value={form[key]} onChange={e => change(key,e.target.value)} />}
        </Field>)}
        {[["size","Вакансий в подборке",100],["days","Свежесть в днях",90]].map(([k,label,max]) =>
          <Field key={k} label={label}><input type="number" required min="1" max={max} value={form[k]} onChange={e => change(k,Number(e.target.value))} /></Field>)}
      </div>
      <p className="muted">Укажите города через запятую. Пустое поле разрешает любой город для выбранного формата.</p>
      {Object.entries(modes).map(([k,label]) => <label className="check" key={k}>
        <input type="checkbox" checked={form[k]} onChange={e => change(k,e.target.checked)} />{label}
      </label>)}
      <div className="actions"><button type="submit" className="primary" disabled={busy}>Сохранить профиль</button>
        <Button onClick={() => setForm(null)}>Отмена</Button></div>
    </form>}
  </div>;
}
