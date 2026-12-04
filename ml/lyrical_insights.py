"""Retrieve candidate lyrical concepts from semantic profiles."""

import numpy as np


GENERATOR_VERSION = "concept_retrieval_v1"

CONCEPTS = {
    "friendship": "Enduring friendship and human connection",
    "remembrance": "Remembering people and shared experiences",
    "romantic_love": "Romantic affection and devotion",
    "separation": "Separation from loved ones",
    "betrayal": "Betrayal and broken trust",
    "grief": "Grief and mourning a loss",
    "identity": "Personal identity and self-discovery",
    "community": "Community and collective belonging",
    "resistance": "Resistance against political oppression",
    "authority": "Support for political authority",
    "equality": "Social equality and human dignity",
    "migration": "Migration, displacement and exile",
    "faith": "Religious faith and spirituality",
    "environment": "Human relationships with the natural environment",
    "labor": "Work, poverty and economic hardship",
    "celebration": "Celebration and collective joy",
    "reconciliation": "Reconciliation and renewed relationships",
    "mortality": "Mortality and the passage of time",
}


def rank_concepts(song, sections, queries, concept_ids):

    song = np.asarray(song, dtype=np.float32)
    sections = np.asarray(sections, dtype=np.float32)
    queries = np.asarray(queries, dtype=np.float32)

    if song.ndim != 1 or song.size == 0:
        raise ValueError("Invalid song vector")

    if (
        sections.ndim != 2
        or sections.shape[0] == 0
        or sections.shape[1] != song.size
    ):
        raise ValueError("Invalid section vectors")

    if queries.shape != (len(concept_ids), song.size):
        raise ValueError("Invalid query vectors")

    if len(set(concept_ids)) != len(concept_ids):
        raise ValueError("Duplicate concepts")

    for matrix in (song[None, :], sections, queries):

        if not np.isfinite(matrix).all():
            raise ValueError("Nonfinite vectors")

        if not np.allclose(
            np.linalg.norm(matrix, axis=1),
            1,
            atol=1e-5,
        ):
            raise ValueError("Unnormalized vectors")

    song_scores = queries @ song
    section_scores = queries @ sections.T

    results = []

    for index, concept_id in enumerate(concept_ids):

        best = int(np.argmax(section_scores[index]))

        results.append({
            "concept_id": concept_id,
            "song_similarity": float(np.clip(
                song_scores[index], -1, 1
            )),
            "section_similarity": float(np.clip(
                section_scores[index, best], -1, 1
            )),
            "section_index": best,
            "status": "suggestion",
        })

    results.sort(
        key=lambda row: (
            -row["section_similarity"],
            -row["song_similarity"],
            row["concept_id"],
        )
    )

    return results
