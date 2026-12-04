import numpy as np
import pytest

from ml.lyrical_semantics import LyricalSemanticProcessor


class FakeTokenizer:

    def encode(
        self,
        text,
        add_special_tokens=True,
        truncation=False,
    ):

        tokens = text.split()

        if add_special_tokens:
            tokens = ["START"] + tokens + ["END"]

        return tokens


class FakeModel:

    max_seq_length = 512
    tokenizer = FakeTokenizer()

    def encode(self, texts, **kwargs):

        return np.array([
            [1.0, 0.0] if "freedom" in text
            else [0.0, 1.0]
            for text in texts
        ], dtype=np.float32)


@pytest.fixture
def processor():

    return LyricalSemanticProcessor(
        FakeModel(),
        max_tokens=32,
    )


def test_stanza_preservation(processor):

    sections = processor.split_sections(
        "first stanza\nsecond line\n\nnext stanza"
    )

    assert sections == [
        "first stanza\nsecond line",
        "next stanza",
    ]


def test_oversized_sections(processor):

    text = " ".join(
        f"word{i}" for i in range(200)
    )

    sections = processor.split_sections(text)

    assert len(sections) > 1

    assert all(
        processor.token_count(section) <= 32
        for section in sections
    )

    assert " ".join(sections).split() == text.split()


@pytest.mark.parametrize("text", [
    "",
    "   ",
    None,
])
def test_empty_text(processor, text):

    with pytest.raises(ValueError):
        processor.analyze(text)


def test_embedding_shapes(processor):

    result = processor.analyze(
        "freedom\n\nanother subject"
    )

    assert result["section_count"] == 2

    assert result[
        "section_embeddings"
    ].shape == (2, 2)

    assert result["song_embedding"].shape == (2,)

    assert np.linalg.norm(
        result["song_embedding"]
    ) == pytest.approx(1)


def test_token_weighted_centroid(processor):

    result = processor.analyze(
        "freedom\n\nanother unrelated subject"
    )

    expected = np.array([1, 3], dtype=float)
    expected /= np.linalg.norm(expected)

    np.testing.assert_allclose(
        result["song_embedding"],
        expected,
        atol=1e-6,
    )


def test_section_retrieval(processor):

    profile = processor.analyze(
        "another subject\n\nfreedom"
    )

    result = processor.search(
        "freedom", profile
    )

    assert result["best_section_index"] == 1

    assert result[
        "best_section_similarity"
    ] == pytest.approx(1)


def test_invalid_token_budget():

    with pytest.raises(ValueError):

        LyricalSemanticProcessor(
            FakeModel(),
            max_tokens=513,
        )


def test_oversized_query(processor):

    profile = processor.analyze("freedom")

    with pytest.raises(ValueError):

        processor.search(
            "word " * 600,
            profile,
        )
