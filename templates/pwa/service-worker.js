{% load static %}const CACHE_NAME = "virus-coding-{{ asset_version }}";
const PRECACHE = [
    "{% url 'core:offline' %}",
    "{% static 'css/app.css' %}",
    "{% static 'js/app.js' %}",
    "{% static 'images/logo-mark.png' %}",
    "{% static 'images/logo.png' %}",
    "{% static 'icons/icon-192.png' %}",
    "{% static 'icons/icon-512.png' %}"
];
const PRIVATE_PREFIXES = [
    "/auth/", "/accounts/", "/control-panel/", "/django-admin/", "/teacher/",
    "/dashboard/", "/profile/", "/chat/", "/api/", "/media/", "/notifications/",
    "/certificates/", "/settings/", "/search/", "/health/", "/database-maintenance/"
];

self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => cache.addAll(PRECACHE))
            .then(() => self.skipWaiting())
    );
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys()
            .then((keys) => Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))))
            .then(() => self.clients.claim())
    );
});

self.addEventListener("message", (event) => {
    if (event.data?.type === "SKIP_WAITING") self.skipWaiting();
    if (event.data?.type === "CLEAR_PRIVATE_CACHES") {
        event.waitUntil(caches.keys().then((keys) => Promise.all(keys.map((key) => caches.delete(key)))));
    }
});

self.addEventListener("fetch", (event) => {
    const request = event.request;
    if (request.method !== "GET") return;
    const url = new URL(request.url);
    if (url.origin !== self.location.origin) return;
    if (PRIVATE_PREFIXES.some((prefix) => url.pathname.startsWith(prefix))) return;

    if (request.mode === "navigate") {
        event.respondWith(
            fetch(request).catch(() => caches.match("{% url 'core:offline' %}"))
        );
        return;
    }

    if (url.pathname.startsWith("/static/")) {
        event.respondWith(
            caches.match(request).then((cached) => {
                const network = fetch(request).then((response) => {
                    if (response.ok) {
                        const copy = response.clone();
                        caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
                    }
                    return response;
                }).catch(() => cached);
                return cached || network;
            })
        );
    }
});
