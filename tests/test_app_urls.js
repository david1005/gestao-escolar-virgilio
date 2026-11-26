const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

for (const root of ['', '/gescola']) {
    const calls = [];
    const cookieName = root ? 'gestao_csrf_token' : 'csrf_token';
    const context = vm.createContext({URL, Headers, Request,
        window: {location: {href: `https://portal.test${root}/registros`, origin: 'https://portal.test'},
            fetch: async (...args) => { calls.push(args); return {ok: true}; }},
        document: {cookie: `${cookieName}=token-do-gestao; outro_token=nao-enviar`,
            querySelector: selector => ({content: selector.includes('root-path') ? root : cookieName})}
    });
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/js/app.js'), 'utf8'), context);
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/js/security.js'), 'utf8'), context);
    const {appUrl} = context.window;
    assert.equal(appUrl('/login'), root + '/login');
    assert.equal(appUrl('/'), root + '/');
    assert.equal(appUrl(root + '/api/alunos/?status=todos#fim'), root + '/api/alunos/?status=todos#fim');
    assert.equal(appUrl('#tab'), '#tab');
    assert.equal(appUrl('https://outro.test/api'), 'https://outro.test/api');
    assert.equal(appUrl('//outro.test/api'), '//outro.test/api');
    context.window.fetch('/api/usuarios/', {method: 'POST'});
    assert.equal(calls.at(-1)[0], root + '/api/usuarios/');
    assert.equal(calls.at(-1)[1].headers.get('x-csrf-token'), 'token-do-gestao');
    context.window.fetch(root + '/api/usuarios/', {method: 'DELETE'});
    assert.equal(calls.at(-1)[0], root + '/api/usuarios/');
    context.window.fetch('https://outro.test/api', {method: 'POST'});
    assert.equal(calls.at(-1)[1].headers, undefined);
    if (root) {
        context.window.fetch('https://portal.test/chaves/api', {method:'POST'});
        assert.equal(calls.at(-1)[1].headers, undefined);
    }
    const req = new Request('https://portal.test' + root + '/api/teste', {
        method:'PUT', headers:{'x-teste':'preservar'}, body:'teste'
    });
    context.window.fetch(req);
    assert.equal(calls.at(-1)[1].headers.get('x-teste'), 'preservar');
    assert.equal(calls.at(-1)[1].headers.get('x-csrf-token'), 'token-do-gestao');
    context.window.fetch('/api/teste', {method:'POST', headers:{'x-csrf-token':'explicito'}});
    assert.equal(calls.at(-1)[1].headers.get('x-csrf-token'), 'explicito');
}
console.log('URLs e fetch: raiz, prefixo, Request e isolamento CSRF: OK');
