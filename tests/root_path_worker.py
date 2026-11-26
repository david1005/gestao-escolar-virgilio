"""HTTP integration suite, run only by the isolated subprocess test harness."""
import os
from pathlib import Path
import unittest
from datetime import date, timedelta
from html.parser import HTMLParser
from unittest.mock import patch

PASTA = Path(os.environ['GESCOLA_TEST_DIR'])
assert os.environ['DATABASE_URL'].startswith('sqlite:///')
assert str(PASTA.as_posix()) in os.environ['DATABASE_URL']

from fastapi.testclient import TestClient
from starlette.responses import Response
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from app.main import app
from app.config import ROOT_PATH, ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, COOKIE_PATH
from app.database import SessionLocal
from app.models.usuario import Usuario
from app.auth import hash_senha
from app.routes import sistema
from app.routes.auth import cookie_seguro
from starlette.requests import Request

# All file-producing endpoints operate only inside the temporary test directory.
sistema.BACKUP_DIR = PASTA / 'backups'
sistema.UPLOAD_DIR = PASTA / 'anexos'
sistema.BACKUP_DIR.mkdir()
sistema.UPLOAD_DIR.mkdir()


class ProxySemPrefixo:
    """Nginx strips the prefix; Uvicorn --root-path restores the ASGI public path."""
    def __init__(self, backend):
        self.backend = ProxyHeadersMiddleware(backend, trusted_hosts=['127.0.0.1'])

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http':
            externo = scope['path']
            if ROOT_PATH and not externo.startswith(ROOT_PATH + '/'):
                await Response(status_code=404)(scope, receive, send)
                return
            interno = externo[len(ROOT_PATH):] if ROOT_PATH else externo
            scope = dict(scope, root_path=ROOT_PATH, path=ROOT_PATH + interno,
                         raw_path=(ROOT_PATH + interno).encode())
        await self.backend(scope, receive, send)


