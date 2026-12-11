import { useCallback, useEffect, useRef, useState } from "react";
import { addDays, format, today } from "./dates.js";
import { useSession } from "./session.js";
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

const shortDay = (value) => format(value, { day: "numeric", month: "short" });

export default function Schedule({ moving, setMoving, onOpenPatient }) {
  const { token, role, doctor_id: ownDoctor, patient_id: ownPatient, logout, call } = useSession();
  const [doctors, setDoctors] = useState([]);
  const [doctorId, setDoctorId] = useState(ownDoctor ?? moving?.doctor_id ?? null);
  const [date, setDate] = useState(today);
  const [slots, setSlots] = useState([]);
  const [selected, setSelected] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");
  const [receipt, setReceipt] = useState(null);
  const [busy, setBusy] = useState(false);
  const latestRequest = useRef(0);

  const refresh = useCallback(async () => {
    if (!doctorId || !date) return;
    const request = ++latestRequest.current;
    try {
      const data = await call(`/doctors/${doctorId}/slots?date=${date}`);
      // Ignore a slow answer for a doctor or date the user has already left.
      if (request === latestRequest.current) setSlots(data);
    } catch (err) {
      setError(err.message);
    }
  }, [doctorId, date, call]);

  useEffect(() => {
    call("/doctors")
      .then((data) => {
        setDoctors(data);
        setDoctorId((current) => current ?? data[0]?.id ?? null);
      })
      .catch((err) => setError(err.message));
  }, [call]);

  useEffect(() => {
    setSlots([]);
    setSelected(null);
    setError("");
    refresh();
  }, [refresh]);

  useEffect(() => setConfirming(false), [selected]);

  const connected = useLiveUpdates(
    token,
    (event) => {
      const mine = event.type === "changed" && event.doctor_id === doctorId && event.date === date;
      if (mine || event.type === "ready" || event.type === "resync") refresh();
    },
    logout,
  );

  const index = doctors.findIndex((d) => d.id === doctorId);
  const doctor = doctors[index];

  async function run(action) {
    setError("");
    setBusy(true);
    try {
      setReceipt(await action());
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
    setSelected(null);
    refresh();
  }

  // Taken from the server's answer, so the confirmation shows what was really saved.
  const receiptFor = (title, a, extra) => ({
    title, number: a.id, patient: a.patient_name, doctor: a.doctor_name, day: a.date, time: a.time, ...extra,
  });

  function book(patientId) {
    const body = { doctor_id: doctorId, date, time: selected.time, patient_id: patientId };
    run(async () => receiptFor("Appointment booked", await call("/appointments", { body })));
  }

  function move() {
    const body = { doctor_id: doctorId, date, time: selected.time };
    run(async () => {
      const saved = await call(`/appointments/${moving.id}/reschedule`, { body });
      const was = `${shortDay(moving.date)}, ${moving.time}`;
      setMoving(null);
      return receiptFor("Appointment rescheduled", saved, { was });
    });
  }

  function cancel() {
    const slot = selected;
    run(async () => {
      await call(`/appointments/${slot.appointment_id}/cancel`, { method: "POST" });
      const a = { id: slot.appointment_id, patient_name: slot.patient_name, doctor_name: doctor.name, date, time: slot.time };
      return receiptFor("Appointment cancelled", a, { cancelled: true });
    });
  }

  function startMoving() {
    setMoving({ id: selected.appointment_id, patient_name: selected.patient_name, date, time: selected.time });
    setSelected(null);
  }

  async function setLeave(onLeave) {
    setError("");
    try {
      if (onLeave) await call(`/doctors/${doctorId}/leave`, { body: { date } });
      else await call(`/doctors/${doctorId}/leave?date=${date}`, { method: "DELETE" });
    } catch (err) {
      setError(err.message);
    }
    setSelected(null);
    refresh();
  }

  // The chosen slot can change under us when someone else books or cancels it.
  // While our own request is in flight, a change is ours, so say nothing.
  const current = selected && slots.find((s) => s.time === selected.time);
  const takenMeanwhile = !busy && selected?.status === "free" && current?.status === "booked";
  const freedMeanwhile =
    !busy && selected?.status === "booked" && current && current.appointment_id !== selected.appointment_id;

  const booked = slots.filter((s) => s.status === "booked").length;
  const free = slots.filter((s) => s.status === "free").length;
  const leave = slots.some((s) => s.status === "off");
  const filled = slots.length ? Math.round((booked / slots.length) * 100) : 0;
  const first = date > addDays(today(), 6) ? addDays(date, -3) : today();
  const week = Array.from({ length: 7 }, (_, i) => addDays(first, i));
  const canLeave = role === "reception" || (role === "doctor" && doctorId === ownDoctor);

  function slotLabel(slot) {
    if (slot.patient_name) return role === "patient" ? "Your booking" : slot.patient_name;
    return { past: "Over", off: "On leave", booked: "Taken" }[slot.status] ?? "Free";
  }

  // What can be done with a slot depends on who is looking.
  function disabled(slot) {
    if (slot.status === "free") return role === "doctor";
    return !(slot.status === "booked" && slot.appointment_id);
  }

  return (
    <div style={{ "--doc": COLOURS[index % COLOURS.length] ?? COLOURS[0] }}>
      <header>
        <div>
          <h1>{date ? format(date, { weekday: "long", day: "numeric", month: "long" }) : "Pick a day"}</h1>
          <p className="sub">{doctor && `${doctor.name}, ${doctor.speciality}`}</p>
        </div>
        <p className={connected ? "live on" : "live"} role="status">{connected ? "Live" : "Reconnecting…"}</p>
      </header>

      {role !== "doctor" && (
        <div className="doctors">
          {doctors.map((d, i) => (
            <button
              key={d.id}
              className={d.id === doctorId ? "doctor active" : "doctor"}
              aria-pressed={d.id === doctorId}
              onClick={() => setDoctorId(d.id)}
            >
              <span className="avatar" style={{ background: COLOURS[i % COLOURS.length] }}>{initials(d.name)}</span>
              <span>
                <strong>{d.name}</strong>
                <small>{d.speciality}</small>
              </span>
            </button>
          ))}
        </div>
      )}

      {moving && (
        <div className="banner moving" role="status">
          <p>
            Moving <strong>{moving.patient_name}</strong> from {shortDay(moving.date)}, {moving.time}. Pick a new free
            slot, on any day or doctor.
          </p>
          <button onClick={() => { setMoving(null); setSelected(null); }}>Stop moving</button>
        </div>
      )}

      <section className="datebar">
        <div className="week" aria-label="Days">
          {week.map((day) => (
            <button key={day} className={day === date ? "day active" : "day"} aria-pressed={day === date} onClick={() => setDate(day)}>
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
        {canLeave && !leave && free > 0 && (
          <button className="small" onClick={() => setLeave(true)}>Mark day as leave</button>
        )}
      </section>

      {leave && (
        <div className="banner away" role="status">
          <p>{doctor?.name} is on leave this day. No bookings can be made.</p>
          {canLeave && <button onClick={() => setLeave(false)}>Remove leave</button>}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}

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
                  disabled={disabled(slot)}
                  onClick={() => setSelected(slot)}
                >
                  <time>{slot.time}</time>
                  <span>{slotLabel(slot)}</span>
                </button>
              ))}
            </div>
          </section>
        );
      })}

      {selected && (
        <aside className="panel">
          {takenMeanwhile ? (
            <p className="error" role="alert">{selected.time} was just booked by someone else. Please pick a different slot.</p>
          ) : freedMeanwhile ? (
            <p className="error" role="alert">This appointment was just cancelled elsewhere.</p>
          ) : selected.status === "free" && moving ? (
            <>
              <p>
                Move <strong>{moving.patient_name}</strong> to {shortDay(date)}, {selected.time} with {doctor?.name}?
              </p>
              <button className="primary wide" disabled={busy} onClick={move}>Move appointment</button>
            </>
          ) : selected.status === "free" && role === "patient" ? (
            <>
              <p>Book {shortDay(date)} at {selected.time} with {doctor?.name}?</p>
              <button className="primary wide" disabled={busy} onClick={() => book(ownPatient)}>Confirm booking</button>
            </>
          ) : selected.status === "free" ? (
            <PatientPicker key={selected.time} time={selected.time} busy={busy} onPick={book} />
          ) : confirming ? (
            <>
              <p>Cancel <strong>{selected.patient_name}</strong>'s {selected.time} appointment?</p>
              <button className="danger" disabled={busy} onClick={cancel}>Yes, cancel it</button>
              <button className="secondary" onClick={() => setConfirming(false)}>Keep appointment</button>
            </>
          ) : (
            <>
              <p><strong>{selected.patient_name}</strong> is booked at {selected.time}.</p>
              {onOpenPatient && (
                <button className="secondary" onClick={() => onOpenPatient(selected.patient_id)}>Open patient record</button>
              )}
              {role !== "doctor" && (
                <>
                  <button className="primary wide" onClick={startMoving}>Reschedule</button>
                  <button className="danger" onClick={() => setConfirming(true)}>Cancel appointment</button>
                </>
              )}
            </>
          )}
          <button className="link close" onClick={() => setSelected(null)}>Close</button>
        </aside>
      )}

      {receipt && (
        <div className="overlay">
          <div className={receipt.cancelled ? "receipt cancelled" : "receipt"} role="dialog" aria-modal="true" aria-labelledby="receipt-title">
            <span className="mark" aria-hidden="true">{receipt.cancelled ? "✕" : "✓"}</span>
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
            <button className="primary wide" autoFocus onClick={() => setReceipt(null)}>Done</button>
          </div>
        </div>
      )}
    </div>
  );
}

// Reception chooses who the appointment is for.
function PatientPicker({ time, busy, onPick }) {
  const { call } = useSession();
  const [text, setText] = useState("");
  const [found, setFound] = useState([]);

  useEffect(() => {
    if (text.trim().length < 2) return setFound([]);
    let stale = false;
    call(`/patients?search=${encodeURIComponent(text.trim())}`)
      .then((data) => !stale && setFound(data.slice(0, 5)))
      .catch(() => {});
    return () => {
      stale = true;
    };
  }, [text, call]);

  return (
    <>
      <label>
        Patient for {time}
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a name or phone" autoFocus />
      </label>
      <ul className="results">
        {found.map((p) => (
          <li key={p.id}>
            <button disabled={busy} onClick={() => onPick(p.id)}>
              <strong>{p.name}</strong>
              <small>Book {time}{p.phone && `, ${p.phone}`}</small>
            </button>
          </li>
        ))}
      </ul>
      {text.trim().length >= 2 && !found.length && <p className="muted">No match. Add the patient under Patients.</p>}
    </>
  );
}
