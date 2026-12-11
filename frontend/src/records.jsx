// The parts of a patient record, shared by the patient's own pages and the staff view.
import { Fragment, useState } from "react";
import { download } from "./api.js";
import { format, today } from "./dates.js";
import { useLoad, useSession } from "./session.js";

const day = (value) => format(value, { day: "numeric", month: "short", year: "numeric" });

function State({ data, error, empty, children }) {
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p className="muted">Loading…</p>;
  if (data.length === 0) return <p className="empty">{empty}</p>;
  return children(data);
}

export function Appointments({ patientId, onReschedule, onBook, onCancelled }) {
  const { role, doctor_id: ownDoctor, call } = useSession();
  const { data, error, reload } = useLoad(`/patients/${patientId}/appointments`);
  const [cancelling, setCancelling] = useState(null);
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const canChange = (a) =>
    role === "patient" || role === "reception" || (role === "doctor" && a.doctor_id === ownDoctor);

  async function cancel(a) {
    setProblem("");
    try {
      await call(`/appointments/${a.id}/cancel`, { method: "POST" });
      setMessage(`Appointment on ${day(a.date)} at ${a.time} cancelled.`);
      onCancelled?.();
    } catch (err) {
      setProblem(err.message);
    }
    setCancelling(null);
    reload();
  }

  const upcoming = (a) => a.status === "booked" && a.date >= today();
  const row = (a) => (
    <li key={a.id} className="row">
      <div>
        <strong>{day(a.date)} at {a.time}</strong>
        <small>{a.doctor_name}, booking number {a.id}</small>
      </div>
      {!upcoming(a) ? (
        <span className="tag">{a.status === "cancelled" ? "Cancelled" : "Past"}</span>
      ) : !canChange(a) ? (
        <span className="tag good">Booked</span>
      ) : cancelling === a.id ? (
        <div className="actions">
          <span>Cancel this appointment?</span>
          <button className="small danger-btn" onClick={() => cancel(a)}>Yes, cancel it</button>
          <button className="small" onClick={() => setCancelling(null)}>Keep</button>
        </div>
      ) : (
        <div className="actions">
          {role !== "doctor" && <button className="small" onClick={() => onReschedule(a)}>Reschedule</button>}
          <button className="small" onClick={() => setCancelling(a.id)}>Cancel</button>
        </div>
      )}
    </li>
  );

  return (
    <section>
      {message && <p className="success" role="status">{message}</p>}
      {problem && <p className="error" role="alert">{problem}</p>}
      <State data={data} error={error} empty="No appointments yet.">
        {(all) => (
          <>
            <h2>Upcoming</h2>
            {all.some(upcoming) ? (
              <ul className="list">{all.filter(upcoming).reverse().map(row)}</ul>
            ) : (
              <p className="empty">Nothing upcoming.</p>
            )}
            {[
              ["Past", all.filter((a) => a.status !== "cancelled" && !upcoming(a))],
              ["Cancelled", all.filter((a) => a.status === "cancelled")],
            ].map(
              ([title, items]) =>
                items.length > 0 && (
                  <Fragment key={title}>
                    <h2>{title}</h2>
                    <ul className="list">{items.map(row)}</ul>
                  </Fragment>
                ),
            )}
          </>
        )}
      </State>
      {onBook && <button className="primary" onClick={onBook}>Book an appointment</button>}
    </section>
  );
}

