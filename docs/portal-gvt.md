# Gestao Escolar no Portal GVT

## Contrato e configuracao

O backend preserva `/`, `/login`, `/api/...` e `/static/...`, sem prefixos nos
decorators. `ROOT_PATH` define o prefixo externo. O Nginx remove `/gescola/`
antes do encaminhamento. O Uvicorn usa `--root-path /gescola`, igual ao `.env`,
para informar o caminho publico ao ASGI e aos redirects de barra final.
Nao coloque `/gescola` no destino de `proxy_pass`.

Referencias: [FastAPI](https://fastapi.tiangolo.com/advanced/behind-a-proxy/),
[Uvicorn](https://www.uvicorn.org/settings/) e
[Nginx proxy_pass](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass).

Desenvolvimento local:

```dotenv
APP_ENV=development
ROOT_PATH=
COOKIE_SECURE=auto
```

```bash
./venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

No Windows, use `.\venv\Scripts\python.exe`. Abra `http://localhost:8000/`.

Producao com HTTPS em todos os acessos:

```dotenv
APP_ENV=production
ROOT_PATH=/gescola
COOKIE_SECURE=true
```

Se a intranet tambem precisa autenticar por HTTP, configure explicitamente
`COOKIE_SECURE=auto`: cookies ficam Secure em HTTPS e sem Secure em HTTP.
HTTP continua expondo credenciais e sessao na rede. Recomenda-se HTTPS tambem
na intranet para eliminar esse risco. Sem a variavel, producao mantem o padrao
seguro `true`; nao existe modo que force Secure=false em HTTPS.

Mantenha PostgreSQL, SECRET_KEY e demais variaveis existentes. Nao copie
`.env.example` sobre o `.env` real. `/` significa raiz e `/gescola/` e
normalizado para `/gescola`; dominios, queries e segmentos relativos sao rejeitados.
Esta adequacao nao altera a estrutura do banco.
O [inventario completo de rotas](rotas-portal-gvt.md) relaciona paginas, APIs,
metodos e os respectivos caminhos externos.

## Uvicorn e Systemd

Confira a unidade antes de editar:

```bash
sudo systemctl cat gestao-escolar.service
```

Use `sudo systemctl edit gestao-escolar.service`. Exemplo de drop-in:

```ini
[Service]
WorkingDirectory=/opt/gestao-escolar-virgilio
EnvironmentFile=/opt/gestao-escolar-virgilio/.env
ExecStart=
ExecStart=/opt/gestao-escolar-virgilio/venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /gescola --proxy-headers --forwarded-allow-ips=127.0.0.1 --no-server-header
```

Preserve usuario, grupo e outras protecoes da unidade. Nao use `--reload`.
ROOT_PATH e COOKIE_SECURE devem ter uma unica configuracao efetiva, sem
contradicoes entre Environment, EnvironmentFile e o `.env`.
O backend fica apenas em loopback, e somente o Nginx local pode fornecer
cabecalhos de proxy confiaveis. Nunca use `--forwarded-allow-ips='*'` nessa arquitetura.

## Nginx recomendado

Acrescente o Gestao Escolar ao portal existente; preserve os locations de `/`,
`/chaves/` e `/horario/`. Nao substitua o arquivo inteiro por estes trechos.

Snippet proposto `/etc/nginx/snippets/gescola-proxy.conf`:

```nginx
location = /gescola {
    return 308 /gescola/$is_args$args;
}

location /gescola/ {
    # A barra final remove /gescola/ antes do encaminhamento.
    proxy_pass http://127.0.0.1:8000/;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Host $http_host;
    proxy_set_header X-Forwarded-Proto $gescola_scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-Prefix "";
    proxy_set_header Forwarded "";
    proxy_redirect off;
    client_max_body_size 12m;
    proxy_read_timeout 120s;
}
```

O aplicativo mantem anexos limitados a 10 MB; 12 MB permite overhead multipart.
Restauracoes de backups maiores exigem limite especifico revisado pela TI.

No server HTTP da intranet, em `/etc/nginx/sites-available/portal-gvt`:

```nginx
server {
    listen 80;
    server_name 20.20.7.251;
    absolute_redirect off;
    set $gescola_scheme $scheme;
    include /etc/nginx/snippets/gescola-proxy.conf;
    # Preserve aqui os locations atuais do portal e dos outros sistemas.
}
```

Para ngrok, use uma entrada dedicada, somente em loopback:

```nginx
server {
    listen 127.0.0.1:8080;
    server_name cuddly-dilation-exterior.ngrok-free.dev;
    absolute_redirect off;
    set $gescola_scheme https;
    include /etc/nginx/snippets/gescola-proxy.conf;
    # Inclua tambem o portal atual, se ele for publicado externamente.
}
```

O endpoint publico HTTPS do ngrok deve encaminhar para `http://127.0.0.1:8080`,
com a Basic Auth existente mantida. Nao exponha 8080 na intranet. Nessa entrada
o esquema e https porque somente o agente local atende o tunel HTTPS; nao e
um cabecalho livremente fornecido pelo visitante. Processos locais fazem parte
da fronteira de confianca. Se o ngrok aponta hoje para 80, ajuste seu destino
junto com essa configuracao. Para TLS terminado no proprio Nginx, use `$scheme`.

Nao preserve indiscriminadamente X-Forwarded-Proto ou X-Forwarded-For recebidos
na entrada aberta. O exemplo sobrescreve X-Forwarded-For; via ngrok a auditoria
podera mostrar o IP do agente. Recuperar o IP publico exige uma cadeia de
proxies confiaveis configurada separadamente.
Authorization Basic e independente do login por cookie; nao e consumido nem
alterado pelo Gestao Escolar.

## Atualizacao e reinicializacao

Faca backup validado do PostgreSQL pelo procedimento da escola. Guarde copias
protegidas de `.env`, unidade/drop-in e Nginx e registre o commit anterior.
Nenhum destes comandos foi executado no servidor pela implementacao.

```bash
cd /opt/gestao-escolar-virgilio
git status --short
git rev-parse HEAD
sudo systemctl cat gestao-escolar.service
```

Resolva modificacoes locais antes de atualizar, sem descarta-las. Depois que
esta versao estiver revisada e publicada no repositorio:

```bash
git pull --ff-only origin master
./venv/bin/python -m pip install -r requirements.txt
```

Edite manualmente `.env`, drop-in e Nginx conforme as secoes acima. Nao instale
requirements-dev.txt em producao. Entao:

```bash
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl restart gestao-escolar.service
sudo systemctl status gestao-escolar.service --no-pager -l
sudo systemctl reload nginx
sudo journalctl -u gestao-escolar.service -n 100 --no-pager
```

Se nginx -t falhar, corrija antes de recarregar.

## Validacao e reversao

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/login
curl -s -D - -o /dev/null http://20.20.7.251/gescola/
curl -s -o /dev/null -w '%{http_code}\n' http://20.20.7.251/gescola/login
curl -s -o /dev/null -w '%{http_code}\n' http://20.20.7.251/gescola/static/js/app.js
```

Esperados: backend /login 200; /gescola/ sem sessao redireciona para
/gescola/login; login e estatico pelo Nginx 200. O backend direto e somente
diagnostico; usuarios navegam pelo portal.
Teste nos dois acessos login valido/invalido, navegacao, CRUD autorizado,
anexos, relatorios, notificacoes, preferencias e logout. Network deve mostrar
somente caminhos internos /gescola/, sem duplicacao, sem 404 e sem retorno
indevido ao portal. API /api/auth/me sem sessao deve retornar 401; mutacao
sem token CSRF deve retornar 403. Externamente, passe primeiro pela Basic Auth.

Cookies com prefixo: gestao_access_token (HttpOnly) e gestao_csrf_token,
host-only, SameSite=Lax, Path=/gescola/. Sessoes antigas exigem novo login.
Cookies nao sao enviados para /chaves/ ou /horario/.
Path evita envio acidental entre sistemas, mas nao isola scripts maliciosos
na mesma origem. Sistemas do mesmo dominio devem ter o mesmo nivel de confianca;
para isolamento entre equipes ou aplicacoes nao confiaveis, use subdominios.

Para reverter, restaure codigo, `.env`, drop-in e Nginx como um conjunto.
Nao restaure o banco sem necessidade, para nao perder registros posteriores.
Com a arvore de trabalho limpa e o hash anterior registrado:

```bash
git switch --detach COMMIT_ANTERIOR
# Restaure manualmente as configuracoes guardadas antes da atualizacao.
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl restart gestao-escolar.service
sudo systemctl reload nginx
sudo systemctl status gestao-escolar.service --no-pager -l
```

Nao use git reset --hard para eliminar mudancas locais. Volte a `git switch master`
somente apos corrigir a falha e alinhar novamente ambiente, prefixo e proxy.

## Componentes adequados

| Arquivo ou grupo | Adequacao |
|---|---|
| `app/config.py`, `app/urls.py` | ROOT_PATH validado, construcao de URLs, caminho interno, nomes/caminho dos cookies |
| `app/main.py` | root_path FastAPI, globals Jinja, redirects e verificacao CSRF interna |
| `app/auth.py`, `app/routes/auth.py` | cookies escopados, logout e esquema confiavel |
| `app/routes/sistema.py`, `app/routes/notificacoes.py` | URLs de downloads, logo dos relatorios e destinos de notificacoes |
| `static/js/app.js`, `static/js/security.js` | helper de frontend, fetch central e CSRF somente dentro da aplicacao |
| `static/js/{aluno,alunos,anexos,configuracoes,dashboard,notificacoes,ocorrencias,registros}.js` | links dinamicos e imagens de impressao |
| `templates/*.html`, `templates/partials/{navbar,app_config}.html` | navegacao, estaticos, configuracao de frontend e redirects de login/logout |
| `.env.example`, `requirements-dev.txt`, `.gitignore` | exemplos, dependencia de testes e artefatos descartaveis |
| `tests/test_urls.py`, `tests/test_app_urls.js` | helpers, limites de prefixo e isolamento de token |
| `tests/test_root_path_integration.py`, `tests/root_path_worker.py` | testes HTTP isolados nos dois modos |
| `tests/test_root_path_browser.cjs`, `tests/root_path_preview.py` | navegador com proxy real local e banco descartavel |

As fontes dos icones usam URLs relativas ao CSS e nao precisaram de alteracao.
CSS e bibliotecas de terceiros nao foram modificados. Scripts de fetch existentes
permanecem com caminhos internos: somente o wrapper central aplica ROOT_PATH.

## Testes de desenvolvimento

```bash
./venv/bin/python -m pip install -r requirements-dev.txt
./venv/bin/python -m unittest discover -s tests -v
node tests/test_app_urls.js
node tests/test_xss.js
node tests/test_retorno_registros.js
```

O teste de integracao executa processos separados com SQLite temporario para
raiz e /gescola, simulando Nginx e o escopo ASGI do Uvicorn. Uploads e backups
tambem sao temporarios; o PostgreSQL do .env nao e usado.

Teste opcional de navegador com Playwright e Chrome instalados:

```bash
node tests/test_root_path_browser.cjs
```

PLAYWRIGHT_MODULE pode indicar um modulo instalado fora do NODE_PATH;
TEST_PYTHON permite outro ambiente virtual e TEST_BROWSER_CHANNEL outro canal.
O script usa fixtures descartaveis, encerra seus processos e salva capturas
com dados ficticios em test-artifacts/root-path/, ignorado pelo Git.

Os testes locais nao executam o Nginx, Systemd ou ngrok reais. nginx -t e os
testes de HTTP/HTTPS na implantacao continuam necessarios. Rede, certificados,
Basic Auth e permissoes do servidor sao configuracoes do ambiente do portal.
