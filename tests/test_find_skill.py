from lovi.llm import skills


def test_find_skill_phrases():
    assert skills.understand("найди навык про pdf") == [("find_skill", {"query": "pdf"})]
    assert skills.understand("поищи мне скилл для перевода")[0][0] == "find_skill"
    assert skills.understand("как найти навык?") == []
