import pytest
from app import security

@pytest.fixture(autouse=True)
def test_security_environment(monkeypatch):
    monkeypatch.setenv('FLOWFORGE_API_KEY', 'test-only-key')
    monkeypatch.setenv('FLOWFORGE_RATE_LIMIT', '10000')
    monkeypatch.setattr(security, 'window', -1)
    monkeypatch.setattr(security, 'count', 0)
