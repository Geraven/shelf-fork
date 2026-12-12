/* Apply the saved appearance before the stylesheet and page are painted. */
(function () {
    const root = document.documentElement;
    const themeColor = document.querySelector('meta[name="theme-color"]');
    const device = window.matchMedia('(prefers-color-scheme: dark)');
    const scope = new URL('../../', document.currentScript.src).pathname;
    const storageKey = 'shelf.theme:' + scope;
    const choices = ['light', 'dark', 'system'];
    let preference = 'light';
    let picker;

    function apply() {
        const dark = preference === 'dark' || (preference === 'system' && device.matches);
        root.dataset.shelfTheme = dark ? 'dark' : 'light';
        if (themeColor) themeColor.content = dark ? '#0f1117' : '#f6f7fb';
    }

    try {
        const stored = window.localStorage.getItem(storageKey);
        if (choices.includes(stored)) preference = stored;
    } catch (error) {
        // Embedded browsers can disable storage. The current page still works.
    }
    apply();

    device.addEventListener('change', apply);
    document.addEventListener('DOMContentLoaded', function () {
        picker = document.querySelector('[data-shelf-theme-picker]');
        if (!picker) return;
        picker.value = preference;
        picker.addEventListener('change', function () {
            if (!choices.includes(picker.value)) return;
            preference = picker.value;
            try {
                window.localStorage.setItem(storageKey, preference);
            } catch (error) {
                // Keep the new appearance until the user leaves this page.
            }
            apply();
        });
    });
    window.addEventListener('storage', function (event) {
        if (event.key !== storageKey && event.key !== null) return;
        preference = choices.includes(event.newValue) ? event.newValue : 'light';
        if (picker) picker.value = preference;
        apply();
    });
})();
