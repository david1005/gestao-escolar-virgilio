"""Disposable browser fixture. Never loads the configured application database."""
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
from datetime import date, timedelta


def main():
    with tempfile.TemporaryDirectory(prefix='gescola-prefix-preview-') as pasta:
        os.environ.update(ROOT_PATH=sys.argv[1], APP_ENV='development', COOKIE_SECURE='auto',
            DATABASE_URL='sqlite:///' + (Path(pasta) / 'preview.db').as_posix(),
            SECRET_KEY=secrets.token_urlsafe(48), ADMIN_EMAIL='preview@gescola.test',
            ADMIN_PASSWORD='PreviewIsolado1234')
        from app.main import app
        from app.database import SessionLocal
        from app.models.aluno import Aluno, Curso, Turma
        from app.models.ocorrencia import Ocorrencia
        from app.routes import sistema
        import uvicorn
        sistema.BACKUP_DIR = Path(pasta) / 'backups'
        sistema.UPLOAD_DIR = Path(pasta) / 'anexos'
        sistema.BACKUP_DIR.mkdir()
        sistema.UPLOAD_DIR.mkdir()
        with SessionLocal() as db:
            db.add(Curso(id=1, nome='Curso de teste', sigla='TEST'))
            db.add(Turma(id=1, ano=1, letra='A', curso_id=1))
            db.add(Aluno(id=1, nome='Aluno de teste', matricula='TEST001',
                data_nascimento=date(2010,1,1), responsavel='Responsavel de teste',
                contato_responsavel='000', turma_id=1))
            db.flush()
            db.add(Ocorrencia(id=1, aluno_id=1, data=date.today()-timedelta(days=16),
                tipo='Outro', descricao='Ocorrencia de teste isolado', medida='Registro',
                registrado_por='Administrador', numero_ocorrencia=1, status='Aberta'))
            db.commit()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            print(json.dumps({'port':sock.getsockname()[1]}), flush=True)
            config = uvicorn.Config(app, host='127.0.0.1', root_path=sys.argv[1],
                log_level='error', forwarded_allow_ips='127.0.0.1')
            uvicorn.Server(config).run(sockets=[sock])


if __name__ == '__main__':
    main()
