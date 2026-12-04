/**
 * Album similarity recommendations and explanations.
 */

import { fetchJSON } from "./api.js";
import { createArtwork } from "./artwork.js";

export async function loadAlbumRecommendations(
    albumId,
    { isCurrentRequest, onAlbumSelect }
) {
    const status = document.getElementById(
        "recommendation-status"
    );

    const results = document.getElementById(
        "recommendation-results"
    );

    try {
        const data = await fetchJSON(
            `/api/albums/${albumId}/similar?k=10`
        );

        if (!isCurrentRequest()) return;

        results.replaceChildren();

        if (data.recommendations.length === 0) {
            status.textContent = "No similar albums found.";
            return;
        }

        status.textContent =
            `${data.recommendations.length} similar albums found.`;

        data.recommendations.forEach(recommendation => {
            const card = document.createElement("div");
            card.className = "recommendation-card";

            const header = document.createElement("div");
            header.className = "recommendation-header";

            const title = document.createElement("button");
            title.type = "button";
            title.className = "album-link";
            title.textContent = recommendation.title;

            title.addEventListener("click", () => {
                onAlbumSelect?.(recommendation.album_id);
            });

            const score = document.createElement("span");
            score.className = "recommendation-score";
            score.textContent =
                `${(recommendation.similarity * 100).toFixed(1)}%`;

            const artwork = createArtwork(
                recommendation.cover_art_url,
                recommendation.title
            );

            artwork.classList.add("recommendation-artwork");

            const albumInfo = document.createElement("div");
            albumInfo.className = "recommendation-info";

            albumInfo.appendChild(title);

            header.appendChild(artwork);
            header.appendChild(albumInfo);
            header.appendChild(score);

            card.appendChild(header);

            const details = document.createElement("details");
            details.className = "recommendation-explanation";

            const summary = document.createElement("summary");
            summary.textContent = "Why are these albums connected?";

            details.appendChild(summary);

            const explanationList = document.createElement("ul");

            const connectionLabels = {
                direct: "Shared genre",
                hierarchical: "Genre ancestry",
                influence: "Musical influence"
            };

            recommendation.explanations.forEach(explanation => {
                const item = document.createElement("li");

                const label =
                    connectionLabels[explanation.connection_type]
                    || "Genre connection";

                const contribution = (
                    explanation.cosine_contribution * 100
                ).toFixed(1);

                item.textContent =
                    `${explanation.genre} — ${label} ` +
                    `(${contribution} percentage points)`;

                const sourceDescription = source => {
                    if (source.source_type === "direct") {
                        return "Direct genre association";
                    }

                    const genres = source.source_genres.join(", ");

                    if (!genres) {
                        return "Source unavailable";
                    }

                    return source.source_type === "influence"
                        ? `Musical influence from ${genres}`
                        : `Inferred from ${genres}`;
                };

                const sourceDetails = document.createElement("div");
                sourceDetails.className = "explanation-sources";

                const sourceA = document.createElement("p");
                sourceA.textContent =
                    `Selected album: ${sourceDescription(
                        explanation.album_a_source
                    )}`;

                const sourceB = document.createElement("p");
                sourceB.textContent =
                    `${recommendation.title}: ${sourceDescription(
                        explanation.album_b_source
                    )}`;

                const specificity = document.createElement("p");
                specificity.textContent =
                    `Genre specificity multiplier: ` +
                    `${explanation.specificity_multiplier.toFixed(2)}×`;

                sourceDetails.appendChild(sourceA);
                sourceDetails.appendChild(sourceB);
                sourceDetails.appendChild(specificity);

                item.appendChild(sourceDetails);

                explanationList.appendChild(item);
            });

            details.appendChild(explanationList);
            card.appendChild(details);

            results.appendChild(card);
        });

    } catch (error) {
        if (!isCurrentRequest()) return;

        status.textContent =
            "Recommendations are currently unavailable.";
    }
}