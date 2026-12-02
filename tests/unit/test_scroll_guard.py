from snapfloat.services.scroll_guard import ScrollGuard


def test_bursts_wait_for_cooldown_and_frame_matching():
    guard = ScrollGuard({})
    assert not guard.allow(-120, 1)
    guard.ready.set()
    assert guard.allow(-120, 1)
    guard.ready.set()
    assert not guard.allow(-120, 1.1)
    assert guard.allow(-120, 2)
    assert not guard.allow(-120, 3)
    guard.ready.set()
    assert not guard.allow(-240, 3)


def test_unmatched_frame_allows_downward_recovery_one_step_at_a_time():
    guard = ScrollGuard({})
    guard.ready.set()
    guard.paused.set()
    assert guard.allow(-120, 1)
    assert not guard.allow(120, 1.1)
    assert not guard.allow(-120, 2)


def test_old_sample_cannot_unlock_new_scroll():
    guard = ScrollGuard({})
    guard.complete_sample(0, True, 1)
    assert guard.allow(-120, 1)
    guard.complete_sample(0, True, 2)
    assert not guard.allow(-120, 2)
    assert "锁定" in guard.status
    guard.complete_sample(1, True, 2)
    assert "可以继续" in guard.status
    assert guard.allow(-120, 2)


def test_processing_blocks_both_directions_and_recovers():
    guard = ScrollGuard({})
    guard.complete_sample(0, True, 1)
    assert guard.allow(-120, 1)
    assert not guard.allow(120, 2)
    guard.complete_sample(1, False, 2)
    assert guard.allow(120, 2)
    guard.complete_sample(2, True, 3)
    assert guard.allow(-120, 3)
