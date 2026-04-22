import pytest

from apache_agent.models import parse_desired_state


def test_parse_desired_state_rejects_duplicate_names() -> None:
    with pytest.raises(ValueError, match="site names must be unique"):
        parse_desired_state(
            {
                "sites": [
                    {
                        "name": "same",
                        "server_names": ["a.example.com"],
                        "listen_http": True,
                        "document_root": "/srv/a",
                    },
                    {
                        "name": "same",
                        "server_names": ["b.example.com"],
                        "listen_http": True,
                        "document_root": "/srv/b",
                    },
                ]
            }
        )


def test_parse_desired_state_accepts_expected_schema() -> None:
    state = parse_desired_state(
        {
            "required_modules": ["proxy", "proxy_http"],
            "sites": [
                {
                    "name": "app",
                    "enabled": True,
                    "server_names": ["app.example.com", "www.app.example.com"],
                    "listen_http": True,
                    "listen_https": True,
                    "tls": {
                        "cert_file": "/etc/ssl/certs/app.pem",
                        "key_file": "/etc/ssl/private/app.key",
                    },
                    "routes": [
                        {"path": "/api/", "backend": "http://127.0.0.1:4000/"},
                    ],
                }
            ],
        }
    )
    assert state.required_modules == ["proxy", "proxy_http"]
    assert state.sites[0].server_name == "app.example.com"
    assert state.sites[0].server_aliases == ["www.app.example.com"]

