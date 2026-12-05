const form = document.querySelector("#theme-search-form");
const query = document.querySelector("#theme-query");
const status = document.querySelector("#theme-status");
const results = document.querySelector("#theme-results");

let activeRequest;

function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
}

function renderResult(row) {
    const item = document.createElement("li");
    const heading = document.createElement("h3");

    const link = element("a", row.title);
    link.href = `/explore/recordings/${row.recording_id}`;

    heading.append(link);

    const artists = element(
        "p",
        row.associated_artists.join(", ") || "Artist unavailable"
    );

    const details = document.createElement("details");
    details.setAttribute("data-mce-evidence", "");


    details.append(
        element("summary", "Why this recording?"),
        element("p",
            `Combined similarity: ${row.ranking_score.toFixed(3)}`),
        element("p",
            `Whole-song similarity: ${row.song_similarity.toFixed(3)}`),
        element("p",
            `Best section similarity: ${row.best_section_similarity.toFixed(3)}`),
        element("p",
            `Strongest section: ${row.best_section_index + 1} of ${row.section_count}`),
        element("p",
            "Ranking uses 60% whole-song and 40% section similarity. Scores are not probabilities.")
    );

    item.append(heading, artists, details);
    return item;
}

async function search() {
    const text = query.value.trim();

    if (!text) return;

    activeRequest?.abort();

    const controller = new AbortController();
    activeRequest = controller;

    results.replaceChildren();
    status.textContent = "Exploring the lyrical archive...";

    try {
        const response = await fetch("/api/discovery/themes/search", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({query: text, limit: 10}),
            signal: controller.signal
        });

        const data = await response.json();

        if (activeRequest !== controller) return;

        if (!response.ok) {
            throw new Error(data.error || "Search unavailable");
        }

        status.textContent = data.results.length
            ? `${data.results.length} discoveries from ${data.searchable_recordings.toLocaleString()} searchable recordings.`
            : "No recordings found.";

        results.replaceChildren(...data.results.map(renderResult));

    } catch (error) {
        if (activeRequest !== controller) return;
        if (error.name !== "AbortError") {
            status.textContent = error.message;
        }
    }
}

form.addEventListener("submit", event => {
    event.preventDefault();
    search();
});

document.querySelectorAll("[data-theme]").forEach(button => {
    button.addEventListener("click", () => {
        query.value = button.dataset.theme;
        search();
    });
});
