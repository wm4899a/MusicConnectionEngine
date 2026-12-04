(() => {
    const section = document.querySelector("#record-lineage");

    if (!section) return;

    const controls = section.querySelector(".lineage-filters");

    if (!controls) return;

    const filters = Array.from(
        controls.querySelectorAll("[data-lineage-filter]")
    );

    const rows = Array.from(
        section.querySelectorAll("[data-lineage-type]")
    );

    const status = controls.querySelector(
        "[data-lineage-status]"
    );

    function update() {
        const selected = new Set(
            filters
                .filter(filter => filter.checked)
                .map(filter => filter.value)
        );

        let visible = 0;

        rows.forEach(row => {
            row.hidden = !selected.has(row.dataset.lineageType);

            if (!row.hidden) visible++;
        });

        status.textContent =
            `Showing ${visible} of ${rows.length} documented relationships.`;
    }

    filters.forEach(filter => {
        filter.addEventListener("change", update);
    });

    controls.querySelector("[data-lineage-select-all]")
        .addEventListener("click", () => {
            filters.forEach(filter => {
                filter.checked = true;
            });

            update();
        });

    controls.querySelector("[data-lineage-clear]")
        .addEventListener("click", () => {
            filters.forEach(filter => {
                filter.checked = false;
            });

            update();
        });

    controls.hidden = false;
    update();
})();