class Referencias(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        for nome, valor in attrs:
            if nome in {'href', 'src', 'action'} and valor and valor.startswith('/'):
                self.urls.append(valor)


class HttpRootPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proxy = ProxySemPrefixo(app)
        cls.client = TestClient(cls.proxy, base_url='https://portal.test',
                                client=('127.0.0.1', 50500), follow_redirects=False)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def url(self, caminho):
        return ROOT_PATH + caminho

    def entrar(self):
        res = self.client.post(self.url('/api/auth/login'), json={'email':'admin@root-path.test', 'senha':'TesteIsolado1234'})
        self.assertEqual(res.status_code, 200, res.text)
        return {'x-csrf-token': self.client.cookies.get(CSRF_COOKIE_NAME)}

    def test_01_login_redirect_cookies_e_logout(self):
        for pagina in ('/', '/dashboard', '/notificacoes/preferencias'):
            res = self.client.get(self.url(pagina))
            self.assertEqual(res.headers['location'], self.url('/login'))
        self.assertEqual(self.client.post(self.url('/api/auth/login'), json={'email':'admin@root-path.test','senha':'Incorreta'}).status_code, 401)
        res = self.client.post(self.url('/api/auth/login'), json={'email':'admin@root-path.test','senha':'TesteIsolado1234'}, headers={'Authorization':'Basic dGVzdDp0ZXN0'})
        self.assertEqual(res.status_code, 200, res.text)
        for valor in res.headers.get_list('set-cookie'):
            self.assertIn(f'Path={COOKIE_PATH}', valor)
            self.assertIn('Secure', valor)
            self.assertIn('SameSite=lax', valor)
            self.assertNotIn('Domain=', valor)
        self.assertTrue(any('HttpOnly' in c and c.startswith(ACCESS_COOKIE_NAME) for c in res.headers.get_list('set-cookie')))
        res = self.client.post(self.url('/api/auth/logout'), headers={'x-csrf-token': self.client.cookies.get(CSRF_COOKIE_NAME)})
        for cookie in res.headers.get_list('set-cookie'):
            self.assertIn(f'Path={COOKIE_PATH}', cookie)
            self.assertIn('Max-Age=0', cookie)
        self.assertEqual(self.client.get(self.url('/api/auth/me')).status_code, 401)

    def test_02_navegacao_estaticos_e_apis(self):
        self.entrar()
        for caminho in ('/', '/login', '/dashboard', '/alunos', '/registros', '/ocorrencias', '/usuarios', '/configuracoes', '/manual', '/notificacoes', '/notificacoes/preferencias'):
            with self.subTest(caminho=caminho):
                res = self.client.get(self.url(caminho))
                self.assertEqual(res.status_code, 200, res.text[:200])
                self.assertIn('default-src', res.headers['content-security-policy'])
                refs = Referencias()
                refs.feed(res.text)
                for url in refs.urls:
                    self.assertTrue(url.startswith(ROOT_PATH + '/') if ROOT_PATH else url.startswith('/'), url)
                    self.assertNotIn('/gescola/gescola/', url)
                    if '/static/' in url:
                        ativo = self.client.get(url)
                        self.assertEqual(ativo.status_code, 200, url)
                        self.assertNotIn('cache-control', ativo.headers)
        for caminho in ('/api/alunos/', '/api/registros/', '/api/ocorrencias/', '/api/notificacoes/resumo', '/api/notificacoes/preferencias'):
            self.assertEqual(self.client.get(self.url(caminho)).status_code, 200)
        font = self.client.get(self.url('/static/vendor/bootstrap-icons/font/fonts/bootstrap-icons.woff2'))
        self.assertEqual(font.status_code, 200)
        slash = self.client.get(self.url('/api/alunos'))
        self.assertEqual(slash.status_code, 307)
        self.assertEqual(slash.headers['location'], 'https://portal.test' + self.url('/api/alunos/'))

    def test_03_crud_csrf_anexos_relatorios_notificacoes(self):
        headers = self.entrar()
        payload = {'nome':'Curso teste','sigla':'TEST'}
        for h in ({}, {'x-csrf-token':'invalido'}):
            res = self.client.post(self.url('/api/cursos/'), json=payload, headers=h)
            self.assertEqual(res.status_code, 403)
        def post(path, data):
            res = self.client.post(self.url(path), json=data, headers=headers)
            self.assertEqual(res.status_code, 200, res.text)
            return res.json()
        curso = post('/api/cursos/', payload)
        turma = post('/api/turmas/', {'ano':1,'letra':'A','curso_id':curso['id']})
        aluno_dados = {'nome':'Aluno teste','matricula':'TEST1','data_nascimento':'2010-01-01', 'responsavel':'Responsavel teste','contato_responsavel':'000','turma_id':turma['id']}
        aluno = post('/api/alunos/', aluno_dados)
        self.assertEqual(self.client.get(self.url(f"/aluno/{aluno['id']}")).status_code, 200)
        res = self.client.put(self.url(f"/api/alunos/{aluno['id']}"), json={**aluno_dados,'nome':'Aluno editado'}, headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        registro = post('/api/registros/', {'aluno_id':aluno['id'],'data':str(date.today()),'tipo':'Saida antecipada','aula':2,'motivo':'Teste','tipo_saida':'temporaria','aula_retorno_prevista':4})
        ocorrencia = post('/api/ocorrencias/', {'aluno_id':aluno['id'],'data':str(date.today()-timedelta(days=16)),'tipo':'Outro','descricao':'Teste','medida':'Registro','numero_ocorrencia':1})
        edit = {'tipo':'Outro','descricao':'Atualizado','medida':'Registro','gravidade':'Leve','status':'Aberta','responsavel_notificado':False}
        self.assertEqual(self.client.put(self.url(f"/api/ocorrencias/{ocorrencia['id']}"),json=edit,headers=headers).status_code,200)
        self.assertEqual(self.client.put(self.url(f"/api/registros/{registro['id']}/confirmar-retorno?aula_retorno_real=4"),headers=headers).status_code,200)
        resumo = self.client.get(self.url('/api/notificacoes/resumo')).json()
        self.assertGreater(resumo['nao_lidas'], 0)
        n = resumo['items'][0]
        destino = self.client.get(self.url(f"/api/notificacoes/{n['id']}/abrir"))
        self.assertTrue(destino.headers['location'].startswith(self.url('/ocorrencias?')))
        self.assertEqual(self.client.put(self.url(f"/api/notificacoes/{n['id']}/ler"),headers=headers).status_code,200)
        upload = self.client.post(self.url('/api/sistema/anexos'),data={'entidade':'aluno','entidade_id':aluno['id']}, files={'arquivo':('teste.pdf', b'%PDF-1.4 teste', 'application/pdf')},headers=headers)
        self.assertEqual(upload.status_code,200,upload.text)
        self.assertTrue(upload.json()['url'].startswith(self.url('/api/')))
        self.assertEqual(self.client.get(upload.json()['url']).content,b'%PDF-1.4 teste')
        lista = self.client.get(self.url(f"/api/sistema/anexos?entidade=aluno&entidade_id={aluno['id']}"))
        self.assertEqual(lista.json()[0]['url'],upload.json()['url'])
        rel = self.client.get(self.url('/api/sistema/relatorios/oficial?tipo=alunos'))
        self.assertEqual(rel.status_code,200,rel.text[:100])
        self.assertIn(self.url('/static/img/logo-escola.png'),rel.text)
        backup = post('/api/sistema/backups?tipo=json', {})
        self.assertTrue(backup['url'].startswith(self.url('/api/')))
        self.assertEqual(self.client.get(backup['url']).status_code,200)
        self.assertEqual(self.client.get(self.url('/api/sistema/backups')).json()[0]['url'],backup['url'])
        zip_res = post('/api/sistema/backups/anexos', {})
        self.assertEqual(self.client.get(zip_res['url']).status_code,200)
        for path in [f"/api/sistema/anexos/{upload.json()['id']}",f"/api/ocorrencias/{ocorrencia['id']}",f"/api/registros/{registro['id']}",f"/api/alunos/{aluno['id']}"]:
            self.assertEqual(self.client.delete(self.url(path),headers=headers).status_code,200,path)

    def test_04_permissoes_http_e_headers_nao_confiaveis(self):
        with SessionLocal() as db:
            db.add(Usuario(nome='Restrito',email='restrito@root-path.test',senha_hash=hash_senha('TesteRestrito123'),perfil='biblioteca',ativo=1))
            db.commit()
        self.client.cookies.clear()
        res = self.client.post(self.url('/api/auth/login'),json={'email':'restrito@root-path.test','senha':'TesteRestrito123'})
        self.assertEqual(res.status_code,200)
        headers = {'x-csrf-token':self.client.cookies.get(CSRF_COOKIE_NAME)}
        self.assertEqual(self.client.get(self.url('/api/alunos/')).status_code,403)
        self.assertEqual(self.client.post(self.url('/api/cursos/'),json={'nome':'Indevido','sigla':'X'},headers=headers).status_code,403)
        self.assertEqual(self.client.get(self.url('/alunos')).headers['location'],self.url('/'))
        http = TestClient(self.proxy, base_url='http://portal.test',client=('127.0.0.1',50501),follow_redirects=False)
        res = http.post(self.url('/api/auth/login'),json={'email':'admin@root-path.test','senha':'TesteIsolado1234'})
        self.assertEqual(res.status_code,200)
        self.assertTrue(all('Secure' not in c for c in res.headers.get_list('set-cookie')))
        forwarded = http.get(self.url('/api/alunos'),headers={'x-forwarded-proto':'https','x-forwarded-prefix':'/evil'})
        self.assertEqual(forwarded.headers['location'],'https://portal.test'+self.url('/api/alunos/'))
        outsider = TestClient(self.proxy,base_url='http://portal.test',client=('203.0.113.5',50502),follow_redirects=False)
        forged = outsider.get(self.url('/api/alunos'),headers={'x-forwarded-proto':'https','x-forwarded-prefix':'/evil'})
        self.assertEqual(forged.headers['location'],'http://portal.test'+self.url('/api/alunos/'))
        req = Request({'type':'http','scheme':'http','server':('portal.test',80),'path':'/','headers':[(b'x-forwarded-proto',b'https')]})
        self.assertFalse(cookie_seguro(req))
        with patch('app.routes.auth.COOKIE_SECURE','true'):
            self.assertTrue(cookie_seguro(req))
        http.close()
        outsider.close()

    def test_05_csrf_com_caminho_interno_sem_prefixo(self):
        # Also accept the stripped ASGI shape without relying on public URL strings.
        with TestClient(app, base_url='https://interno.test', follow_redirects=False) as direto:
            for caminho in ('/api/usuarios/', '/api/auth/login/'):
                self.assertEqual(direto.post(caminho, json={}).status_code, 403)
                self.assertEqual(direto.post(caminho, json={}, headers={
                    'cookie':f'{CSRF_COOKIE_NAME}=token-correto', 'x-csrf-token':'errado'
                }).status_code, 403)
            res = direto.post('/api/auth/login', json={'email':'admin@root-path.test','senha':'TesteIsolado1234'})
            self.assertEqual(res.status_code, 200)

    def test_06_cookies_nao_alcancam_outros_sistemas(self):
        if not ROOT_PATH:
            self.skipTest('Cookies na raiz preservam a compatibilidade local')
        self.entrar()
        req = self.client.build_request('GET','https://portal.test/chaves/')
        self.assertNotIn(ACCESS_COOKIE_NAME,req.headers.get('cookie',''))
        self.assertNotIn(CSRF_COOKIE_NAME,req.headers.get('cookie',''))
        self.client.cookies.set('access_token','cookie-do-portal',domain='portal.test',path='/')
        self.client.cookies.set('csrf_token','cookie-do-portal',domain='portal.test',path='/')
        self.assertEqual(self.client.get(self.url('/api/auth/me')).status_code,200)


if __name__ == '__main__':
    unittest.main(verbosity=2)
