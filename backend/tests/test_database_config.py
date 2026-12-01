from app.database import normalize_database_url


def test_postgres_urls_use_the_installed_psycopg_driver():
    url = normalize_database_url("postgres://user:password@db.example:5432/commerce")

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "user"
    assert url.password == "password"

    legacy_url = normalize_database_url(
        "postgresql://user:password@db.example:5432/commerce"
    )
    assert legacy_url.drivername == "postgresql+psycopg"


def test_explicit_psycopg_url_is_preserved():
    url = normalize_database_url(
        "postgresql+psycopg://user:password@db.example:5432/commerce"
    )

    assert url.drivername == "postgresql+psycopg"
