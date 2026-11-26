(function () {
    const root = document.querySelector('meta[name="app-root-path"]')?.content || '';
    window.appRootPath = root;
    window.appCsrfCookieName = document.querySelector('meta[name="app-csrf-cookie"]')?.content || 'csrf_token';
    window.appUrl = function (path) {
        if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//')) return path;
        if (/^[^?#]*\\/.test(path)) throw new Error('Invalid internal URL');
        const pathname = path.split(/[?#]/, 1)[0];
        if (root && (pathname === root || pathname.startsWith(root + '/'))) return path;
        return root + path;
    };
})();
