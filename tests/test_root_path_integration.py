import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class RootPathIntegrationTests(unittest.TestCase):
    def test_aplicacao_na_raiz_e_atras_do_proxy(self):
        for prefixo in ('', '/gescola'):
            with self.subTest(prefixo=prefixo), tempfile.TemporaryDirectory() as pasta:
                env = os.environ.copy()
                env.update(
                    ROOT_PATH=prefixo, APP_ENV='development', COOKIE_SECURE='auto',
                    DATABASE_URL='sqlite:///' + (Path(pasta) / 'teste.db').as_posix(),
                    SECRET_KEY='chave-exclusiva-de-testes-isolados-123456789',
                    ADMIN_EMAIL='admin@root-path.test', ADMIN_PASSWORD='TesteIsolado1234',
                    GESCOLA_TEST_DIR=pasta,
                )
                resultado = subprocess.run([sys.executable, '-m', 'tests.root_path_worker'],
                    env=env, capture_output=True, text=True, timeout=180)
                self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
