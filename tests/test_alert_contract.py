from app.models import MAX_FINGERPRINT_LENGTH, Incident
from app.providers.contracts import TelemetryProvider
from app.providers.prometheus import PrometheusProvider
from app.services.incidents import normalize_alert


def test_provider_fulfils_named_authorized_capability_contract() -> None:
    provider: TelemetryProvider = PrometheusProvider("http://127.0.0.1:9090")
    assert provider.name == "prometheus.query"


def test_api_fingerprint_limit_matches_the_database_column_width() -> None:
    assert MAX_FINGERPRINT_LENGTH == 64
    assert Incident.__table__.c.fingerprint.type.length == MAX_FINGERPRINT_LENGTH


def test_alert_identity_is_independent_of_untrusted_field_order() -> None:
    first = {
        "fingerprint": "abc",
        "status": "firing",
        "labels": {"service": "api", "severity": "critical"},
    }
    second = {
        "labels": {"severity": "critical", "service": "api"},
        "status": "firing",
        "fingerprint": "abc",
    }
    first_key, first_labels, _, first_delivery, _ = normalize_alert(first)
    second_key, second_labels, _, second_delivery, _ = normalize_alert(second)
    assert first_key == second_key == "abc"
    assert first_labels == second_labels
    assert first_delivery == second_delivery
