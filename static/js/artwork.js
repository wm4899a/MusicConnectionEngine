/**
 * Reusable album artwork component.
 * Handles image loading and unavailable artwork.
 */

export function createArtwork(coverArtUrl, title) {
    const container = document.createElement("div");
    container.className = "artwork";

    const placeholder = document.createElement("span");
    placeholder.className = "artwork-placeholder";
    placeholder.textContent = "Artwork unavailable";

    container.appendChild(placeholder);

    if (!coverArtUrl) {
        return container;
    }

    const image = document.createElement("img");

    image.alt = `Cover artwork for ${title}`;
    image.loading = "lazy";
    image.decoding = "async";

    placeholder.textContent = "Loading artwork...";

    image.addEventListener("load", () => {
        container.classList.add("artwork-loaded");
        placeholder.hidden = true;
    });

    image.addEventListener("error", () => {
        image.remove();
        placeholder.textContent = "Artwork unavailable";
    });

    container.appendChild(image);
    image.src = coverArtUrl;

    return container;
}