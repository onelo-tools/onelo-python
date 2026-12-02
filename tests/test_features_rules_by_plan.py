"""onelo.features.rules_by_plan() — every plan's flag states (#1174)."""
import asyncio

import httpx
import pytest

from onelo import OneloFeaturesError, PlanFlagRule, PlanFlagRules
from onelo._cache import ThreadSafeCache
from onelo._features import FeaturesClient

BODY = {
    "environment": "live",
    "plans": [
        {"plan": "free", "label": "Free", "sort_order": 1,
         "flags": [{"name": "export", "enabled": False, "status": "hidden"}]},
        {"plan": "pro", "label": "Pro", "sort_order": 2,
         "flags": [{"name": "export", "enabled": True, "status": "enabled"}]},
    ],
}


def _client(handler, key="onelo_sk_live_x", feature_environment=None) -> FeaturesClient:
    return FeaturesClient(
        ThreadSafeCache(), lambda: None,
        api_url="https://example.com", key=key,
        transport=httpx.MockTransport(handler),
        feature_environment=feature_environment,
    )


def test_sends_secret_key_and_maps_plans():
    seen = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=BODY)

    plans = asyncio.run(_client(handler).rules_by_plan())
    assert plans == [
        PlanFlagRules(plan="free", label="Free", sort_order=1,
                      flags=[PlanFlagRule(name="export", enabled=False, status="hidden")]),
        PlanFlagRules(plan="pro", label="Pro", sort_order=2,
                      flags=[PlanFlagRule(name="export", enabled=True, status="enabled")]),
    ]
    [request] = seen
    assert request.method == "GET"
    assert request.url.path == "/api/sdk/features/rules-by-plan"
    assert request.headers["X-Onelo-Secret-Key"] == "onelo_sk_live_x"
    assert "environment" not in request.url.params


def test_forwards_the_feature_environment():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("environment") == "test"
        return httpx.Response(200, json={"environment": "test", "plans": []})

    assert asyncio.run(_client(handler, feature_environment="test").rules_by_plan()) == []


def test_publishable_key_raises_before_sending():
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=BODY)

    with pytest.raises(ValueError, match="secret key"):
        asyncio.run(_client(handler, key="onelo_pk_live_x").rules_by_plan())
    assert calls == []


@pytest.mark.parametrize("status", [403, 500])
def test_http_failure_raises_with_status(status):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"detail": "nope"})

    with pytest.raises(OneloFeaturesError) as exc:
        asyncio.run(_client(handler).rules_by_plan())
    assert exc.value.status == status


def test_network_failure_raises_without_status():
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom")

    with pytest.raises(OneloFeaturesError) as exc:
        asyncio.run(_client(handler).rules_by_plan())
    assert exc.value.status is None
