"""Apache vhost and reverse proxy rendering helpers."""

from __future__ import annotations

from .models import SiteConfig


def _render_common(site: SiteConfig) -> list[str]:
    lines = [f"    ServerName {site.server_name}"]
    if site.server_aliases:
        lines.append(f"    ServerAlias {' '.join(site.server_aliases)}")
    if site.document_root:
        lines.append(f'    DocumentRoot "{site.document_root}"')
    lines.append(f"    ErrorLog ${{APACHE_LOG_DIR}}/{site.name}_error.log")
    lines.append(f"    CustomLog ${{APACHE_LOG_DIR}}/{site.name}_access.log combined")

    if any(route.preserve_host for route in site.routes):
        lines.append("    ProxyPreserveHost On")
    for route in site.routes:
        lines.append(f'    ProxyPass "{route.path}" "{route.backend}"')
        lines.append(f'    ProxyPassReverse "{route.path}" "{route.backend}"')

    lines.extend(f"    {directive}" for directive in site.extra_directives)
    return lines


def render_site(site: SiteConfig) -> str:
    """Render one Apache site config file."""
    sections: list[str] = [f"# Managed by apache-agent. Site: {site.name}", ""]

    if site.listen_http:
        http_lines = ["<VirtualHost *:80>"]
        http_lines.extend(_render_common(site))
        if site.redirect_http_to_https and site.listen_https:
            http_lines.append("    RewriteEngine On")
            http_lines.append(
                f"    RewriteRule ^/(.*)$ https://{site.server_name}/$1 [R=301,L]"
            )
        http_lines.append("</VirtualHost>")
        sections.append("\n".join(http_lines))
        sections.append("")

    if site.listen_https:
        if site.tls is None:
            raise ValueError(f"site {site.name} has listen_https=true but missing tls config")
        https_lines = ["<VirtualHost *:443>"]
        https_lines.extend(_render_common(site))
        https_lines.extend(
            [
                "    SSLEngine on",
                f'    SSLCertificateFile "{site.tls.cert_file}"',
                f'    SSLCertificateKeyFile "{site.tls.key_file}"',
            ]
        )
        https_lines.append("</VirtualHost>")
        sections.append("\n".join(https_lines))

    return "\n".join(section for section in sections if section).rstrip() + "\n"
