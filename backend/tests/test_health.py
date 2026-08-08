from app.config import settings


def test_health_reports_status_and_integration_state(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    # conftest blanks the credentials, so both integrations must read as off.
    assert body["scraper_configured"] is False
    assert body["ai_configured"] is False


def test_settings_read_env_live_not_at_import(monkeypatch):
    assert settings.has_ai is False
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert settings.has_ai is True
