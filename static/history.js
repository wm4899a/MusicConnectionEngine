
const historyForm = document.getElementById("history-search-form");
const historyInput = document.getElementById("history-artist-search");
const historyResults = document.getElementById("history-results");

const historyCategories = {
    birthplace: "Birthplace",
    deathplace: "Place of Death",
    residence: "Residence",
    citizenship: "Citizenship",
    occupation: "Occupations",
    genre: "Musical Genres",
    instrument: "Instruments",
    influenced_by: "Documented Influences"
};

async function showArtistHistory(artistName) {
    historyResults.hidden = false;
    historyResults.textContent = "Loading historical relationships...";

    try {
        const response = await fetch(
            `/api/artists/${encodeURIComponent(artistName)}/history`
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Unable to load artist history.");
        }

        historyResults.replaceChildren();

        const heading = document.createElement("h3");
        heading.textContent = data.name;
        historyResults.appendChild(heading);

        const relationships = data.relationships || {};

        if (Object.keys(relationships).length === 0) {
            const message = document.createElement("p");
            message.textContent = "No historical relationships currently recorded.";
            historyResults.appendChild(message);
            return;
        }

        for (const [category, facts] of Object.entries(relationships)) {
            const section = document.createElement("section");
            const title = document.createElement("h4");
            const list = document.createElement("ul");

            title.textContent = historyCategories[category] || category;

            for (const fact of facts) {
                const item = document.createElement("li");

                item.textContent = fact.label;

                if (category === "birthplace" && fact.primary === true) {
                    item.textContent += " (Preferred Wikidata statement)";
                }

                list.appendChild(item);
            }

            section.appendChild(title);
            section.appendChild(list);
            historyResults.appendChild(section);
        }

    } catch (error) {
        historyResults.textContent = error.message;
        console.error(error);
    }
}

historyForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    const artistName = historyInput.value.trim();

    if (artistName) {
        await showArtistHistory(artistName);
    }
});

const comparisonForm = document.getElementById("history-comparison-form");
const comparisonArtist1 = document.getElementById("history-compare-artist-1");
const comparisonArtist2 = document.getElementById("history-compare-artist-2");
const comparisonResults = document.getElementById("history-comparison-results");

const comparisonCategories = {
    historical_social: "Historical & Social Connections",
    musical: "Musical Connections",
    geographical: "Geographical Connections",
    professional: "Professional Similarities"
};

async function showHistoricalComparison(artist1, artist2) {
    comparisonResults.hidden = false;
    comparisonResults.textContent = "Loading shared connections...";

    try {
        const url = `/api/connections/history/${encodeURIComponent(artist1)}/${encodeURIComponent(artist2)}`;
        const response = await fetch(url);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Unable to compare artists.");
        }

        comparisonResults.replaceChildren();

        const heading = document.createElement("h3");
        heading.textContent = `${artist1} ↔ ${artist2}`;
        comparisonResults.appendChild(heading);

        const summary = document.createElement("p");
        summary.textContent = `${data.total_shared_facts} shared relationship combinations`;
        comparisonResults.appendChild(summary);

        for (const [category, facts] of Object.entries(data.connections)) {
            if (facts.length === 0) {
                continue;
            }

            const section = document.createElement("section");
            const title = document.createElement("h4");
            const list = document.createElement("ul");

            title.textContent = comparisonCategories[category] || category;

            for (const fact of facts) {
                const item = document.createElement("li");
                item.textContent =
                    `${fact.label} (${fact.source_property} ↔ ${fact.target_property})`;
                list.appendChild(item);
            }

            section.appendChild(title);
            section.appendChild(list);
            comparisonResults.appendChild(section);
        }

    } catch (error) {
        comparisonResults.textContent = error.message;
        console.error(error);
    }
}

comparisonForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    const artist1 = comparisonArtist1.value.trim();
    const artist2 = comparisonArtist2.value.trim();

    if (artist1 && artist2) {
        await showHistoricalComparison(artist1, artist2);
    }
});