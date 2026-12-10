from concurrent.futures import Future
from pathlib import Path
from streamlit.testing.v1 import AppTest
from ledger import Store

APP = str(Path(__file__).resolve().parents[1] / "application_tracker.py")

def button(app, label):
    return next(b for b in app.button if b.label == label)

def field(app, label):
    return next(t for t in app.text_input if t.label == label)

def test_manual_workflow(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'ui.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    store = Store(url)
    store.register("user@example.com", "a-secure-password")
    app = AppTest.from_file(APP).run()
    assert not app.exception
    field(app, "Email").set_value("user@example.com")
    field(app, "Password").set_value("a-secure-password")
    button(app, "Sign in").click().run()
    assert not app.exception
    button(app, "Enter manually").click().run()
    field(app, "Company").set_value("Adobe")
    field(app, "Role").set_value("Software Engineer")
    button(app, "Save application").click().run()
    assert not app.exception
    assert app.metric[0].value == "1"
    app.selectbox[1].select("Interviewing")
    app.text_area[-1].set_value("Interview Monday")
    button(app, "Save changes").click().run()
    assert not app.exception
    assert app.metric[1].value == "1"
    field(app, "Search company, role, location or notes").set_value("no match").run()
    assert len(app.expander) == 2  # Only sidebar expanders remain.
    button(app, "Sign out").click().run()
    assert not app.exception
    assert any(b.label == "Sign in" for b in app.button)

def test_extraction_requires_review(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'extract.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    store = Store(url)
    store.register("user@example.com", "a-secure-password")
    token = store.login("user@example.com", "a-secure-password")
    app = AppTest.from_file(APP)
    app.session_state.token = token
    future = Future()
    future.set_result(dict(company="Example", role="Engineer", location="Austin", deadline="", pay="",
        key_requirements=["Python"], uncertain_fields=["pay"]))
    app.session_state.extraction = future
    app.run()
    assert not app.exception
    assert field(app, "Company").value == "Example"
    assert store.list(token) == []
    field(app, "Company").set_value("Corrected Company")
    button(app, "Save application").click().run()
    assert not app.exception
    assert store.list(token)[0]["company"] == "Corrected Company"

def test_server_key_no_prompt_and_long_input(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'secret.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-secret")
    store = Store(url)
    store.register("user@example.com", "a-secure-password")
    app = AppTest.from_file(APP)
    app.session_state.token = store.login("user@example.com", "a-secure-password")
    app.run()
    assert not app.exception
    assert not any("API key" in t.label for t in app.text_input)
    assert not any("Send this posting" in t.label for t in app.checkbox)
    app.text_area[0].set_value("job " * 10000).run()
    assert len(app.text_area[0].value) == 40000
    assert not app.exception
