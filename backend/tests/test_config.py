"""Settings helpers that production hosting depends on."""

from urllib.parse import urlsplit

from config import Settings


def make(**kw):
    return Settings(_env_file=None, **kw)


def test_database_url_carries_the_ssl_mode():
    s = make(db_host="db.example.com", db_port=5432, db_name="postgres", db_user="postgres", db_password="pw", db_sslmode="require")
    assert s.database_url == "postgresql://postgres:pw@db.example.com:5432/postgres?sslmode=require"


def test_database_url_default_mode_is_prefer_for_local_development():
    assert make().database_url.endswith("?sslmode=prefer")


def test_special_characters_in_the_database_password_are_escaped():
    s = make(db_user="postgres.abcd", db_password="p@ss:w/rd#1?x", db_host="h")
    parts = urlsplit(s.database_url)
    assert parts.hostname == "h" and parts.path == "/requirements_ai"
    assert parts.password == "p%40ss%3Aw%2Frd%231%3Fx" and parts.username == "postgres.abcd"


def test_cors_origins_and_authorized_parties_parse_comma_lists():
    s = make(cors_origins="https://a.example, https://b.example ,", clerk_authorized_parties=" https://a.example,https://b.example")
    assert s.cors_origins_list == ["https://a.example", "https://b.example"]
    assert s.authorized_parties_list == ["https://a.example", "https://b.example"]
    assert make(cors_origins="").cors_origins_list == ["*"]
    assert make().authorized_parties_list == []
