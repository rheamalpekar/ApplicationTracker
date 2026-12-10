import json
from types import SimpleNamespace
import pytest
from extraction import resilient_generate, model_candidates, ProviderUnavailable, chunks

def test_newer_model_first():
    models = [SimpleNamespace(name=n, supported_actions=['generateContent'])
              for n in ['gemini-2.5-flash', 'gemini-3.8-flash', 'gemini-3.7-flash']]
    assert model_candidates(models)[0] == 'gemini-3.8-flash'

def test_fallback_after_provider_failure():
    calls = []
    def generate(**kwargs):
        calls.append(kwargs['model'])
        if len(calls) == 1:
            error = Exception('unavailable')
            error.code = 503
            raise error
        return SimpleNamespace(text=json.dumps(dict(relevant=True, multiple_jobs=False, facts=[])))
    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate))
    assert resilient_generate(client, ['first', 'second'], 'posting', None)
    assert calls == ['first', 'second']

def test_auth_failure_not_retried():
    calls = []
    def generate(**kwargs):
        calls.append(1)
        error = Exception('denied')
        error.code = 403
        raise error
    with pytest.raises(ProviderUnavailable, match='denied'):
        resilient_generate(SimpleNamespace(models=SimpleNamespace(generate_content=generate)),
                           ['one', 'two'], 'text', None)
    assert len(calls) == 1

def test_million_character_input_preserved():
    source = 'job text ' * 120000
    parts = list(chunks(source))
    assert parts[0] + ''.join(p[1000:] for p in parts[1:]) == source

def test_success_does_not_discover_fallbacks():
    def candidates():
        yield 'pinned'
        raise AssertionError('No discovery needed on successful pinned request')
    def generate(**kwargs):
        return SimpleNamespace(text=json.dumps(dict(relevant=True, multiple_jobs=False, facts=[])))
    assert resilient_generate(SimpleNamespace(models=SimpleNamespace(generate_content=generate)),
                              candidates(), 'posting', None)
