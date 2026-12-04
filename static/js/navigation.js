/**
 * Centralized explorer navigation and section visibility.
 */

const modes = ["network", "path", "geography", "history"];

let currentMode = "network";

export function getCurrentMode() {
    return currentMode;
}

export function setMode(mode) {
    if (!modes.includes(mode)) {
        throw new Error(`Unknown explorer mode: ${mode}`);
    }

    currentMode = mode;

    const isGraphMode = mode === "network" || mode === "path";

    document.getElementById("network-workspace").hidden =
        !isGraphMode;

    document.getElementById("artist-search-form").hidden =
        mode !== "network";

    document.getElementById("path-search-form").hidden =
        mode !== "path";

    document.getElementById("graph").closest(".graph-container").hidden =
        !isGraphMode;

    document.querySelector(".info-panel").hidden =
        !isGraphMode;

    document.getElementById("geography-container").hidden =
        mode !== "geography";

    document.getElementById("history-container").hidden =
        mode !== "history";

    for (const availableMode of modes) {
        const button = document.getElementById(
            `${availableMode}-mode`
        );

        button.classList.toggle(
            "active",
            availableMode === mode
        );

        button.setAttribute(
            "aria-pressed",
            String(availableMode === mode)
        );
    }
}