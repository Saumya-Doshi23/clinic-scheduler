import { useState } from "react";
import { format, today } from "./dates.js";
import { useLoad, useSession } from "./session.js";
import { useLiveUpdates } from "./useLiveUpdates.js";

export default function DoctorAppointments({ onOpenPatient }) {
  const { token, doctor_id: doctorId, logout, call } = useSession();
  const { data, error, reload } = useLoad("/appointments/upcoming");
  const [cancelling, setCancelling] = useState(null);
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");

  const connected = useLiveUpdates(
    token,
    (event) => {
      if (event.type !== "changed" || event.doctor_id === doctorId) reload();
    },
    logout,
  );

  async function cancel(a) {
    setMessage("");
    setProblem("");
    try {
      await call(`/appointments/${a.id}/cancel`, { method: "POST" });
      setMessage(`${a.patient_name}'s ${a.time} appointment is cancelled.`);
    } catch (err) {
      setProblem(err.message);
    }
    setCancelling(null);
    reload();
  }

  const days = [...new Set(data?.map((a) => a.date))];

  return (
    <>
      <header>
        <div>
          <h1>Booked appointments</h1>
          <p className="sub">Select a patient to see their check-ups and reports.</p>
        </div>
        <p className={connected ? "live on" : "live"} role="status">{connected ? "Live" : "Reconnecting…"}</p>
      </header>
      {message && <p className="success" role="status">{message}</p>}
      {(error || problem) && <p className="error" role="alert">{error || problem}</p>}
      {data?.length === 0 && <p className="empty">No upcoming appointments.</p>}
      {days.map((date) => (
        <section key={date}>
          <h2>{date === today() ? "Today" : format(date, { weekday: "long", day: "numeric", month: "long" })}</h2>
          <ul className="list">
            {data.filter((a) => a.date === date).map((a) => (
              <li key={a.id} className="row">
                <div>
                  <button className="link" onClick={() => onOpenPatient(a.patient_id)}>{a.patient_name}</button>
                  <small>{a.time}, booking number {a.id}</small>
                </div>
                {cancelling === a.id ? (
                  <div className="actions">
                    <span>Cancel this appointment?</span>
                    <button className="small danger-btn" onClick={() => cancel(a)}>Yes, cancel it</button>
                    <button className="small" onClick={() => setCancelling(null)}>Keep</button>
                  </div>
                ) : (
                  <div className="actions">
                    <button className="small" onClick={() => onOpenPatient(a.patient_id)}>Open record</button>
                    <button className="small" onClick={() => setCancelling(a.id)}>Cancel</button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
