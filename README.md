# apache-agent

A desired-state AI agent for Apache on VM infrastructure.

This project reconciles Apache vhosts so one VM can:

- host static websites
- reverse proxy APIs/backends
- keep enabled sites/modules aligned with a YAML config

## Features

- Config-driven Apache vhost generation (`sites-available/*.conf`)
- Declarative site enable/disable (`a2ensite` / `a2dissite`)
- Declarative module enablement (`a2enmod`)
- Safe apply path: `apachectl configtest` before reload
- Optional daemon loop for continuous convergence
- Dry-run mode for previews

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
cp examples/desired-state.example.yaml desired-state.yaml
apache-agent --config desired-state.yaml --dry-run --once
```

Apply for real (requires root to write Apache paths):

```bash
sudo apache-agent --config desired-state.yaml --once
```

Run continuously:

```bash
sudo apache-agent --config desired-state.yaml --interval-seconds 30
```

## Desired state format

Top-level keys:

- `apache_paths` (optional command/path overrides)
- `required_modules` (optional)
- `sites` (required list)

Per site:

- `name` (unique, used for `<name>.conf`)
- `enabled` (optional; defaults true)
- `server_names` (list, first is ServerName, rest are ServerAlias)
- `document_root` (optional if `routes` present)
- `listen_http` / `listen_https` (https defaults false)
- `routes` (optional list of `{path, backend, preserve_host}`)
- `tls.cert_file` / `tls.key_file` (required if `listen_https: true`)
- `extra_directives` (optional raw Apache directives)

Site names are prefixed as `apache-agent-<name>.conf` so the agent only manages
its own generated files.

See `examples/desired-state.example.yaml`.

## Systemd

Use `deploy/systemd/apache-agent.service` as a template.

## Tests

```bash
pytest -q
```

