import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { useLiveUpdates } from "./useLiveUpdates.js";

function today() {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 10);
}

export default function Schedule({ session, onLogout }) {
  const { token, name } = session;
  const [doctors, setDoctors] = useState([]);
  const [doctorId, setDoctorId] = useState(null);
  const [date, setDate] = useState(today);
  const [slots, setSlots] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const latestRequest = useRef(0);

  const fail = useCallback(
    (err) => (err.status === 401 ? onLogout() : setError(err.message)),
    [onLogout],
  );

  const refresh = useCallback(async () => {
    if (!doctorId || !date) return;
    const request = ++latestRequest.current;
    try {
      const data = await api(`/doctors/${doctorId}/slots?date=${date}`, { token });
      // Ignore a slow answer for a doctor or date the user has already left.
      if (request === latestRequest.current) setSlots(data);
    } catch (err) {
      fail(err);
    }
  }, [doctorId, date, token, fail]);

  useEffect(() => {
    api("/doctors", { token })
      .then((data) => {
        setDoctors(data);
        setDoctorId(data[0]?.id ?? null);
      })
      .catch(fail);
  }, [token]);

  useEffect(() => {
    setSlots([]);
    setSelected(null);
    setError("");
    refresh();
  }, [refresh]);

  const connected = useLiveUpdates(
    token,
    (event) => {
      const mine = event.type === "changed" && event.doctor_id === doctorId && event.date === date;
      if (mine || event.type === "ready" || event.type === "resync") refresh();
    },
    onLogout,
  );

  async function run(action) {
    setError("");
    try {
      await action();
    } catch (err) {
      fail(err);
    }
    setSelected(null);
    refresh();
  }

  function book(event) {
    event.preventDefault();
    const patient_name = new FormData(event.target).get("patient_name");
    run(() =>
      api("/appointments", { token, body: { doctor_id: doctorId, date, time: selected.time, patient_name } }),
    );
  }

  const cancel = () =>
    run(() => api(`/appointments/${selected.appointment_id}/cancel`, { token, method: "POST" }));

  // The chosen slot can change under us when another desk books or cancels it.
  const current = selected && slots.find((s) => s.time === selected.time);
  const takenMeanwhile = selected?.status === "free" && current?.status === "booked";

  return (
    <main>
      <header>
        <div>
          <h1>Clinic Scheduler</h1>
          <p className={connected ? "live on" : "live"}>{connected ? "Live" : "Reconnecting…"}</p>
        </div>
        <div className="user">
          <span>{name}</span>
          <button onClick={onLogout}>Log out</button>
        </div>
      </header>

      <section className="filters">
        <div className="tabs">
          {doctors.map((d) => (
            <button key={d.id} className={d.id === doctorId ? "tab active" : "tab"} onClick={() => setDoctorId(d.id)}>
              <strong>{d.name}</strong>
              <span>{d.speciality}</span>
            </button>
          ))}
        </div>
        <label>
          Date
          <input type="date" value={date} min={today()} onChange={(e) => setDate(e.target.value)} />
        </label>
      </section>

      {error && <p className="error" role="alert">{error}</p>}

      <section className="grid">
        {slots.map((slot) => (
          <button
            key={slot.time}
            className={`slot ${slot.status}${selected?.time === slot.time ? " selected" : ""}`}
            disabled={slot.status === "past"}
            onClick={() => setSelected(slot)}
          >
            <strong>{slot.time}</strong>
            <span>{slot.patient_name ?? (slot.status === "past" ? "Over" : "Free")}</span>
          </button>
        ))}
      </section>

      {selected && (
        <aside className="card panel">
          {takenMeanwhile ? (
            <p className="error" role="alert">
              {selected.time} was just booked at another desk. Please pick a different slot.
            </p>
          ) : selected.status === "free" ? (
            <form onSubmit={book} key={selected.time}>
              <label>
                Patient name for {selected.time}
                <input name="patient_name" required minLength={2} maxLength={80} autoFocus />
              </label>
              <button className="primary">Book</button>
            </form>
          ) : (
            <>
              <p>
                {selected.time}: <strong>{selected.patient_name}</strong>
              </p>
              <button className="danger" onClick={cancel}>Cancel appointment</button>
            </>
          )}
          <button className="link" onClick={() => setSelected(null)}>Close</button>
        </aside>
      )}
    </main>
  );
}
