/* Same device copy for Store and Verify. Never cache API responses in the worker. */
(function () {
    'use strict';
    var dataPrefix = 'shelf-store-data';
    var notesPrefix = 'shelf-store-elsewhere';
    var ownerKey = 'shelf-verify-owner';
    var maxAge = 6 * 60 * 60 * 1000;

    function clearExcept(dataKey, notesKey) {
        try {
            Object.keys(localStorage).forEach(function (key) {
                if ((key.startsWith(dataPrefix) && key !== dataKey) ||
                    (key.startsWith(notesPrefix) && key !== notesKey) ||
                    (key.startsWith('shelf-verify-sync:') && key.replace('shelf-verify-sync', dataPrefix) !== dataKey)) {
                    localStorage.removeItem(key);
                }
            });
        } catch (e) { /* Storage can be disabled in an embedded browser. */ }
    }

    function save(data, dataKey, notesKey) {
        var own = Object.assign({}, data);
        delete own.elsewhere;
        var raw = JSON.stringify(own);
        try {
            localStorage.setItem(dataKey, raw);
        } catch (quota) {
            // Give the ISBN index priority over other libraries and artwork metadata.
            localStorage.removeItem(notesKey);
            try { localStorage.setItem(dataKey, raw); }
            catch (full) {
                delete own.previews;
                localStorage.setItem(dataKey, JSON.stringify(own));
            }
        }
        localStorage.removeItem(notesKey);
        var syncKey = 'shelf-verify-sync:' + data.household_id + ':' + data.user_id;
        if (data.verify) {
            try { localStorage.setItem(syncKey, String(Date.now())); } catch (e) { /* Refresh next visit. */ }
        } else localStorage.removeItem(syncKey);
        if (data.elsewhere && data.elsewhere.length) {
            try { localStorage.setItem(notesKey, JSON.stringify(data.elsewhere)); }
            catch (full) { /* The main index is already saved. */ }
        }
    }

    window.shelfStoreCache = {clearExcept: clearExcept, save: save};
    var script = document.currentScript;
    if (!script.dataset.userId) return; // /store refreshes on every visit.
    var suffix = ':' + script.dataset.householdId + ':' + script.dataset.userId;
    var key = dataPrefix + suffix;
    var notes = notesPrefix + suffix;
    var stopped = false;
    var busy = false;

    clearExcept(key, notes);
    try { localStorage.setItem(ownerKey, suffix); } catch (e) { return; }
    document.addEventListener('submit', function (event) {
        if (event.target.getAttribute('action') !== shelfUrl('/logout')) return;
        stopped = true;
        clearExcept();
        localStorage.removeItem(ownerKey);
    });

    function refreshShell() {
        if (!('serviceWorker' in navigator)) return;
        navigator.serviceWorker.ready.then(function (registration) {
            var worker = registration.active;
            // Do not hand this request to a parent app's worker under ingress.
            if (worker && worker.scriptURL === new URL(shelfUrl('/sw.js'), location.href).href) {
                worker.postMessage({type: 'shelf-store-refresh', language: document.documentElement.lang});
            }
        }).catch(function () {});
    }

    async function prepare() {
        if (busy || stopped || !navigator.onLine || document.hidden) return;
        busy = true;
        try {
            if (localStorage.getItem(ownerKey) !== suffix) return;
            // Check a tiny timestamp rather than parsing the entire collection on each page.
            var age = Date.now() - Number(localStorage.getItem('shelf-verify-sync' + suffix));
            if (age >= 0 && age < maxAge && localStorage.getItem(key)) return;
            var response = await fetch(shelfUrl('/api/store/data?check=1'), {cache: 'no-store'});
            if (!response.ok || response.redirected) return;
            var data = await response.json();
            if (stopped || localStorage.getItem(ownerKey) !== suffix || ':' + data.household_id + ':' + data.user_id !== suffix) return;
            save(data, key, notes);
            // Refresh the account on the cached shell too, even if the worker
            // was installed on an earlier visit under another account.
            refreshShell();
        } catch (e) { /* A network failure leaves the last successful copy intact. */ }
        finally { busy = false; }
    }

    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register(shelfUrl('/sw.js')).catch(function () {});
    }
    window.addEventListener('online', prepare);
    document.addEventListener('visibilitychange', prepare);
    prepare();
})();
