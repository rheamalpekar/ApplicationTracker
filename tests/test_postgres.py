import os
import uuid
import pytest
from ledger import Store

@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="No dedicated PostgreSQL test database configured")
def test_postgres_contract():
    url = os.environ["TEST_DATABASE_URL"]
    assert url.startswith("postgresql"), "TEST_DATABASE_URL must be a disposable PostgreSQL database"
    store = Store(url)
    email = uuid.uuid4().hex + "@test.example.com"
    store.register(email, "postgres-test-password")
    token = store.login(email, "postgres-test-password")
    rid = store.save(token, {"company": "Integration", "role": "Engineer"})
    assert store.list(token)[0]["id"] == rid
    store.remove(token, rid)
    store.logout(token)
