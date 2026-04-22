"""Data models and parser for desired Apache state."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ApachePaths:
    """Locations and command names used for reconciliation."""

    sites_available: str = "/etc/apache2/sites-available"
    sites_enabled: str = "/etc/apache2/sites-enabled"
    apachectl: str = "apachectl"
    a2enmod: str = "a2enmod"
    a2ensite: str = "a2ensite"
    a2dissite: str = "a2dissite"
    managed_prefix: str = "apache-agent-"


@dataclass(frozen=True)
class ProxyRoute:
    """Reverse proxy route mapping URL path to backend."""

    path: str
    backend: str
    websocket: bool = False
    preserve_host: bool = True


@dataclass(frozen=True)
class SiteTLS:
    cert_file: str
    key_file: str


@dataclass(frozen=True)
class SiteConfig:
    """Single website/reverse proxy virtual host definition."""

    name: str
    enabled: bool
    server_names: list[str]
    listen_http: bool = True
    listen_https: bool = False
    redirect_http_to_https: bool = False
    document_root: str | None = None
    tls: SiteTLS | None = None
    routes: list[ProxyRoute] = field(default_factory=list)
    extra_directives: list[str] = field(default_factory=list)

    @property
    def server_name(self) -> str:
        return self.server_names[0]

    @property
    def server_aliases(self) -> list[str]:
        return self.server_names[1:]


@dataclass(frozen=True)
class DesiredState:
    """Top-level desired state."""

    apache_paths: ApachePaths
    sites: list[SiteConfig]
    required_modules: list[str] = field(default_factory=list)

    @classmethod
    def from_yaml_file(cls, path: Path) -> DesiredState:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ValueError("config root must be a mapping")
        return parse_desired_state(raw)


def _require_str(name: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _ensure_str_list(name: str, value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list of strings")
    return [_require_str(name, item) for item in value]


def parse_apache_paths(data: dict[str, Any]) -> ApachePaths:
    return ApachePaths(
        sites_available=str(data.get("sites_available", "/etc/apache2/sites-available")),
        sites_enabled=str(data.get("sites_enabled", "/etc/apache2/sites-enabled")),
        apachectl=str(data.get("apachectl", "apachectl")),
        a2enmod=str(data.get("a2enmod", "a2enmod")),
        a2ensite=str(data.get("a2ensite", "a2ensite")),
        a2dissite=str(data.get("a2dissite", "a2dissite")),
        managed_prefix=str(data.get("managed_prefix", "apache-agent-")),
    )


def parse_proxy_route(data: dict[str, Any]) -> ProxyRoute:
    path = _require_str("route path", data.get("path"))
    if not path.startswith("/"):
        raise ValueError("route path must start with '/'")
    backend = _require_str("route backend", data.get("backend"))
    return ProxyRoute(
        path=path,
        backend=backend,
        websocket=bool(data.get("websocket", False)),
        preserve_host=bool(data.get("preserve_host", True)),
    )


def parse_site(data: dict[str, Any]) -> SiteConfig:
    name = _require_str("site name", data.get("name"))
    server_names = _ensure_str_list("site server_names", data.get("server_names"))
    if not server_names:
        raise ValueError(f"site {name} must include at least one server name")

    enabled = bool(data.get("enabled", True))
    listen_http = bool(data.get("listen_http", True))
    listen_https = bool(data.get("listen_https", False))
    redirect_http_to_https = bool(data.get("redirect_http_to_https", False))

    document_root = data.get("document_root")
    if document_root is not None:
        document_root = _require_str("site document_root", document_root)

    routes_raw = data.get("routes", [])
    if not isinstance(routes_raw, list):
        raise ValueError("site routes must be a list")
    routes = [parse_proxy_route(route) for route in routes_raw]

    if not document_root and not routes:
        raise ValueError(f"site {name} needs document_root or at least one route")

    tls: SiteTLS | None = None
    tls_raw = data.get("tls")
    if tls_raw is not None:
        if not isinstance(tls_raw, dict):
            raise ValueError("site tls must be an object")
        cert = _require_str("site tls cert_file", tls_raw.get("cert_file"))
        key = _require_str("site tls key_file", tls_raw.get("key_file"))
        tls = SiteTLS(cert_file=cert, key_file=key)

    if listen_https and tls is None:
        raise ValueError(
            f"site {name} listen_https=true requires tls.cert_file and tls.key_file"
        )

    extra_directives = _ensure_str_list(
        "site extra_directives", data.get("extra_directives")
    )

    return SiteConfig(
        name=name,
        enabled=enabled,
        server_names=server_names,
        listen_http=listen_http,
        listen_https=listen_https,
        redirect_http_to_https=redirect_http_to_https,
        document_root=document_root,
        tls=tls,
        routes=routes,
        extra_directives=extra_directives,
    )


def parse_desired_state(data: dict[str, Any]) -> DesiredState:
    paths_raw = data.get("apache_paths", {})
    if not isinstance(paths_raw, dict):
        raise ValueError("apache_paths must be a mapping")
    apache_paths = parse_apache_paths(paths_raw)

    sites_raw = data.get("sites")
    if not isinstance(sites_raw, list) or not sites_raw:
        raise ValueError("sites must be a non-empty list")
    sites = [parse_site(site) for site in sites_raw]

    names = [site.name for site in sites]
    if len(names) != len(set(names)):
        raise ValueError("site names must be unique")

    required_modules = _ensure_str_list("required_modules", data.get("required_modules"))
    return DesiredState(apache_paths=apache_paths, sites=sites, required_modules=required_modules)
