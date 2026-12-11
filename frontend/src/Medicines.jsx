import { useState } from "react";
import { useLoad, useSession } from "./session.js";

export default function Medicines() {
  const { call } = useSession();
  const { data, error, reload } = useLoad("/medicines");
  const [problem, setProblem] = useState("");

  async function submit(event, path, body) {
    event.preventDefault();
    const form = event.target;
    setProblem("");
    try {
      await call(path, { body: body(new FormData(form)) });
      form.reset();
      reload();
    } catch (err) {
      setProblem(err.message);
    }
  }

  const low = data?.filter((m) => m.stock <= m.low_at).length ?? 0;
  return (
    <>
      <header>
        <div>
          <h1>Medicine stock</h1>
          <p className="sub">{low ? `${low} running low` : "Nothing is running low"}</p>
        </div>
      </header>
      <form
        className="card inline"
        onSubmit={(e) => submit(e, "/medicines", (f) => ({ name: f.get("name"), stock: Number(f.get("stock")) }))}
      >
        <label className="grow">New medicine<input name="name" required minLength={2} maxLength={80} /></label>
        <label>Opening stock<input name="stock" type="number" min={0} max={100000} required /></label>
        <button className="primary">Add medicine</button>
      </form>
      {(error || problem) && <p className="error" role="alert">{error || problem}</p>}
      <ul className="list">
        {data?.map((m) => (
          <li key={m.id} className="row">
            <div>
              <strong>{m.name}</strong>
              <small>{m.stock} in stock</small>
            </div>
            <form
              className="actions"
              onSubmit={(e) => submit(e, `/medicines/${m.id}/stock`, (f) => ({ add: Number(f.get("add")) }))}
            >
              {m.stock <= m.low_at && <span className="tag warn">Low stock</span>}
              <input name="add" type="number" min={1} max={100000} required placeholder="Qty" aria-label={`Quantity to add to ${m.name}`} />
              <button className="small">Add stock</button>
            </form>
          </li>
        ))}
      </ul>
    </>
  );
}
