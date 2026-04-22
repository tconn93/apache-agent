from apache_agent.models import ProxyRoute, SiteConfig, SiteTLS
from apache_agent.render import render_site


def test_render_site_contains_proxy_and_tls_lines() -> None:
    site = SiteConfig(
        name="example-web",
        enabled=True,
        server_names=["example.com", "www.example.com"],
        document_root="/var/www/example",
        listen_http=True,
        listen_https=True,
        routes=[ProxyRoute(path="/api/", backend="http://127.0.0.1:3001/")],
        tls=SiteTLS(
            cert_file="/etc/letsencrypt/live/example.com/fullchain.pem",
            key_file="/etc/letsencrypt/live/example.com/privkey.pem",
        ),
    )
    rendered = render_site(site)

    assert "ServerName example.com" in rendered
    assert "ServerAlias www.example.com" in rendered
    assert 'ProxyPass "/api/" "http://127.0.0.1:3001/"' in rendered
    assert 'SSLCertificateFile "/etc/letsencrypt/live/example.com/fullchain.pem"' in rendered
    assert "<VirtualHost *:80>" in rendered
    assert "<VirtualHost *:443>" in rendered
