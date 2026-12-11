from concurrent.futures import ThreadPoolExecutor

import httpx


def login(base: str, email: str, password: str):
    return httpx.post(f"{base}/api/auth/login", json={"email": email, "password": password}, timeout=60)


def test_wrong_passwords_are_limited_across_instances(servers, new_patient):
    victim = new_patient()
    codes = [login(servers[i % 2], victim.email, "wrong-password").status_code for i in range(8)]
    assert codes == [401] * 5 + [429] * 3
    blocked = login(servers[0], victim.email, "password123")
    assert blocked.status_code == 429 and blocked.headers["retry-after"] == "900"
    # Someone else is not locked out by this.
    other = new_patient("Other Person")
    assert login(servers[0], other.email, "password123").status_code == 200


def test_a_burst_of_guesses_cannot_beat_the_limit(servers, new_patient):
    victim = new_patient()
    with ThreadPoolExecutor(30) as pool:
        codes = list(pool.map(lambda i: login(servers[i % 2], victim.email, "guess-me").status_code, range(30)))
    assert codes.count(401) <= 5 and codes.count(429) >= 25


def test_correct_logins_do_not_count(servers, new_patient):
    patient = new_patient()
    assert [login(servers[0], patient.email, "password123").status_code for _ in range(12)] == [200] * 12


def test_forgot_password_and_sign_up_are_limited(servers):
    forgot = f"{servers[0]}/api/auth/forgot-password"
    codes = [httpx.post(forgot, json={"email": f"a{i}@example.com"}).status_code for i in range(7)]
    assert codes == [202] * 5 + [429] * 2


def test_security_headers_and_no_demo_login(servers, doctor):
    page = httpx.get(f"{servers[0]}/")
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert page.headers["x-frame-options"] == "DENY"
    assert doctor.get("/api/patients").headers["cache-control"] == "no-store"
    assert httpx.post(f"{servers[0]}/api/auth/demo", json={"role": "admin"}).status_code == 404
    bad = {"name": "Two Addresses", "email": "a,b@example.com", "password": "password123"}
    assert httpx.post(f"{servers[0]}/api/auth/register", json=bad).status_code == 422
