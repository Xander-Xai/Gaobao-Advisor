"""Deployment contract for the monitoring / alerting stack.

The monitoring stack used to start cleanly while being completely inert:

* ``prometheus.yml`` declared ``rule_files: /etc/prometheus/rules/*.yml`` but no
  Compose file ever mounted that directory, so **zero** alert rules loaded.
* ``alertmanager.yml`` used ``${SLACK_WEBHOOK_URL}`` / ``${SMTP_PASSWORD}``.
  Alertmanager does not expand environment variables, so the container failed
  its own config validation and could never deliver an alert.
* ``prometheus.yml`` scraped ``redis:6379``, ``node-exporter:9100`` and
  ``nginx:9113`` although none of those endpoints existed, which made the
  unscoped ``up == 0`` alert fire permanently.
* ``docker-compose.monitoring.yml`` mounted a full ``nginx.conf`` (an
  ``events{}``/``http{}`` file) as a ``conf.d`` include, which is a syntax
  error, and redefined ``api``/``redis``/``nginx``, silently dropping the
  production ``env_file`` binding.

These tests are the regression gate for that class of defect: they assert the
wiring, not just the presence of a YAML file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
MONITORING_DIR = REPO_ROOT / "monitoring"
COMPOSE_FILES = [
    REPO_ROOT / "docker-compose.monitoring.yml",
    REPO_ROOT / "docker-compose.prod.yml",
]
RULE_FILES = [
    MONITORING_DIR / "rules" / "alerts.yml",
    REPO_ROOT / "deploy" / "prometheus" / "alert_rules.yml",
]

# Metrics produced outside the application: the Python client, the standard
# process collector, Prometheus itself and the exporters the stack runs.
_EXTERNAL_METRIC_NAMES = {
    "up",
    "scrape_duration_seconds",
    "scrape_samples_scraped",
    "scrape_samples_post_metric_relabeling",
    "scrape_series_added",
}
_EXTERNAL_METRIC_PREFIXES = (
    "process_",
    "node_",
    "redis_",
    "nginx_",
    "go_",
    "promhttp_",
)
_PROMQL_FUNCTIONS = {
    "sum",
    "rate",
    "avg_over_time",
    "clamp_min",
    "clamp_max",
    "histogram_quantile",
    "increase",
    "by",
    "le",
    "and",
    "or",
    "on",
    "unless",
    "offset",
    "absent",
    "absent_over_time",
}


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _compose_services() -> dict[str, dict]:
    """Merge the monitoring overlay with the base production Compose file."""
    merged: dict[str, dict] = {}
    for path in COMPOSE_FILES:
        for name, spec in (_load_yaml(path).get("services") or {}).items():
            merged.setdefault(name, {}).update(spec or {})
    return merged


def _prometheus_scrape_targets() -> dict[str, list[str]]:
    config = _load_yaml(MONITORING_DIR / "prometheus.yml")
    targets: dict[str, list[str]] = {}
    for job in config.get("scrape_configs") or []:
        name = job.get("job_name")
        if not name:
            continue
        hosts: list[str] = []
        for static in job.get("static_configs") or []:
            for target in static.get("targets") or []:
                hosts.append(str(target).split(":")[0])
        targets[name] = hosts
    return targets


def _all_rules() -> list[dict]:
    rules: list[dict] = []
    for path in RULE_FILES:
        config = _load_yaml(path)
        for group in config.get("groups") or []:
            rules.extend(group.get("rules") or [])
    return rules


class TestPrometheusRuleFilesAreMounted:
    def test_rule_files_glob_is_mounted_by_the_monitoring_compose(self):
        prometheus = _load_yaml(REPO_ROOT / "docker-compose.monitoring.yml")["services"]["prometheus"]
        mounts = " ".join(str(item) for item in prometheus.get("volumes") or [])
        assert "/etc/prometheus/rules" in mounts, (
            "prometheus.yml points rule_files at /etc/prometheus/rules/*.yml but the "
            "monitoring Compose file does not mount it — no alert rule would ever load"
        )

    def test_every_rule_file_in_the_repo_is_mounted(self):
        prometheus = _load_yaml(REPO_ROOT / "docker-compose.monitoring.yml")["services"]["prometheus"]
        mounts = [str(item) for item in prometheus.get("volumes") or []]
        assert any("./monitoring/rules" in item for item in mounts)
        assert any("deploy/prometheus/alert_rules.yml" in item for item in mounts)

    def test_declared_rule_files_contain_at_least_one_rule(self):
        for path in RULE_FILES:
            assert path.is_file(), f"referenced alert rule file is missing: {path}"
            assert _all_rules(), f"no alert rules parsed from {path}"


class TestAlertmanagerConfiguration:
    def test_no_environment_variable_interpolation(self):
        """Alertmanager does not expand ${VAR}; it fails its own config check."""
        config = _load_yaml(MONITORING_DIR / "alertmanager.yml")
        offenders = re.findall(
            r"\$\{[A-Za-z_][A-Za-z0-9_]*\}",
            json.dumps(config, ensure_ascii=False),
        )
        assert not offenders, (
            f"alertmanager.yml uses ${{VAR}} placeholders that Alertmanager cannot expand: {offenders}"
        )

    def test_credentials_are_read_from_mounted_secret_files(self):
        config = _load_yaml(MONITORING_DIR / "alertmanager.yml")
        global_cfg = config.get("global") or {}
        assert global_cfg.get("slack_api_url_file"), "Slack credential must use slack_api_url_file"
        assert global_cfg.get("smtp_auth_password_file"), "SMTP credential must use smtp_auth_password_file"

    def test_secret_files_are_mounted_and_created_untracked_at_deploy_time(self):
        alertmanager = _load_yaml(REPO_ROOT / "docker-compose.monitoring.yml")["services"]["alertmanager"]
        mounts = " ".join(str(item) for item in alertmanager.get("volumes") or [])
        assert "runtime-secrets:/run/secrets" in mounts
        deploy_script = (REPO_ROOT / "scripts" / "deploy_monitoring.sh").read_text(encoding="utf-8")
        assert "chmod 600 monitoring/runtime-secrets/slack_webhook_url" in deploy_script
        assert "monitoring/runtime-secrets/" in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")

    def test_no_unmounted_template_glob(self):
        config = _load_yaml(MONITORING_DIR / "alertmanager.yml")
        templates = config.get("templates") or []
        if templates:
            alertmanager = _load_yaml(REPO_ROOT / "docker-compose.monitoring.yml")["services"]["alertmanager"]
            mounts = " ".join(str(item) for item in alertmanager.get("volumes") or [])
            assert "/etc/alertmanager/templates" in mounts, (
                "Alertmanager declares templates but the Compose service does not mount them"
            )


class TestScrapeTargetsResolveToRealServices:
    def test_every_scrape_target_host_is_a_compose_service(self):
        services = _compose_services()
        for job, hosts in _prometheus_scrape_targets().items():
            for host in hosts:
                if host in {"localhost"}:
                    continue
                assert host in services, (
                    f"Prometheus job '{job}' scrapes '{host}' but no Compose service defines it — "
                    "the target would be permanently down and fire the ServiceDown alert"
                )

    def test_redis_is_scraped_through_an_exporter(self):
        targets = _prometheus_scrape_targets()
        assert "redis" in targets
        assert all(host.endswith("redis-exporter") for host in targets["redis"]), (
            "redis does not serve an HTTP endpoint; it must be scraped through redis_exporter"
        )

    def test_service_down_alert_is_scoped_to_the_api_job(self):
        """An unscoped `up == 0` pages permanently for optional profile services."""
        rules = {rule["alert"]: rule for rule in _all_rules() if "alert" in rule}
        assert "ServiceDown" in rules
        expression = str(rules["ServiceDown"].get("expr"))
        assert 'job="gaokao-api"' in expression, (
            "ServiceDown must be scoped to the always-on API job, otherwise optional "
            "profile services (nginx) trigger a permanent critical"
        )


class TestAlertMetricsHaveProducers:
    def test_alert_expressions_only_reference_exported_metrics(self):
        """A metric that no code exports makes an alert unusable."""
        exported = _exported_metric_names()
        missing = set()
        for rule in _all_rules():
            for name in _metric_identifiers(str(rule.get("expr", ""))):
                if name in exported or name in _EXTERNAL_METRIC_NAMES or name in _PROMQL_FUNCTIONS:
                    continue
                if name.startswith(_EXTERNAL_METRIC_PREFIXES):
                    continue
                # Histogram families expose the base name plus _bucket/_sum/_count.
                if any(name.startswith(f"{base}_") for base in exported):
                    continue
                missing.add(name)
        assert not missing, f"alert rules reference metrics with no exporter: {sorted(missing)}"

    def test_user_satisfaction_alert_requires_a_sample_size(self):
        rules = {rule["alert"]: rule for rule in _all_rules() if "alert" in rule}
        assert "LowUserSatisfaction" in rules
        expression = str(rules["LowUserSatisfaction"].get("expr"))
        assert "quality_user_satisfaction_sample_size" in expression, (
            "the satisfaction alert must require a minimum sample size, otherwise an empty feedback table pages forever"
        )


def _exported_metric_names() -> set[str]:
    """Collect every Prometheus metric name the application registers."""
    names: set[str] = set()
    sources = [
        REPO_ROOT / "server" / "metrics.py",
        REPO_ROOT / "server" / "observability" / "agent_trace.py",
    ]
    pattern = re.compile(r"\b(?:Counter|Gauge|Histogram|Summary)\(\s*[\"']([a-zA-Z_:][a-zA-Z0-9_:]*)[\"']")
    for path in sources:
        if not path.is_file():
            continue
        names.update(pattern.findall(path.read_text(encoding="utf-8")))
    return names


def _metric_identifiers(expression: str) -> set[str]:
    """Extract the metric names used by a PromQL expression.

    Label matcher values (``job="gaokao-api"``) and label names must not be
    mistaken for metrics, so string literals and label blocks are removed
    before the identifiers are collected.
    """
    without_strings = re.sub(r"'[^']*'|\"[^\"]*\"", " ", expression)
    # Keep the metric name that precedes a label selector, drop the selector.
    collapsed = re.sub(r"([a-zA-Z_:][a-zA-Z0-9_:]*)\s*\{[^{}]*\}", r"\1", without_strings)
    collapsed = re.sub(r"\[[^\]]*\]", " ", collapsed)
    candidates = set(re.findall(r"[a-zA-Z_:][a-zA-Z0-9_:]*", collapsed))
    return {name for name in candidates if "_" in name or name.startswith(("http", "up", "process", "node", "redis"))}


class TestMonitoringComposeIsAdditiveOnly:
    def test_monitoring_compose_does_not_redefine_core_services(self):
        """Redefining api/redis/nginx here silently replaced production wiring."""
        services = _load_yaml(REPO_ROOT / "docker-compose.monitoring.yml")["services"]
        for forbidden in ("api", "redis", "frontend", "nginx"):
            assert forbidden not in services, (
                f"docker-compose.monitoring.yml must not redefine '{forbidden}'; the overlay "
                "replaces the production definition instead of extending it"
            )

    def test_no_nginx_conf_is_mounted_as_a_conf_d_include(self):
        """nginx.conf is a full events{}/http{} file and is invalid in conf.d."""
        raw = (REPO_ROOT / "docker-compose.monitoring.yml").read_text(encoding="utf-8")
        assert "conf.d/default.conf" not in raw

    def test_images_are_version_pinned(self):
        services = _load_yaml(REPO_ROOT / "docker-compose.monitoring.yml")["services"]
        for name, spec in services.items():
            image = str(spec.get("image") or "")
            assert ":" in image, f"service '{name}' image '{image}' is not version pinned"
            assert not image.endswith(":latest"), f"service '{name}' must not use a :latest image"


class TestNginxStubStatus:
    @pytest.mark.parametrize("config", ["nginx.conf", "nginx.demo.conf"])
    def test_nginx_exposes_a_restricted_stub_status_endpoint(self, config):
        raw = (REPO_ROOT / config).read_text(encoding="utf-8")
        assert "stub_status;" in raw, f"{config} must expose stub_status for nginx-prometheus-exporter"
        assert "allow 10.0.0.0/8;" in raw, f"{config} must restrict stub_status to private networks"
        assert "deny all;" in raw
