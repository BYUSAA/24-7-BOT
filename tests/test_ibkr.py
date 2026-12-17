import pytest

from bot24.broker.ibkr import IBKRConfig, IBKRReadOnlyClient, IBKRUnavailable


def test_only_local_paper_ports_are_allowed():
    assert IBKRConfig(port=7497).port == 7497
    assert IBKRConfig(port=4002).port == 4002
    with pytest.raises(ValueError):
        IBKRConfig(port=7496)
    with pytest.raises(ValueError):
        IBKRConfig(port=4001)
    with pytest.raises(ValueError):
        IBKRConfig(host="192.168.1.20", port=7497)


def test_ibkr_is_opt_in_and_reports_no_order_submission():
    client = IBKRReadOnlyClient(IBKRConfig(enabled=False))
    status = client.status()

    assert status["enabled"] is False
    assert status["connected"] is False
    assert status["order_submission"] == "not implemented"
    with pytest.raises(IBKRUnavailable):
        client.connect()
