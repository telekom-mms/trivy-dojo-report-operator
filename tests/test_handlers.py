import importlib
import logging
import os
import sys
from unittest import mock

import kopf
import prometheus_client
import pytest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


@pytest.fixture
def handlers(monkeypatch):
    monkeypatch.setenv("DEFECT_DOJO_API_KEY", "test-key")
    monkeypatch.setenv("DEFECT_DOJO_URL", "http://defectdojo.example")
    monkeypatch.syspath_prepend(SRC)
    previous_registry = kopf.get_default_registry()
    registry = kopf.OperatorRegistry()
    kopf.set_default_registry(registry)
    for name in ("handlers", "settings", "env_vars"):
        sys.modules.pop(name, None)
    with mock.patch("prometheus_client.start_http_server"):
        module = importlib.import_module("handlers")
    yield module, registry
    kopf.set_default_registry(previous_registry)
    for collector in (module.REQUEST_TIME, module.c):
        prometheus_client.REGISTRY.unregister(collector)
    for name in ("handlers", "settings", "env_vars"):
        sys.modules.pop(name, None)


def test_send_to_dojo_records_request_processing_time(handlers):
    module, registry = handlers
    [handler] = registry._changing.get_all_handlers()

    response = mock.Mock()
    response.json.return_value = {"count": 1}
    with (
        mock.patch("requests.get", return_value=response),
        mock.patch("requests.post", return_value=response),
    ):
        handler.fn(
            body={"kind": "VulnerabilityReport"},
            meta={"name": "report"},
            logger=logging.getLogger("test"),
        )

    assert (
        prometheus_client.REGISTRY.get_sample_value(
            "requests_total", {"status": "success"}
        )
        == 1
    )
    assert (
        prometheus_client.REGISTRY.get_sample_value("request_processing_seconds_count")
        == 1
    )
