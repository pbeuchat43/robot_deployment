"""Operate the selected systemd web unit and inspect what its HTTPS clients see."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
from http.client import HTTPException, HTTPSConnection
import json
from pathlib import Path
import ssl
import subprocess
import sys
import time

from . import services
from .commands import resolve_site
from .configuration import Inputs, absolute, load, require
from .maintenance import current
from .records import locked


def service_states(names):
    properties = "Id,LoadState,ActiveState,SubState,UnitFileState,MainPID"
    result = subprocess.run(["systemctl", "--user", "show", "--property=" + properties, *names],
                            capture_output=True, text=True, timeout=3)
    units = {}
    for block in result.stdout.strip().split("\n\n"):
        fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        units[fields.get("Id")] = fields
    rows = []
    for name in names:
        fields = units.get(name, {})
        rows.append(dict(unit=name, active=fields.get("ActiveState", "unknown"),
                         detail=fields.get("SubState") if fields.get("LoadState") == "loaded"
                         else fields.get("LoadState", "unknown"),
                         startup=fields.get("UnitFileState") or "unknown", pid=int(fields.get("MainPID") or 0)))
    return rows, result.stderr.strip() if result.returncode else ""


def browser_status(site, revision):
    """Use the advertised host and configured certificate, without auth, proxies or redirects."""
    network = site["network"]
    try:
        context = ssl.create_default_context(cafile=site["credentials"]["tls_certificate_file"])
        context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        connection = HTTPSConnection(network["hostname"], network["web_port"], context=context, timeout=2)
        try:
            connection.request("GET", "/api/status")
            response = connection.getresponse()
            if response.status != 200:
                return dict(https=f"HTTP {response.status}")
            payload = response.read(1024 * 1024 + 1)
            require(len(payload) <= 1024 * 1024, "Status response exceeds 1 MiB")
        finally:
            connection.close()
        snapshot = json.loads(payload)
        require(isinstance(snapshot, dict) and snapshot.get("api_version") == 1
                and type(snapshot.get("fresh")) is bool, "Unexpected runtime status response")
        result = dict(https="verified", manager_data="stale")
        if snapshot["fresh"]:
            result["manager_data"] = ("fresh" if snapshot.get("config_revision") == revision
                                      and snapshot.get("robot_id") == site["robot_id"] else "different profile")
        if isinstance(snapshot.get("age_seconds"), (float, int)):
            result["age_seconds"] = round(snapshot["age_seconds"], 1)
        if snapshot.get("error"):
            result["reason"] = snapshot["error"]
        return result
    except (OSError, HTTPException, ValueError) as exc:
        return dict(https="unavailable", reason=str(exc))


def status(site, release, revision):
    manager, web = services.names(site)
    rows, problem = service_states((web, manager))
    web_state = rows[0]["active"]
    probe = (dict(https="not checked") if web_state in ("inactive", "failed", "deactivating")
             else browser_status(site, revision))
    if rows[0]["detail"] == "dead" and web_state == "inactive":
        health = "stopped"
    elif all(row["active"] == "active" for row in rows) and probe.get("manager_data") == "fresh":
        health = "ready"
    else:
        health = "degraded"
    origin = services.web_origin(site)
    linger = subprocess.run(["loginctl", "show-user", site["runtime_account"], "-p", "Linger", "--value"],
                            capture_output=True, text=True, timeout=3)
    result = dict(web=health, dashboard=origin + "/", video=origin + "/video", release=release,
                  browser_check=probe, services=rows, account_linger=linger.stdout.strip() or "unknown")
    if problem:
        result["service_error"] = problem
    if health == "degraded":
        result["logs"] = f"journalctl --user -u {web} -u {manager} -n 30"
    return result


def operate(site_path=None, definitions=None, *, action):
    requested = Inputs().read(resolve_site(site_path))
    root = absolute(requested["storage"]["installation_root"], "installation_root")

    def selection():
        release = current(requested)
        require(release, "No release is selected for this site")
        directory = root / "releases" / release
        site = load(directory / "site.snapshot.json", definitions or directory / "definitions")["site"]
        for key in ("runtime_account", "robot_id", "storage"):
            require(site[key] == requested[key], f"Site {key} differs from the selected release")
        require(site["runtime_namespace"] == requested.get("runtime_namespace", "robot"),
                "Site namespace differs from the selected release")
        revision = json.loads((directory / "profile.identity.json").read_text())["config_revision"]
        return site, release, revision

    if action == "status":
        return status(*selection())
    require(action in ("start", "stop", "restart"), "Unknown web service action")
    with locked(root):
        site, release, revision = selection()
        manager, web = services.names(site)
        required = (web,) if action == "stop" else (manager, web)
        services.verify_owned(site, Path.home() / ".config/systemd/user", required=required)
        subprocess.run(["systemctl", "--user", action, web], check=True, stdout=sys.stderr)
        result = status(site, release, revision)
        # Type=simple becomes active before HTTPS has bound or received its first snapshot.
        deadline = time.monotonic() + 5
        while (action != "stop" and result["web"] != "ready" and result["services"][0]["active"] == "active"
               and time.monotonic() < deadline):
            time.sleep(.25)
            result = status(site, release, revision)
        return dict(action=action, **result)
