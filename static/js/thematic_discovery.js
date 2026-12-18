const form = document.querySelector("#theme-search-form");
const query = document.querySelector("#theme-query");
const status = document.querySelector("#theme-status");
const results = document.querySelector("#theme-results");

let activeRequest;
let activeQuery = "";
let currentOffset = 0;
let currentLimit = 10;

const decade = document.querySelector("#theme-decade");
const genre = document.querySelector("#theme-genre");
const subgenre = document.querySelector("#theme-subgenre");
const resetFilters = document.querySelector("#theme-reset-filters");
const filterStatus = document.querySelector("#theme-filter-status");

let genreMetadata = [];
let genreChildren = new Map();

function addOption(select, value, label) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.append(option);
}

function updateSubgenres() {
    subgenre.replaceChildren();
    addOption(subgenre, "", "All subgenres");

    const parent = Number(genre.value);

    if (!parent) {
        subgenre.disabled = true;
        return;
    }

    const visited = new Set([parent]);
    const pending = [...(genreChildren.get(parent) || [])];
    const descendants = new Set();

    while (pending.length) {
        const child = pending.pop();

        if (visited.has(child)) continue;

        visited.add(child);
        descendants.add(child);

        for (const next of genreChildren.get(child) || []) {
            pending.push(next);
        }
    }

    for (const item of genreMetadata) {
        if (descendants.has(item.id)) {
            addOption(subgenre, item.id, item.name);
        }
    }

    subgenre.disabled = descendants.size === 0;
}

async function loadFilters() {
    decade.disabled = true;
    genre.disabled = true;

    try {
        const response = await fetch(
            "/api/discovery/themes/filters"
        );

        if (!response.ok) {
            throw new Error("Filters unavailable");
        }

        const data = await response.json();
        genreMetadata = data.genres;

        for (const year of data.decades) {
            addOption(decade, year, `${year}s`);
        }

        const children = new Set();

        for (const edge of data.relationships) {
            children.add(edge.child);

            if (!genreChildren.has(edge.parent)) {
                genreChildren.set(edge.parent, new Set());
            }

            genreChildren.get(edge.parent).add(edge.child);
        }

        for (const item of genreMetadata) {
            if (!children.has(item.id)
                || genreChildren.has(item.id)) {
                addOption(genre, item.id, item.name);
            }
        }

        decade.disabled = false;
        genre.disabled = false;

    } catch (error) {
        filterStatus.textContent = error.message;
    }
}

function refreshFilteredSearch() {
    if (activeQuery) search(0, activeQuery);
}

genre.addEventListener("change", () => {
    updateSubgenres();
    refreshFilteredSearch();
});

decade.addEventListener("change", refreshFilteredSearch);
subgenre.addEventListener("change", refreshFilteredSearch);

resetFilters.addEventListener("click", () => {
    decade.value = "";
    genre.value = "";
    updateSubgenres();
    refreshFilteredSearch();
});

loadFilters();

const pageSize = document.querySelector("#theme-page-size");
const previous = document.querySelector("#theme-previous");
const next = document.querySelector("#theme-next");
const pageLabel = document.querySelector("#theme-page-label");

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

async function search(offset = 0, text = query.value.trim()) {
    if (!text) return;

    activeRequest?.abort();

    const controller = new AbortController();
    activeRequest = controller;
    activeQuery = text;

    const limit = Number(pageSize.value);

    previous.disabled = true;
    next.disabled = true;
    pageLabel.textContent = "";
    results.replaceChildren();

    status.textContent = "Exploring the lyrical archive...";

    try {
        const response = await fetch("/api/discovery/themes/search", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                query: text,
                limit,
                offset,
                decade: decade.value
                    ? Number(decade.value) : null,
                genre_id: subgenre.value || genre.value
                    ? Number(subgenre.value || genre.value)
                    : null
            }),
            signal: controller.signal
        });

        const data = await response.json();

        if (activeRequest !== controller) return;

        if (!response.ok) {
            throw new Error(data.error || "Search unavailable");
        }

        currentOffset = data.offset;
        currentLimit = data.limit;

        const hosted = data.candidate_pool_recordings != null;
        const total = data.candidate_pool_recordings ?? data.eligible_recordings;
        const scope = hosted
            ? `reranked candidates (${data.eligible_recordings.toLocaleString()} eligible recordings)`
            : "ranked recordings";
        const first = currentOffset + 1;
        const last = currentOffset + data.results.length;

        status.textContent = data.results.length
            ? `Showing ${first.toLocaleString()}–${last.toLocaleString()} of ${total.toLocaleString()} ${scope}.`
            : "No recordings found on this page.";

        pageLabel.textContent =
            `Page ${Math.floor(currentOffset / currentLimit) + 1} of ${Math.ceil(total / currentLimit)}`;

        results.start = first;
        results.replaceChildren(...data.results.map(renderResult));

        previous.disabled = currentOffset === 0;
        next.disabled = !data.has_more;

    } catch (error) {
        if (activeRequest !== controller) return;

        if (error.name !== "AbortError") {
            status.textContent = error.message;
        }
    }
}

previous.addEventListener("click", () => {
    search(Math.max(0, currentOffset - currentLimit), activeQuery);
});

next.addEventListener("click", () => {
    search(currentOffset + currentLimit, activeQuery);
});

pageSize.addEventListener("change", () => {
    if (activeQuery) search(0, activeQuery);
});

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
