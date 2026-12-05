import { fetchJSON } from "./api.js";

// -----------------------------------------------
// MUSICAL GEOGRAPHY
// -----------------------------------------------

async function loadGeographyData(population) {
    return fetchJSON(`/api/geography/countries?${new URLSearchParams({population})}`);
}

// -----------------------------------------------
// WORLD MAP VISUALIZATION
// -----------------------------------------------

export async function drawGeographyMap(onArtistSelect, onCountrySelect, population = "all") {
    const container = d3.select("#geography-map");

    // Clear any previous map.
    container.selectAll("*").remove();

    const width = 1000;
    const height = 540;

    const svg = container
        .append("svg")
        .attr("viewBox", `0 0 ${width} ${height}`)
        .attr("width", "100%")
        .attr("role", "img")
        .attr("aria-label", "World map showing artist distribution");

    // Load geographic boundaries and database statistics.
    const [world, statistics] = await Promise.all([
        d3.json("/static/countries.geojson"),
        loadGeographyData(population)
    ]);

    if (!statistics) {
        throw new Error("Country statistics could not be loaded.");
    }

    // Index our database counts by country code.
    const countryCounts = new Map(
        statistics.map(country => [
            country.country_code,
            country.artist_count
        ])
    );

    // Color intensity reflects the number of artists.
    const colorScale = d3.scaleSequentialLog()
        .domain([1, Math.max(2, d3.max(statistics, d => d.artist_count) || 0)])
        .interpolator(d3.interpolateBlues);

    // Configure the world map projection.
    const projection = d3.geoNaturalEarth1()
        .fitSize([width - 30, height - 30], world);

    const path = d3.geoPath(projection);

    // Draw every country.
    svg.selectAll("path")
        .data(world.features)
        .join("path")
        .attr("d", path)
        .attr("fill", country => {
            const code = country.properties["ISO3166-1-Alpha-2"];
            return countryCounts.has(code) ? "#2563eb" : "#e5e7eb";
        })

        .attr("fill", country => {
            const code = country.properties["ISO3166-1-Alpha-2"];
            const count = countryCounts.get(code);

            return count ? colorScale(count) : "#e5e7eb";
        })
        .attr("stroke", "#ffffff")
        .attr("stroke-width", 0.6)
        .style("cursor", country => {
            const code = country.properties["ISO3166-1-Alpha-2"];
            return countryCounts.has(code) ? "pointer" : "default";
        })
        .on("click", function(event, country) {
            const code = country.properties["ISO3166-1-Alpha-2"];
            const name = country.properties.name;

            if (!countryCounts.has(code)) {
                return;
            }

            if (onCountrySelect) onCountrySelect(code, name);
            else showCountryArtists(code, name);
        })
        .append("title")
        .text(country => {
            const name = country.properties.name;
            const code = country.properties["ISO3166-1-Alpha-2"];
            const count = countryCounts.get(code) || 0;

            return `${name}: ${count} artists`;
        });

    // -----------------------------------------------
    // COUNTRY ARTIST DETAILS
    // -----------------------------------------------

    let countryRequest = 0;
    async function showCountryArtists(countryCode, countryName) {
        const requestId = ++countryRequest;
        const detailsPanel = document.getElementById("country-details");
        const countryTitle = document.getElementById("selected-country-name");
        const artistCount = document.getElementById("country-artist-count");
        const artistList = document.getElementById("country-artist-list");

        // Display the panel and clear previous results.
        detailsPanel.hidden = false;
        countryTitle.textContent = countryName;
        artistCount.textContent = "Loading artists...";
        artistList.replaceChildren();

        try {
            const artists = await fetchJSON(
                `/api/geography/countries/${encodeURIComponent(countryCode)}/artists?${new URLSearchParams({population})}`
            );

            if (requestId !== countryRequest) return;
            artistCount.textContent = `${artists.length} artists in the database. `;
            const browse = document.createElement("a");
            browse.href = `/explore/artists?${new URLSearchParams({country: countryCode, population})}`;
            browse.textContent = "Browse all artists (paginated)";
            artistCount.append(browse);
            if (artists.length > 20) artistCount.append(" · Previewing the first 20");

            // Create a list entry for each artist.
            artists.slice(0, 20).forEach(artist => {
                const listItem = document.createElement("li");

                const artistButton = document.createElement("button");
                artistButton.type = "button";
                artistButton.textContent = artist.name;
                artistButton.classList.add("artist-link");

                artistButton.addEventListener("click", function() {
                    onArtistSelect?.(artist.name, artist.artist_id);
                });

                listItem.appendChild(artistButton);
                artistList.appendChild(listItem);
            });

        } catch (error) {
            if (requestId !== countryRequest) return;
            console.error("Country artist lookup failed:", error);
            artistCount.textContent = "Unable to load artists.";
        }
    }
}