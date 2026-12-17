// Registered Alpine components (CSP-build compatible) — library pages.
//
// See components.js for the pattern: the Alpine CSP build cannot evaluate
// arrow functions, template literals, or globals in template attributes,
// so any logic needing those lives here as Alpine.data components.

document.addEventListener('alpine:init', function () {

    // sharing.html — the one-time invite link. The token arrives as a data
    // attribute of the create response; the link is built here, with the
    // base path, never as a string in Python (G58). Empty binds to null (G59).
    Alpine.data('inviteLink', function () {
        return {
            link: null,
            copied: false,
            init() {
                var token = this.$el.dataset.token;
                this.link = token ? location.origin + shelfUrl('/join/' + token) : null;
            },
            copy() {
                var self = this;
                if (!self.link) { return; }
                navigator.clipboard.writeText(self.link).then(function () {
                    self.copied = true;
                    setTimeout(function () { self.copied = false; }, 1500);
                });
            }
        };
    });

    // fragments/trash_list.html — bulk-restore selection. The checkboxes are
    // plain DOM inputs (no x-model); the count is derived from the DOM, so a
    // swapped-in fragment, which re-inits this component, starts at 0.
    Alpine.data('trashSelection', function () {
        return {
            count: 0,
            // A reload or Back can restore ticked boxes; start from them.
            init() {
                this.recount();
            },
            boxes() {
                return this.$root.querySelectorAll('input[name="item_id"]');
            },
            recount() {
                var n = 0;
                this.boxes().forEach(function (b) { if (b.checked) { n += 1; } });
                this.count = n;
            },
            selectAll() {
                this.boxes().forEach(function (b) { b.checked = true; });
                this.recount();
            },
            clear() {
                this.boxes().forEach(function (b) { b.checked = false; });
                this.recount();
            }
        };
    });

    // logs.html — auto-refresh toggle (resubmits the filter form every 10s)
    Alpine.data('logsPage', function () {
        return {
            auto: false,
            interval: false,
            init() {
                this.$watch('auto', (v) => {
                    if (v) {
                        this.interval = setInterval(() => this.$refs.filters.requestSubmit(), 10000);
                    } else {
                        clearInterval(this.interval);
                    }
                });
            }
        };
    });

});

// A detail page can return via an explicit link, outside browser history.
document.addEventListener('DOMContentLoaded', () => {
    const board = document.querySelector('[data-testid="acquisition-board"]');
    if (!board) return;
    const url = new URL(location.href);
    const key = 'shelf:buy:' + url.pathname;
    const state = JSON.stringify(['book_group', 'page', 'q'].map(k => url.searchParams.get(k) || ''));
    try {
        const previous = JSON.parse(sessionStorage.getItem(key));
        sessionStorage.removeItem(key);
        if (previous?.state === state && Number.isFinite(previous.y)) {
            requestAnimationFrame(() => window.scrollTo(0, previous.y));
        }
    } catch { /* Storage is optional. */ }
    board.addEventListener('click', event => {
        if (!event.target.closest('a') || event.ctrlKey || event.metaKey) return;
        try {
            sessionStorage.setItem(key, JSON.stringify({state, y: window.scrollY}));
        } catch { /* Private browsing can disable storage. */ }
    });
});
