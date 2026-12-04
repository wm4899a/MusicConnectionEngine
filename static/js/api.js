/**
 * Shared HTTP communication for the Music Connection Engine.
 */

export async function fetchJSON(url, options = {}) {
    const response = await fetch(url, options);

    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            data.error || `Request failed (${response.status}).`
        );
    }

    return data;
}
