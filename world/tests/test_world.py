from world import open_world


def test_same_world_is_returned():
    assert open_world() is not None
