(() => {
    'use strict';

    const dialog = document.getElementById('shared-dialog');
    const title = document.getElementById('shared-dialog-title');
    const content = document.getElementById('shared-dialog-content');

    let previousFocus = null;

    function close() {
        if (dialog.open) dialog.close();
    }

    function open({
        heading,
        body,
        variant = 'modal',
        trigger = document.activeElement
    }) {
        if (dialog.open) return false;

        previousFocus = trigger;

        dialog.classList.toggle(
            'mce-dialog-drawer',
            variant === 'drawer'
        );

        title.textContent = heading;
        content.replaceChildren(body);
        content.scrollTop = 0;

        dialog.showModal();
        return true;
    }

    dialog.querySelector('.mce-dialog-close')
        .addEventListener('click', close);

    dialog.addEventListener('close', () => {
        if (dialog.open) return;

        content.replaceChildren();

        if (previousFocus?.isConnected) {
            previousFocus.focus({preventScroll: true});
        }

        previousFocus = null;
    });

    window.MCEDialog = Object.freeze({open, close});
})();
