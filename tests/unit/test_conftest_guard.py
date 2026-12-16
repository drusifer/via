"""D6: the autouse guard in tests/conftest.py watches the plugin's run history for every test."""


def test_the_guard_fixture_is_autouse(request):
    assert "_guard_pytest_plugin_state" in request.fixturenames
