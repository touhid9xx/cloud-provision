"""Observability config artifacts: dashboard JSON sanity + scrape wiring text."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
PROM_DIR = REPO / "infrastructure" / "observability" / "prometheus"
GRAFANA_DIR = REPO / "infrastructure" / "observability" / "grafana"


def test_dashboard_is_valid_with_expected_panels() -> None:
    dashboard = json.loads((GRAFANA_DIR / "dashboards" / "portal-overview.json").read_text())

    assert dashboard["title"] == "Portal Overview"
    assert dashboard["uid"] == "portal-overview"
    titles = {panel["title"] for panel in dashboard["panels"]}
    assert {"Backend up", "Request rate", "Error ratio (5xx)", "Latency p95"} <= titles
    exprs = " ".join(
        target.get("expr", "")
        for panel in dashboard["panels"]
        for target in panel.get("targets", [])
    )
    assert "http_requests_total" in exprs
    assert "http_request_duration_seconds_bucket" in exprs


def test_prometheus_config_scrapes_the_backend_metrics() -> None:
    yaml = pytest.importorskip("yaml")
    config = yaml.safe_load((PROM_DIR / "prometheus.yml").read_text())

    jobs = {job["job_name"]: job for job in config["scrape_configs"]}
    assert jobs["portal-backend"]["metrics_path"] == "/metrics"
    target = jobs["portal-backend"]["static_configs"][0]["targets"][0]
    assert target == "host.docker.internal:8000"
    assert config["rule_files"] == ["alerts.yml"]


def test_alert_rules_and_grafana_provisioning_reference_each_other() -> None:
    alerts = (PROM_DIR / "alerts.yml").read_text()
    assert "PortalBackendDown" in alerts
    assert "up{job=" in alerts

    datasource = (GRAFANA_DIR / "provisioning" / "datasources" / "prometheus.yaml").read_text()
    assert "uid: prometheus" in datasource
    assert "http://prometheus:9090" in datasource
    provider = (GRAFANA_DIR / "provisioning" / "dashboards" / "provider.yaml").read_text()
    assert "/var/lib/grafana/dashboards" in provider
