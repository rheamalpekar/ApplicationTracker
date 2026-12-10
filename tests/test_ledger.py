import json
import pytest
from ledger import Store, DuplicateError, export_csv
from extraction import extract

@pytest.fixture
def setup(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'test.db'}")
    store.register("a@example.com", "long-password-one")
    store.register("b@example.com", "long-password-two")
    return store, store.login("a@example.com", "long-password-one"), store.login("b@example.com", "long-password-two")

def test_isolation_and_authorization(setup):
    store, a, b = setup
    rid = store.save(a, {"company": "Adobe", "role": "Engineer"})
    assert store.list(b) == []
    with pytest.raises(ValueError):
        store.save(b, {"company": "Other", "role": "Role"}, rid, 1)
    with pytest.raises(ValueError):
        store.remove(b, rid)
    assert store.list(a)[0]["company"] == "Adobe"
    store.logout(a)
    with pytest.raises(PermissionError):
        store.list(a)

def test_duplicate_edit_delete_and_persistence(setup):
    store, a, b = setup
    item = {"company": "Adobe", "role": "Software Engineer", "deadline": "2027-01-10"}
    rid = store.save(a, item)
    with pytest.raises(DuplicateError):
        store.save(a, item)
    store.save(b, item)
    store.save(a, dict(item, status="Interviewing", notes="Call Monday"), rid, 1)
    with pytest.raises(ValueError):
        store.save(a, item, rid, 1)
    reopened = Store(str(store.engine.url))
    assert reopened.list(a)[0]["notes"] == "Call Monday"
    store.remove(a, rid)
    assert not store.list(a)

def test_validation_and_csv(setup):
    store, a, _ = setup
    for data in ({"company": "", "role": "X"}, {"company": "X", "role": "Y", "deadline": "tomorrow"},
                 {"company": "X", "role": "Y", "url": "javascript:alert(1)"}):
        with pytest.raises(ValueError):
            store.save(a, data)
    assert "'=SUM" in export_csv([{"company": "=SUM(1)"}])

def test_login_throttling(setup):
    store, _, _ = setup
    for _ in range(5):
        with pytest.raises(ValueError):
            store.login("a@example.com", "wrong")
    with pytest.raises(ValueError):
        store.login("a@example.com", "long-password-one")

def test_extraction_retry_and_schema():
    calls = []
    payload = dict(relevant=True, multiple_jobs=False, facts=[
        dict(field="company", value="Adobe", quote="Adobe"),
        dict(field="role", value="Engineer", quote="Engineer")])
    def generate(text):
        calls.append(text)
        if len(calls) < 3:
            raise TimeoutError()
        return json.dumps(payload)
    assert extract("fake", "fake", "Adobe Engineer", generate, sleep=lambda _: None)["company"] == "Adobe"
    assert len(calls) == 3
    with pytest.raises(ValueError, match="Nothing was saved"):
        extract("fake", "fake", "posting", lambda _: '{"company":5}')
    assert extract("fake", "fake", "Adobe Engineer " * 5000, generate)["role"] == "Engineer"

def test_extraction_permanent_error_not_retried():
    calls = []
    def bad(text):
        calls.append(text)
        raise RuntimeError("secret-key-must-not-leak")
    with pytest.raises(ValueError) as exc:
        extract("secret", "model", "posting", bad)
    assert "secret" not in str(exc.value)
    assert len(calls) == 1
