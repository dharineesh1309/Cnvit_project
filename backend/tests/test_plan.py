from backend.plan import MESSAGE_WORDS
from world import open_world


def test_message_search_finds_a_handover_that_never_says_login():
    assert len(MESSAGE_WORDS.split()) <= 10            # world.lookup ignores the rest
    found = open_world().lookup("search_messages", {"query": MESSAGE_WORDS, "employee_id": "E-02"}).records
    assert "message:M-26" in {r.ref for r in found}
