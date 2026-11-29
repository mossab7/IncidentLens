from app.investigation import FakeTelemetryProvider, TelemetryProvider
from app.services.incidents import normalize_alert


def test_provider_fulfils_named_authorized_capability_contract() -> None:
    provider: TelemetryProvider = FakeTelemetryProvider()
    assert provider.name == "query_metrics"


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
