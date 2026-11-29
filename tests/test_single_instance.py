from cal.core.single_instance import SingleInstance


def test_single_instance_activates_owner(tmp_path):
    first = SingleInstance(tmp_path)
    second = SingleInstance(tmp_path)
    assert first.acquire()
    assert not second.acquire()
    assert second.activate_existing()
    assert first.poll()
    first.close()
    assert second.acquire()
    second.close()
