import unittest
from unittest.mock import patch
from starlette.requests import Request
from app import urls


class UrlTests(unittest.TestCase):
    def test_normaliza_prefixo_e_rejeita_enderecos_ambiguos(self):
        for valor, esperado in [('', ''), ('/', ''), ('/gescola/', '/gescola'), (' /portal/gescola ', '/portal/gescola')]:
            self.assertEqual(urls.normalizar_root_path(valor), esperado)
        for valor in ['gescola', '//', '/gescola//', '//evil.test', '/a//b', '/a/../b', '/a?b', '/a#b', '/a%2fb', '/a\\b']:
            with self.subTest(valor=valor), self.assertRaises(ValueError):
                urls.normalizar_root_path(valor)

    def test_urls_preservam_query_e_nao_duplicam_prefixo(self):
        with patch.object(urls, 'ROOT_PATH', '/gescola'):
            for caminho, esperado in [('/', '/gescola/'), ('/login', '/gescola/login'),
                ('/gescola/login', '/gescola/login'), ('/gescolax', '/gescola/gescolax'),
                ('/api/alunos/?status=todos#fim', '/gescola/api/alunos/?status=todos#fim')]:
                self.assertEqual(urls.app_url(caminho), esperado)
        with patch.object(urls, 'ROOT_PATH', ''):
            self.assertEqual(urls.app_url('/login'), '/login')
        for caminho in ['https://evil.test', '//evil.test', '/a/../b', '/a\\b', '/%2f%2fevil']:
            with self.subTest(caminho=caminho), self.assertRaises(ValueError):
                urls.app_url(caminho)

    def test_caminho_interno_com_e_sem_prefixo_asgi(self):
        for caminho, esperado in [('/api/usuarios/', '/api/usuarios/'),
                ('/gescola/api/usuarios/', '/api/usuarios/'), ('/gescolax/api', '/gescolax/api')]:
            req = Request({'type': 'http', 'path': caminho, 'root_path': '/gescola', 'headers': []})
            self.assertEqual(urls.caminho_interno(req), esperado)
