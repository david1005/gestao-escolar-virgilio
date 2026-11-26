// Set PLAYWRIGHT_MODULE to an installed Playwright module when it is not on NODE_PATH.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const {spawn} = require('node:child_process');
const http = require('node:http');
const path = require('node:path');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {once} = require('node:events');
const python = process.env.TEST_PYTHON || (process.platform === 'win32' ? 'venv/Scripts/python.exe' : 'venv/bin/python');
const output = path.resolve('test-artifacts/root-path');
fs.mkdirSync(output, {recursive:true});

async function fixture(prefix) {
    const proc = spawn(python, ['-m', 'tests.root_path_preview', prefix], {stdio:['ignore','pipe','pipe']});
    let stderr = '';
    proc.stderr.on('data', data => { stderr += data; });
    let timer;
    const port = await new Promise((resolve,reject) => {
        let data = '';
        timer = setTimeout(() => reject(new Error('Fixture timeout: '+stderr)),30000);
        proc.stdout.on('data', chunk => {
            data += chunk;
            if (data.includes('\n')) { clearTimeout(timer); resolve(JSON.parse(data.split('\n')[0]).port); }
        });
        proc.once('exit', code => { clearTimeout(timer); reject(new Error(`Fixture ${code}: ${stderr}`)); });
    }).catch(e => { proc.kill(); throw e; });
    const proxy = http.createServer((req,res) => {
        if (prefix && !req.url.startsWith(prefix + '/')) { res.writeHead(404); res.end('Portal test'); return; }
        const request = http.request({hostname:'127.0.0.1',port,
            path:prefix ? req.url.slice(prefix.length) : req.url,
            method:req.method,headers:{...req.headers,'x-forwarded-proto':'http','x-forwarded-for':'127.0.0.1'}},upstream => {
            res.writeHead(upstream.statusCode,upstream.headers); upstream.pipe(res);
        });
        request.on('error', () => { res.writeHead(502);res.end('Backend unavailable'); });
        req.pipe(request);
    });
    proxy.listen(0,'127.0.0.1');
    await once(proxy,'listening');
    return {origin:`http://127.0.0.1:${proxy.address().port}`,async stop(){
        proxy.closeAllConnections(); await new Promise(resolve => proxy.close(resolve));
        const stopped = once(proc,'exit'); proc.kill(); await stopped;
    }};
}

(async () => {
    const browser = await chromium.launch({channel:process.env.TEST_BROWSER_CHANNEL || 'chrome',headless:true});
    try {
        for (const prefix of ['', '/gescola']) {
            const server = await fixture(prefix);
            const context = await browser.newContext({viewport:{width:1440,height:1000}});
            try {
                const page = await context.newPage();
                const errors = [];
                const failed = [];
                page.on('pageerror',e => errors.push(e.message));
                page.on('response',r => { if(r.status() === 404) failed.push(r.url()); });
                await page.goto(server.origin+prefix+'/',{waitUntil:'networkidle'});
                assert.equal(new URL(page.url()).pathname,prefix+'/login');
                await page.locator('#email').fill('preview@gescola.test');
                await page.locator('#senha').fill('PreviewIsolado1234');
                await page.locator('#senha').press('Enter');
                await page.waitForURL(server.origin+prefix+'/');
                await page.waitForLoadState('networkidle');
                for (const route of ['/alunos','/registros','/ocorrencias','/dashboard','/usuarios','/configuracoes','/manual','/notificacoes','/notificacoes/preferencias','/aluno/1']) {
                    await page.goto(server.origin+prefix+route,{waitUntil:'networkidle'});
                    const urls = await page.locator('a[href],script[src],link[href],img[src]').evaluateAll(nodes =>
                        nodes.map(n => n.getAttribute('href') || n.getAttribute('src')).filter(u => u?.startsWith('/')));
                    for(const url of urls) assert.ok(url.startsWith(prefix+'/'),url);
                }
                await page.goto(server.origin+prefix+'/ocorrencias',{waitUntil:'networkidle'});
                const popupPromise = page.waitForEvent('popup');
                await page.locator('button[title="Imprimir termo"]').first().click();
                const popup = await popupPromise;
                await popup.waitForLoadState('load');
                assert.equal(await popup.locator('img.logo').evaluate(img => img.naturalWidth > 0), true);
                assert.ok((await popup.locator('img.logo').getAttribute('src')).startsWith(prefix+'/static/'));
                await popup.close();
                await page.locator('#sinoNotificacoes').click();
                await page.locator('.notificacoes-menu.show').waitFor();
                const link = page.locator('[data-abrir]').first();
                assert.ok((await link.getAttribute('href')).startsWith(prefix+'/api/'));
                await link.click();
                await page.waitForURL('**/ocorrencias?notificacao=1');
                await page.waitForLoadState('networkidle');
                assert.equal(await page.locator('#ocorrencia-1.table-active').count(),1);
                await page.goto(server.origin+prefix+'/notificacoes/preferencias',{waitUntil:'networkidle'});
                await page.locator('#prefOcorrenciaAntiga').uncheck();
                await page.locator('#salvarPreferenciasNotificacoes').click();
                await page.getByText('Preferências salvas.',{exact:true}).waitFor();
                await page.reload({waitUntil:'networkidle'});
                assert.equal(await page.locator('#prefOcorrenciaAntiga').isChecked(),false);
                const name = prefix ? 'prefixo' : 'raiz';
                await page.screenshot({path:path.join(output,name+'-desktop.png')});
                await page.setViewportSize({width:390,height:844});
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
                await page.screenshot({path:path.join(output,name+'-mobile.png')});
                await page.locator('.navbar-toggler').click();
                await page.locator('.navbar-collapse.show').waitFor();
                await page.locator('.dropdown-toggle').click();
                await page.getByText('Sair',{exact:true}).click();
                await page.waitForURL(server.origin+prefix+'/login');
                assert.deepEqual(errors,[]);
                assert.deepEqual(failed,[]);
                console.log(`${name}: login, navegacao, estaticos, impressao, notificacoes, preferencias, logout e mobile OK`);
            } finally { await context.close(); await server.stop(); }
        }
    } finally { await browser.close(); }
})().catch(e => { console.error(e);process.exitCode=1; });
