import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import Brand from "./Brand.jsx";
import { addDays, format, today } from "./dates.js";
import { useLiveUpdates } from "./useLiveUpdates.js";

const PERIODS = [
  { name: "Morning", from: "00:00", to: "12:00" },
  { name: "Afternoon", from: "12:00", to: "16:00" },
  { name: "Evening", from: "16:00", to: "24:00" },
];

// One colour per doctor, so it is obvious whose day is on screen.
const COLOURS = ["#0e7c86", "#5b4bc4", "#b4436c"];

const initials = (name) =>
  name.replace("Dr. ", "").split(" ").map((part) => part[0]).join("").slice(0, 2);

export default function Schedule({ session, onLogout }) {
  const { token, name } = session;
  const [doctors, setDoctors] = useState([]);
  const [doctorId, setDoctorId] = useState(null);
  const [date, setDate] = useState(today);
  const [slots, setSlots] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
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

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 3500);
    return () => clearTimeout(timer);
  }, [notice]);

  const connected = useLiveUpdates(
    token,
    (event) => {
      const mine = event.type === "changed" && event.doctor_id === doctorId && event.date === date;
      if (mine || event.type === "ready" || event.type === "resync") refresh();
    },
    onLogout,
  );

  async function run(action, done) {
    setError("");
    try {
      await action();
      setNotice(done);
    } catch (err) {
      fail(err);
    }
    setSelected(null);
    refresh();
  }

  function book(event) {
    event.preventDefault();
    const patient_name = new FormData(event.target).get("patient_name");
    const body = { doctor_id: doctorId, date, time: selected.time, patient_name };
    run(() => api("/appointments", { token, body }), `Booked ${patient_name} at ${selected.time}`);
  }

  const cancel = () =>
    run(
      () => api(`/appointments/${selected.appointment_id}/cancel`, { token, method: "POST" }),
      `Cancelled the ${selected.time} appointment`,
    );

  // The chosen slot can change under us when another desk books or cancels it.
  const current = selected && slots.find((s) => s.time === selected.time);
  const takenMeanwhile = selected?.status === "free" && current?.status === "booked";

  const index = doctors.findIndex((d) => d.id === doctorId);
  const doctor = doctors[index];
  const booked = slots.filter((s) => s.status === "booked").length;
  const free = slots.filter((s) => s.status === "free").length;
  const filled = slots.length ? Math.round((booked / slots.length) * 100) : 0;
  // A week of quick picks that keeps the chosen day in view.
  const first = date > addDays(today(), 6) ? addDays(date, -3) : today();
  const week = Array.from({ length: 7 }, (_, i) => addDays(first, i));

  return (
    <div className="shell" style={{ "--doc": COLOURS[index % COLOURS.length] ?? COLOURS[0] }}>
      <nav className="side">
        <Brand />
        <div className="doctors">
          {doctors.map((d, i) => (
            <button
              key={d.id}
              className={d.id === doctorId ? "doctor active" : "doctor"}
              aria-pressed={d.id === doctorId}
              onClick={() => setDoctorId(d.id)}
            >
              <span className="avatar" style={{ background: COLOURS[i % COLOURS.length] }}>
                {initials(d.name)}
              </span>
              <span>
                <strong>{d.name}</strong>
                <small>{d.speciality}</small>
              </span>
            </button>
          ))}
        </div>
        <div className="user">
          <span>{name}</span>
          <button onClick={onLogout}>Log out</button>
        </div>
      </nav>

      <main>
        <header>
          <div>
            <h1>{date ? format(date, { weekday: "long", day: "numeric", month: "long" }) : "Pick a day"}</h1>
            <p className="sub">{doctor && `${doctor.name}, ${doctor.speciality}`}</p>
          </div>
          <p className={connected ? "live on" : "live"} role="status">
            {connected ? "Live" : "Reconnecting…"}
          </p>
        </header>

        <section className="datebar">
          <div className="week" aria-label="Days">
            {week.map((day) => (
              <button
                key={day}
                className={day === date ? "day active" : "day"}
                aria-pressed={day === date}
                onClick={() => setDate(day)}
              >
                <small>{day === today() ? "Today" : format(day, { weekday: "short" })}</small>
                <strong>{format(day, { day: "numeric" })}</strong>
              </button>
            ))}
          </div>
          <label className="picker">
            Date
            <input type="date" value={date} min={today()} onChange={(e) => setDate(e.target.value)} />
          </label>
        </section>

        <section className="summary">
          <p><strong>{booked}</strong> booked</p>
          <p><strong>{free}</strong> free</p>
          <div className="meter" role="img" aria-label={`${filled}% of the day is booked`}>
            <span style={{ width: `${filled}%` }} />
          </div>
          <p className="percent">{filled}% full</p>
        </section>

        {error && <p className="error banner" role="alert">{error}</p>}

        {PERIODS.map((period) => {
          const group = slots.filter((s) => s.time >= period.from && s.time < period.to);
          if (!group.length) return null;
          return (
            <section key={period.name} className="period">
              <h2>{period.name}</h2>
              <div className="grid">
                {group.map((slot) => (
                  <button
                    key={slot.time}
                    className={`slot ${slot.status}${selected?.time === slot.time ? " selected" : ""}`}
                    disabled={slot.status === "past"}
                    onClick={() => setSelected(slot)}
                  >
                    <time>{slot.time}</time>
                    <span>{slot.patient_name ?? (slot.status === "past" ? "Over" : "Free")}</span>
                  </button>
                ))}
              </div>
            </section>
          );
        })}
      </main>

      {selected && (
        <aside className="panel">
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
                <strong>{selected.patient_name}</strong> is booked at {selected.time}.
              </p>
              <button className="danger" onClick={cancel}>Cancel appointment</button>
            </>
          )}
          <button className="link" onClick={() => setSelected(null)}>Close</button>
        </aside>
      )}

      {notice && !selected && <p className="toast" role="status">{notice}</p>}
    </div>
  );
}
