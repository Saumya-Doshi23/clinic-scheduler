import { useState } from "react";
import { ProfileFields, Appointments, CheckUps, Prescriptions, Profile, Reports, profileFrom } from "./records.jsx";
import { useLoad, useSession } from "./session.js";

export default function Patients({ openId, setOpenId, onReschedule }) {
  const { role, demo, call } = useSession();
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const list = useLoad(`/patients?search=${encodeURIComponent(search)}`);

  async function create(event) {
    event.preventDefault();
    setError("");
    try {
      const body = { ...profileFrom(event.target), email: new FormData(event.target).get("email") ?? "" };
      const patient = await call("/patients", { body });
      setAdding(false);
      list.reload();
      setOpenId(patient.id);
    } catch (err) {
      setError(err.message);
    }
  }

  if (openId) {
    return <Record key={openId} patientId={openId} onBack={() => setOpenId(null)} onReschedule={onReschedule} />;
  }

  return (
    <>
      <header>
        <h1>Patients</h1>
        {role === "reception" && (
          <button className="primary" onClick={() => setAdding(!adding)}>{adding ? "Close" : "New patient"}</button>
        )}
      </header>
      {adding && (
        <form className="card" onSubmit={create}>
          <ProfileFields />
          {!demo && <label>Email (optional, lets the patient log in)<input name="email" type="email" /></label>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary">Create profile</button>
        </form>
      )}
      <input
        className="search"
        type="search"
        aria-label="Find a patient"
        placeholder="Find by name or phone"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      {list.data?.length === 0 && <p className="empty">No patient found.</p>}
      {list.data?.length === 50 && <p className="muted">Showing the first 50. Search to find others.</p>}
      <ul className="list">
        {list.data?.map((p) => (
          <li key={p.id}>
            <button className="row" onClick={() => setOpenId(p.id)}>
              <div>
                <strong>{p.name}</strong>
                <small>{[p.phone, p.email].filter(Boolean).join(", ") || "No contact details"}</small>
              </div>
              {p.blood_group && <span className="tag">{p.blood_group}</span>}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function Record({ patientId, onBack, onReschedule }) {
  const { role } = useSession();
  const patient = useLoad(`/patients/${patientId}`);
  // Reception does not see diagnoses or reports.
  const tabs =
    role === "doctor" || role === "admin"
      ? { "Check-ups": CheckUps, Reports, Medicines: Prescriptions, Appointments, Profile }
      : { Appointments, Medicines: Prescriptions, Profile };
  const [tab, setTab] = useState(Object.keys(tabs)[0]);
  const Section = tabs[tab];
  const p = patient.data;

  return (
    <>
      <button className="link" onClick={onBack}>Back to all patients</button>
      <header>
        <div>
          <h1>{p?.name ?? "Patient"}</h1>
          {p && (
            <p className="sub">
              Blood group {p.blood_group || "not set"}. Allergies: {p.allergies || "none recorded"}.
            </p>
          )}
        </div>
      </header>
      {patient.error ? (
        <p className="empty" role="status">
          {role === "doctor"
            ? "This record is closed to you now, because the patient has no booking or check-up with you."
            : patient.error}
        </p>
      ) : (
        <>
      <div className="tabs">
        {Object.keys(tabs).map((name) => (
          <button key={name} className={name === tab ? "tab active" : "tab"} onClick={() => setTab(name)}>
            {name}
          </button>
        ))}
      </div>
      <Section patientId={patientId} onReschedule={onReschedule} onCancelled={patient.reload} />
        </>
      )}
    </>
  );
}
