"""Reconciliation engine for Apache desired-state management."""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .models import DesiredState
from .render import render_site

logger = logging.getLogger(__name__)


@dataclass
class ReconcileResult:
    changed: bool
    messages: list[str]


class Reconciler:
    def __init__(
        self,
        *,
        config_path: Path,
        state_file: Path = Path("/var/lib/apache-agent/state.json"),
        sites_available: Path | None = None,
        sites_enabled: Path | None = None,
        apachectl_bin: str | None = None,
        dry_run: bool = False,
    ) -> None:
        self.config_path = config_path
        self.state_file = state_file
        self.sites_available = sites_available
        self.sites_enabled = sites_enabled
        self.apachectl_bin = apachectl_bin
        self.dry_run = dry_run

    def reconcile_once(self, prune_unmanaged: bool = False) -> ReconcileResult:
        desired = DesiredState.from_yaml_file(self.config_path)
        paths = desired.apache_paths
        sites_available = self.sites_available or Path(paths.sites_available)
        sites_enabled = self.sites_enabled or Path(paths.sites_enabled)
        apachectl_bin = self.apachectl_bin or paths.apachectl
        managed_prefix = paths.managed_prefix

        if not self.dry_run:
            sites_available.mkdir(parents=True, exist_ok=True)
            sites_enabled.mkdir(parents=True, exist_ok=True)
            self.state_file.parent.mkdir(parents=True, exist_ok=True)

        messages: list[str] = []
        changed = False

        for module_name in desired.required_modules:
            self._run([paths.a2enmod, module_name])
            messages.append(f"ensured module {module_name}")

        managed_files: dict[str, str] = {}
        should_enable: set[str] = set()

        for site in desired.sites:
            filename = f"{managed_prefix}{site.name}.conf"
            managed_files[filename] = render_site(site)

            destination = sites_available / filename
            if self._write_if_changed(destination, managed_files[filename]):
                changed = True
                messages.append(f"updated {destination}")

            if site.enabled:
                should_enable.add(filename)

        if prune_unmanaged:
            for conf in sorted(sites_available.glob(f"{managed_prefix}*.conf")):
                if conf.name in managed_files:
                    continue
                if not self.dry_run:
                    conf.unlink(missing_ok=True)
                changed = True
                messages.append(f"removed stale site file {conf}")

                enabled_link = sites_enabled / conf.name
                if enabled_link.exists():
                    self._run([paths.a2dissite, conf.name])
                    messages.append(f"disabled stale site {conf.name}")

        enabled_now = {
            path.name
            for path in sites_enabled.glob("*.conf")
            if path.is_symlink() or path.is_file()
        }

        for conf in sorted(should_enable - enabled_now):
            self._run([paths.a2ensite, conf])
            changed = True
            messages.append(f"enabled {conf}")

        for conf in sorted(enabled_now - should_enable):
            if conf.startswith(managed_prefix):
                self._run([paths.a2dissite, conf])
                changed = True
                messages.append(f"disabled {conf}")

        previous_fp = self._load_previous_fingerprint()
        current_fp = self._fingerprint(managed_files)
        if current_fp != previous_fp:
            changed = True

        if changed:
            self._run([apachectl_bin, "configtest"])
            self._run([apachectl_bin, "graceful"])
            messages.append("apache config validated and reloaded")
            if not self.dry_run:
                self._store_fingerprint(current_fp)
        else:
            messages.append("no changes")

        return ReconcileResult(changed=changed, messages=messages)

    def _run(self, args: Sequence[str]) -> None:
        if self.dry_run:
            logger.info("dry-run command: %s", " ".join(args))
            return
        completed = subprocess.run(args, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(
                f"command failed: {' '.join(args)}\n"
                f"stdout: {completed.stdout}\n"
                f"stderr: {completed.stderr}"
            )

    def _write_if_changed(self, path: Path, content: str) -> bool:
        if path.exists() and path.read_text(encoding="utf-8") == content:
            return False
        if self.dry_run:
            return True
        path.write_text(content, encoding="utf-8")
        return True

    @staticmethod
    def _fingerprint(entries: dict[str, str]) -> str:
        digest = hashlib.sha256()
        for name in sorted(entries):
            digest.update(name.encode("utf-8"))
            digest.update(b"\0")
            digest.update(entries[name].encode("utf-8"))
            digest.update(b"\0")
        return digest.hexdigest()

    def _load_previous_fingerprint(self) -> str:
        if not self.state_file.exists():
            return ""
        try:
            payload = json.loads(self.state_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return ""
        return str(payload.get("fingerprint", ""))

    def _store_fingerprint(self, fingerprint: str) -> None:
        payload = {"fingerprint": fingerprint}
        self.state_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
