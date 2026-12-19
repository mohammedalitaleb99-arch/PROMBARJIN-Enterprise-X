from app.online import _allowed


def test_source_allowlist_requires_https_and_exact_domain_boundary():
    assert _allowed("https://www.sec.gov/Archives/edgar/data")
    assert _allowed("https://research.iea.org/report")
    assert not _allowed("http://www.sec.gov/")
    assert not _allowed("https://sec.gov.evil.example/")
    assert not _allowed("https://evilsec.gov/")
    assert not _allowed("https://www.sec.gov:8443/")
    assert not _allowed("https://user:password@www.sec.gov/")
    assert not _allowed("file:///etc/passwd")


def test_source_allowlist_rejects_malformed_ports():
    assert not _allowed("https://www.sec.gov:invalid/")


def test_production_api_gate_requires_postgres_and_shared_token(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_module
    from app.main import app

    client = TestClient(app)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_AUTH_TOKEN", "t" * 48)

    monkeypatch.setattr(main_module, "database_url", lambda: "")
    assert client.get("/api/state").status_code == 503

    monkeypatch.setattr(main_module, "database_url", lambda: "postgresql://configured")
    monkeypatch.delenv("API_AUTH_TOKEN", raising=False)
    assert client.get("/api/state").status_code == 503

    token = "t" * 48
    monkeypatch.setenv("API_AUTH_TOKEN", token)
    response = client.get("/api/not-a-route", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 404

    monkeypatch.setenv("APP_ENV", "development")
