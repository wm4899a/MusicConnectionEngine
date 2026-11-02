// -----------------------------------------------
// MUSICAL GEOGRAPHY
// -----------------------------------------------

async function loadGeographyData() {
    try {
        const response = await fetch("/api/geography/countries");

        if (!response.ok) {
            throw new Error("Failed to load geography data.");
        }

        const countries = await response.json();

        console.log("Musical Geography data:", countries);

        return countries;

    } catch (error) {
        console.error("Geography error:", error);
    }
}

// -----------------------------------------------
// WORLD MAP VISUALIZATION
// -----------------------------------------------

async function drawGeographyMap() {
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
        loadGeographyData()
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
        .domain([1, d3.max(statistics, d => d.artist_count)])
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

            showCountryArtists(code, name);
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

    async function showCountryArtists(countryCode, countryName) {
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
            const response = await fetch(
                `/api/geography/countries/${encodeURIComponent(countryCode)}/artists`
            );

            if (!response.ok) {
                throw new Error("Unable to retrieve artists.");
            }

            const artists = await response.json();

            artistCount.textContent =
                `${artists.length} artists in the database`;

            // Create a list entry for each artist.
            artists.forEach(artist => {
                const listItem = document.createElement("li");

                const artistButton = document.createElement("button");
                artistButton.type = "button";
                artistButton.textContent = artist.name;
                artistButton.classList.add("artist-link");

                artistButton.addEventListener("click", function() {
                    // Set the selected artist in the network search.
                    document.getElementById("artist-search").value = artist.name;

                    // Switch to Explore Network and load that artist.
                    document.getElementById("network-mode").click();
                });

                listItem.appendChild(artistButton);
                artistList.appendChild(listItem);
            });

        } catch (error) {
            console.error("Country artist lookup failed:", error);
            artistCount.textContent = "Unable to load artists.";
        }
    }
}