export function Prescriptions({ patientId }) {
  const { role, call } = useSession();
  const { data, error, reload } = useLoad(`/patients/${patientId}/prescriptions`);
  const [problem, setProblem] = useState("");

  async function dispense(id) {
    setProblem("");
    try {
      await call(`/prescriptions/${id}/dispense`, { method: "POST" });
    } catch (err) {
      setProblem(err.message);
    }
    reload();
  }

  return (
    <section>
      {problem && <p className="error" role="alert">{problem}</p>}
      <State data={data} error={error} empty="No medicines prescribed yet.">
        {(items) => (
          <ul className="list">
            {items.map((p) => (
              <li key={p.id} className="row">
                <div>
                  <strong>{p.medicine}</strong>
                  <small>
                    {p.per_dose} in the {p.times.join(", ")} for {p.days} days ({day(p.prescribed_on)} to{" "}
                    {day(p.until)}). Total {p.quantity}.
                  </small>
                </div>
                <div className="actions">
                  <span className={p.active ? "tag good" : "tag"}>{p.active ? "Take now" : "Course over"}</span>
                  {p.dispensed ? (
                    <span className="tag">Given</span>
                  ) : (
                    role === "reception" && (
                      <button className="small" onClick={() => dispense(p.id)}>Give medicine</button>
                    )
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </State>
    </section>
  );
}

export function CheckUps({ patientId }) {
  const { role } = useSession();
  const { data, error, reload } = useLoad(`/patients/${patientId}/visits`);

  return (
    <section>
      {role === "doctor" && <CheckUpForm patientId={patientId} onSaved={reload} />}
      <State data={data} error={error} empty="No check-ups recorded yet.">
        {(visits) => (
          <ul className="list">
            {visits.map((v) => (
              <li key={v.id} className="card">
                <strong>{v.diagnosis}</strong>
                <small>{day(v.visit_date)} with {v.doctor_name}</small>
                <p>Complaint: {v.complaint}</p>
                {v.notes && <p className="notes">{v.notes}</p>}
                {v.prescriptions.length > 0 && (
                  <p>Medicines: {v.prescriptions.map((p) => p.medicine).join(", ")}</p>
                )}
                {v.follow_up_on && <p className="tag good">Come back on {day(v.follow_up_on)}</p>}
              </li>
            ))}
          </ul>
        )}
      </State>
    </section>
  );
}

const BLANK = { medicine_id: "", per_dose: 1, morning: true, afternoon: false, night: false, days: 5 };

function CheckUpForm({ patientId, onSaved }) {
  const { call } = useSession();
  const medicines = useLoad("/medicines");
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const change = (index, key, value) =>
    setItems(items.map((item, i) => (i === index ? { ...item, [key]: value } : item)));

  async function submit(event) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.target));
    setBusy(true);
    setError("");
    try {
      await call(`/patients/${patientId}/visits`, {
        body: {
          complaint: form.complaint,
          diagnosis: form.diagnosis,
          notes: form.notes,
          follow_up_on: form.follow_up_on || null,
          prescriptions: items.map(({ key, ...item }) => item),
        },
      });
      setOpen(false);
      setItems([]);
      onSaved();
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  }

  if (!open) return <button className="primary" onClick={() => setOpen(true)}>Add today's check-up</button>;

  return (
    <form className="card" onSubmit={submit}>
      <label>Complaint<input name="complaint" required minLength={2} maxLength={300} /></label>
      <label>Diagnosis<input name="diagnosis" required minLength={2} maxLength={300} /></label>
      <label>Notes<textarea name="notes" rows={3} maxLength={2000} /></label>
      <label>Follow-up date (optional)<input name="follow_up_on" type="date" min={today()} /></label>
      {items.map((item, i) => (
        <fieldset key={item.key}>
          <label className="grow">
            Medicine
            <select required value={item.medicine_id} onChange={(e) => change(i, "medicine_id", Number(e.target.value))}>
              <option value="">Choose</option>
              {medicines.data?.map((m) => (
                <option key={m.id} value={m.id}>{m.name} ({m.stock} in stock)</option>
              ))}
            </select>
          </label>
          <label>
            Per dose
            <input type="number" min={1} max={10} required value={item.per_dose} onChange={(e) => change(i, "per_dose", Number(e.target.value))} />
          </label>
          <label>
            Days
            <input type="number" min={1} max={90} required value={item.days} onChange={(e) => change(i, "days", Number(e.target.value))} />
          </label>
          {["morning", "afternoon", "night"].map((time) => (
            <label key={time} className="check">
              <input type="checkbox" checked={item[time]} onChange={(e) => change(i, time, e.target.checked)} />
              {time}
            </label>
          ))}
          <button type="button" className="link" onClick={() => setItems(items.filter((_, x) => x !== i))}>Remove</button>
        </fieldset>
      ))}
      <button type="button" className="small" onClick={() => setItems([...items, { ...BLANK, key: Date.now() }])}>
        Add medicine
      </button>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy}>Save check-up</button>
        <button type="button" className="link" onClick={() => setOpen(false)}>Discard</button>
      </div>
    </form>
  );
}

export function Reports({ patientId }) {
  const { role, demo, token, call } = useSession();
  const { data, error, reload } = useLoad(`/patients/${patientId}/reports`);
  const [problem, setProblem] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(null);

  async function run(action) {
    setProblem("");
    setMessage("");
    try {
      await action();
    } catch (err) {
      setProblem(err.message);
    }
  }

  async function upload(event) {
    event.preventDefault();
    const form = event.target;
    const body = new FormData(form);
    if (body.get("file").size > 4 * 1024 * 1024) return setProblem("The file must be 4 MB or smaller");
    setBusy(true);
    await run(async () => {
      await call(`/patients/${patientId}/reports`, { body });
      form.reset();
      setMessage("Report uploaded.");
      reload();
    });
    setBusy(false);
  }

  return (
    <section>
      {demo && <p className="muted">Uploading is switched off in the public demo.</p>}
      {role !== "admin" && !demo && (
      <form className="card inline" onSubmit={upload}>
        <label className="grow">Report name<input name="title" required minLength={2} maxLength={80} placeholder="Blood test (CBC)" /></label>
        <label>Report date<input name="report_date" type="date" required defaultValue={today()} max={today()} /></label>
        <label className="grow">File (PDF, PNG or JPG, up to 4 MB)<input name="file" type="file" required accept=".pdf,.png,.jpg,.jpeg" /></label>
        <button className="primary" disabled={busy}>{busy ? "Uploading…" : "Upload report"}</button>
      </form>
      )}
      {message && <p className="success" role="status">{message}</p>}
      {problem && <p className="error" role="alert">{problem}</p>}
      <State data={data} error={error} empty="No reports uploaded yet.">
        {(reports) => (
          <ul className="list">
            {reports.map((r) => (
              <li key={r.id} className="row">
                <div>
                  <strong>{r.title}</strong>
                  <small>{day(r.report_date)}, {r.filename}, {Math.max(1, Math.round(r.size / 1024))} KB</small>
                </div>
                <div className="actions">
                  <button className="small" onClick={() => run(() => download(`/reports/${r.id}/file`, token, r.filename))}>
                    Download
                  </button>
                  {r.mine && (
                    <button
                      className="small"
                      onClick={() =>
                        deleting === r.id
                          ? run(async () => {
                              await call(`/reports/${r.id}`, { method: "DELETE" });
                              reload();
                            })
                          : setDeleting(r.id)
                      }
                    >
                      {deleting === r.id ? "Confirm delete" : "Delete"}
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </State>
    </section>
  );
}

export function ProfileFields({ patient = {} }) {
  const select = (name, label, options) => (
    <label>
      {label}
      <select name={name} defaultValue={patient[name] ?? ""}>
        {["", ...options].map((o) => (
          <option key={o} value={o}>{o || "Not set"}</option>
        ))}
      </select>
    </label>
  );
  return (
    <div className="fields">
      <label>Full name<input name="name" required minLength={2} maxLength={80} defaultValue={patient.name} /></label>
      <label>Phone<input name="phone" type="tel" pattern="\+?[0-9 \-]{7,20}" defaultValue={patient.phone} /></label>
      <label>Date of birth<input name="date_of_birth" type="date" min="1900-01-01" max={today()} defaultValue={patient.date_of_birth ?? ""} /></label>
      {select("gender", "Gender", ["Female", "Male", "Other"])}
      {select("blood_group", "Blood group", ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"])}
      <label>Allergies<input name="allergies" maxLength={300} defaultValue={patient.allergies} /></label>
    </div>
  );
}

export function profileFrom(form) {
  const values = Object.fromEntries(new FormData(form));
  return { ...values, date_of_birth: values.date_of_birth || null, reminders: values.reminders === "on" };
}

export function Profile({ patientId }) {
  const { role, call } = useSession();
  const { data, error, reload } = useLoad(`/patients/${patientId}`);
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");

  async function save(event) {
    event.preventDefault();
    setMessage("");
    setProblem("");
    try {
      await call(`/patients/${patientId}`, { method: "PUT", body: profileFrom(event.target) });
      setMessage("Profile saved.");
      reload();
    } catch (err) {
      setProblem(err.message);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!data) return <p className="muted">Loading…</p>;
  return (
    <form className="card" onSubmit={save} key={data.id}>
      <ProfileFields patient={data} />
      {role === "patient" && (
        <label className="check">
          <input name="reminders" type="checkbox" defaultChecked={data.reminders} />
          Email me my medicines every morning
        </label>
      )}
      {message && <p className="success" role="status">{message}</p>}
      {problem && <p className="error" role="alert">{problem}</p>}
      {(role === "patient" || role === "reception") && <button className="primary">Save profile</button>}
    </form>
  );
}
