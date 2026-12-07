from app.database import _database_url_from_env


def test_neon_integration_database_url_is_used_when_other_urls_are_unset(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.setenv("POSTGRES_DATABASE_URL", "postgresql://example/database")

    assert _database_url_from_env() == "postgresql://example/database"
