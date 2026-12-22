import pytest

from sampire import selftest


@pytest.mark.parametrize("name,fn", selftest.CHECKS, ids=[n for n, _ in selftest.CHECKS])
def test_check(name, fn):
    try:
        assert fn()
    except selftest.Skip as e:
        # optional dependency not installed (as on a bare CI runner)
        pytest.skip(str(e))
