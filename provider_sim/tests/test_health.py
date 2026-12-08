async def test_liveness(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
