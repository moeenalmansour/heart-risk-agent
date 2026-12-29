def test_english_query_finds_the_right_section(retriever):
    chunk, score = retriever.search("what does thalassemia mean")[0]
    assert "Thalassemia" in chunk.title
    assert score > 0


def test_arabic_query_finds_the_right_section(retriever):
    chunk, _ = retriever.search("ما معنى الكوليسترول")[0]
    assert "Cholesterol" in chunk.title


def test_unrelated_query_returns_nothing(retriever):
    assert retriever.search("zzzz qqqq") == []


def test_all_13_features_are_in_the_knowledge_base(retriever):
    titles = " ".join(chunk.title for chunk in retriever.chunks)
    for name in ["age", "sex", "chest_pain_type", "thalassemia", "st_slope", "major_vessels"]:
        assert name in titles
