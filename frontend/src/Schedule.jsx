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
  const [receipt, setReceipt] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [moving, setMoving] = useState(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const jumpTo = useRef(null);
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

  useEffect(() => setConfirming(false), [selected]);

  // After jumping to a search result, open that slot once the day has loaded.
  useEffect(() => {
    const slot = slots.find((s) => s.time === jumpTo.current);
    if (slot) {
      jumpTo.current = null;
      setSelected(slot);
    }
  }, [slots]);

  useEffect(() => {
    const text = query.trim();
    if (text.length < 2) return setResults(null);
    let stale = false;
    const timer = setTimeout(() => {
      api(`/appointments?search=${encodeURIComponent(text)}`, { token })
        .then((data) => !stale && setResults(data))
        .catch(fail);
    }, 300);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [query, token, fail]);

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
    setBusy(true);
    try {
      setReceipt(await action());
    } catch (err) {
      fail(err);
    }
    setBusy(false);
    setSelected(null);
    refresh();
  }

  // Copied at the moment of the action, so the confirmation stays correct even
  // if the user changes doctor or day afterwards.
  function details(title, patient, time) {
    const doctor = doctors.find((d) => d.id === doctorId);
    return { title, patient, time, doctor: doctor.name, day: date };
  }

  function book(event) {
    event.preventDefault();
    const patient_name = new FormData(event.target).get("patient_name");
    const body = { doctor_id: doctorId, date, time: selected.time, patient_name };
    run(async () => {
      const created = await api("/appointments", { token, body });
      return { ...details("Appointment booked", created.patient_name, created.time), number: created.id };
    });
  }

  function cancel() {
    const { appointment_id: id, patient_name, time } = selected;
    run(async () => {
      await api(`/appointments/${id}/cancel`, { token, method: "POST" });
      return { ...details("Appointment cancelled", patient_name, time), number: id, cancelled: true };
    });
  }

  function move(event) {
    event.preventDefault();
    const { id, patient, from } = moving;
    const body = { doctor_id: doctorId, date, time: selected.time };
    run(async () => {
      await api(`/appointments/${id}/reschedule`, { token, body });
      setMoving(null);
      return { ...details("Appointment rescheduled", patient, body.time), number: id, was: from };
    });
  }

  function startMoving() {
    const { appointment_id: id, patient_name: patient, time } = selected;
    const from = `${format(date, { day: "numeric", month: "short" })}, ${time}`;
    setMoving({ id, patient, from });
    setSelected(null);
  }

  function open(result) {
    setQuery("");
    setMoving(null);
    if (result.doctor_id === doctorId && result.date === date) {
      setSelected(slots.find((s) => s.time === result.time) ?? null);
      return;
    }
    jumpTo.current = result.time;
    setDoctorId(result.doctor_id);
    setDate(result.date);
  }

  async function setLeave(onLeave) {
    setError("");
    try {
      if (onLeave) await api(`/doctors/${doctorId}/leave`, { token, body: { date } });
      else await api(`/doctors/${doctorId}/leave?date=${date}`, { token, method: "DELETE" });
    } catch (err) {
      fail(err);
    }
    setSelected(null);
    refresh();
  }

  // The chosen slot can change under us when another desk books or cancels it.
  // While our own request is in flight, a change is ours, so say nothing.
  const current = selected && slots.find((s) => s.time === selected.time);
  const takenMeanwhile = !busy && selected?.status === "free" && current?.status === "booked";
  const freedMeanwhile = !busy && selected?.status === "booked" && current && current.appointment_id !== selected.appointment_id;

  const index = doctors.findIndex((d) => d.id === doctorId);
  const doctor = doctors[index];
  const booked = slots.filter((s) => s.status === "booked").length;
  const free = slots.filter((s) => s.status === "free").length;
  const leave = slots.some((s) => s.status === "off");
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

        <section className="search">
          <input
            type="search"
            aria-label="Find a patient"
            placeholder="Find a patient by name"
            value={query}
            maxLength={80}
            onChange={(e) => setQuery(e.target.value)}
          />
          {results && (
            <ul className="results">
              {results.length === 0 && <li className="empty">No upcoming appointment with that name.</li>}
              {results.map((r) => (
                <li key={r.id}>
                  <button onClick={() => open(r)}>
                    <strong>{r.patient_name}</strong>
                    <span>
                      {format(r.date, { weekday: "short", day: "numeric", month: "short" })} at {r.time} with{" "}
                      {doctors.find((d) => d.id === r.doctor_id)?.name}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {moving && (
          <div className="moving" role="status">
            <p>
              Moving <strong>{moving.patient}</strong> from {moving.from}. Pick a new free slot, on any day or
              doctor.
            </p>
            <button onClick={() => { setMoving(null); setSelected(null); }}>Stop moving</button>
          </div>
        )}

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
          {!leave && free > 0 && (
            <button className="chip" onClick={() => setLeave(true)}>Mark day as leave</button>
          )}
        </section>

        {leave && (
          <div className="moving leave" role="status">
            <p>{doctor?.name} is on leave this day. No bookings can be made.</p>
            <button onClick={() => setLeave(false)}>Remove leave</button>
          </div>
        )}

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
                    disabled={slot.status === "past" || slot.status === "off"}
                    onClick={() => setSelected(slot)}
                  >
                    <time>{slot.time}</time>
                    <span>{slot.patient_name ?? ({ past: "Over", off: "On leave" }[slot.status] ?? "Free")}</span>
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
          ) : freedMeanwhile ? (
            <p className="error" role="alert">
              This appointment was just cancelled at another desk.
            </p>
          ) : selected.status === "free" && moving ? (
            <form onSubmit={move}>
              <p>
                Move <strong>{moving.patient}</strong> to {format(date, { day: "numeric", month: "short" })},{" "}
                {selected.time} with {doctor?.name}?
              </p>
              <button className="primary" disabled={busy}>Move appointment</button>
            </form>
          ) : selected.status === "free" ? (
            <form onSubmit={book} key={selected.time}>
              <label>
                Patient name for {selected.time}
                <input name="patient_name" required minLength={2} maxLength={80} autoFocus />
              </label>
              <button className="primary" disabled={busy}>Book</button>
            </form>
          ) : confirming ? (
            <>
              <p>
                Cancel <strong>{selected.patient_name}</strong>'s {selected.time} appointment?
              </p>
              <button className="danger" disabled={busy} onClick={cancel}>Yes, cancel it</button>
              <button className="secondary" onClick={() => setConfirming(false)}>Keep appointment</button>
            </>
          ) : (
            <>
              <p>
                <strong>{selected.patient_name}</strong> is booked at {selected.time}.
              </p>
              <button className="primary wide" onClick={startMoving}>Reschedule</button>
              <button className="danger" onClick={() => setConfirming(true)}>Cancel appointment</button>
            </>
          )}
          <button className="link" onClick={() => setSelected(null)}>Close</button>
        </aside>
      )}

      {receipt && (
        <div className="overlay">
          <div className={receipt.cancelled ? "receipt cancelled" : "receipt"} role="dialog" aria-modal="true" aria-labelledby="receipt-title">
            <span className="mark" aria-hidden="true">{receipt.cancelled ? "\u2715" : "\u2713"}</span>
            <h2 id="receipt-title">{receipt.title}</h2>
            <dl>
              <dt>Patient</dt><dd>{receipt.patient}</dd>
              <dt>Doctor</dt><dd>{receipt.doctor}</dd>
              <dt>Day</dt><dd>{format(receipt.day, { weekday: "short", day: "numeric", month: "long" })}</dd>
              <dt>Time</dt><dd>{receipt.time}</dd>
              {receipt.was && (
                <>
                  <dt>Earlier</dt><dd>{receipt.was}</dd>
                </>
              )}
              <dt>Booking number</dt><dd>{receipt.number}</dd>
            </dl>
            <button className="primary" autoFocus onClick={() => setReceipt(null)}>Done</button>
          </div>
        </div>
      )}
    </div>
  );
}
