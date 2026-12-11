import { useCallback, useMemo, useState } from "react";
import AccessLog from "./AccessLog.jsx";
import Brand from "./Brand.jsx";
import DoctorAppointments from "./DoctorAppointments.jsx";
import Medicines from "./Medicines.jsx";
import Patients from "./Patients.jsx";
import Schedule from "./Schedule.jsx";
import { Session } from "./session.js";
import { Appointments, CheckUps, Prescriptions, Profile, Reports } from "./records.jsx";

const PAGES = {
  patient: ["My appointments", "Book appointment", "Medicines", "Check-ups", "Reports", "Profile"],
  doctor: ["Booked appointments", "Schedule", "Patients"],
  reception: ["Schedule", "Patients", "Medicine stock"],
  admin: ["Patients", "Access log"],
};
const ROLE_NAMES = { patient: "Patient", doctor: "Doctor", reception: "Reception", admin: "Admin" };

export default function Shell({ session, onLogout }) {
  const { role, patient_id: patientId, name } = session;
  const [page, setPage] = useState(PAGES[role][0]);
  // The patient record a staff member has open.
  const [openPatient, setOpenPatient] = useState(null);
  // An appointment being rescheduled, carried to the schedule page.
  const [moving, setMoving] = useState(null);
  const logout = useCallback(onLogout, []);
  const value = useMemo(() => ({ session, logout }), [session, logout]);

  const schedulePage = role === "patient" ? "Book appointment" : "Schedule";

  function go(next) {
    setPage(next);
    setOpenPatient(null);
    setMoving(null);
  }

  function showPatient(id) {
    go("Patients");
    setOpenPatient(id);
  }

  function reschedule(appointment) {
    go(schedulePage);
    setMoving(appointment);
  }

  const content = {
    Schedule: <Schedule moving={moving} setMoving={setMoving} onOpenPatient={showPatient} />,
    "Book appointment": <Schedule moving={moving} setMoving={setMoving} />,
    "Booked appointments": <DoctorAppointments onOpenPatient={showPatient} />,
    "Access log": <AccessLog onOpenPatient={showPatient} />,
    Patients: <Patients openId={openPatient} setOpenId={setOpenPatient} onReschedule={reschedule} />,
    "Medicine stock": <Medicines />,
    "My appointments": (
      <Page title={`Hello, ${name.split(" ")[0]}`}>
        <Appointments patientId={patientId} onReschedule={reschedule} onBook={() => go("Book appointment")} />
      </Page>
    ),
    Medicines: <Page title="My medicines"><Prescriptions patientId={patientId} /></Page>,
    "Check-ups": <Page title="My check-ups"><CheckUps patientId={patientId} /></Page>,
    Reports: <Page title="My reports"><Reports patientId={patientId} /></Page>,
    Profile: <Page title="My profile"><Profile patientId={patientId} /></Page>,
  }[page];

  return (
    <Session.Provider value={value}>
      <div className="shell">
        <nav className="side">
          <Brand />
          <div className="nav">
            {PAGES[role].map((item) => (
              <button
                key={item}
                className={item === page ? "item active" : "item"}
                aria-current={item === page ? "page" : undefined}
                onClick={() => go(item)}
              >
                {item}
              </button>
            ))}
          </div>
          <div className="user">
            <span>
              <strong>{name}</strong>
              <small>{ROLE_NAMES[role]}</small>
            </span>
            <button onClick={logout}>Log out</button>
          </div>
        </nav>
        <main>{content}</main>
      </div>
    </Session.Provider>
  );
}

function Page({ title, children }) {
  return (
    <>
      <header>
        <h1>{title}</h1>
      </header>
      {children}
    </>
  );
}
