import pytest


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({}, 401),
        ({"X-API-Key": "wrong"}, 401),
        ({"X-API-Key": "current-key"}, 200),
        ({"X-API-Key": "previous-key"}, 200),
    ],
)
async def test_ping_requires_valid_key(client, headers, expected):
    resp = await client.get("/v1/ping", headers=headers)
    assert resp.status_code == expected
