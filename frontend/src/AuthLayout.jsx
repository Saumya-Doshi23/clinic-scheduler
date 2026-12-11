import Brand from "./Brand.jsx";

export default function AuthLayout({ children }) {
  return (
    <main className="auth">
      <section className="auth-art">
        <Brand />
        <div>
          <h1>Every desk sees the same day.</h1>
          <p>Book a slot at one counter and it fills in on every other screen straight away.</p>
        </div>
        <ul className="sample" aria-hidden="true">
          <li className="taken"><time>10:00</time>Ravi Patel</li>
          <li className="arriving"><time>10:30</time>Meera Joshi</li>
          <li><time>11:00</time>Free</li>
        </ul>
      </section>
      <section className="auth-form">{children}</section>
    </main>
  );
}
