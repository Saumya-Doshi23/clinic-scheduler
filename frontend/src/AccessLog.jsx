import { useState } from "react";
import { useLoad } from "./session.js";

const ROLES = { doctor: "Doctor", reception: "Reception", admin: "Admin" };
const when = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });

export default function AccessLog({ onOpenPatient }) {
  const [search, setSearch] = useState("");
  const { data, error } = useLoad(`/access-log?search=${encodeURIComponent(search)}`);

  return (
    <>
      <header>
        <div>
          <h1>Access log</h1>
          <p className="sub">Every time staff opened or changed a patient record, newest first.</p>
        </div>
      </header>
      <input
        className="search"
        type="search"
        aria-label="Search the log"
        placeholder="Patient or staff name"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      {error && <p className="error" role="alert">{error}</p>}
      {data?.length === 0 && <p className="empty">No entries found.</p>}
      {data?.length === 200 && <p className="muted">Showing the latest 200. Search to narrow down.</p>}
      <ul className="list">
        {data?.map((entry) => (
          <li key={entry.id} className="row">
            <div>
              <strong>{entry.action}</strong>
              <small>
                {entry.user_name} ({ROLES[entry.role]}), {when.format(new Date(entry.at))}
              </small>
            </div>
            <button className="link" onClick={() => onOpenPatient(entry.patient_id)}>{entry.patient_name}</button>
          </li>
        ))}
      </ul>
    </>
  );
}
