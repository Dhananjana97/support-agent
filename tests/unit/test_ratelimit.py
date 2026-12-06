from novamart.presentation.ratelimit import SlidingWindowLimiter


def test_allows_up_to_limit_then_blocks():
    now = [0.0]
    limiter = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
    assert limiter.allow("c") and limiter.allow("c")
    assert not limiter.allow("c")
    now[0] = 61
    assert limiter.allow("c")


def test_keys_independent():
    limiter = SlidingWindowLimiter(1, 60, clock=lambda: 0.0)
    assert limiter.allow("a") and limiter.allow("b")
