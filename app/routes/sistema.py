import json
import os
import shutil
import subprocess
import uuid
import zipfile
from datetime import date, datetime
from html import escape
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import exigir_acesso_aluno, get_usuario_atual, tem_permissao
from app.database import get_db
from app.urls import app_url
from app.models.aluno import Aluno, Curso, Turma
from app.models.auditoria import Auditoria
from app.models.ocorrencia import Ocorrencia
from app.models.registro import Registro
from app.models.sistema import Anexo, AnoLetivo, ConfiguracaoSistema, MatriculaHistorico, PermissaoPerfil
from app.models.usuario import Usuario
from app.services.ano_letivo import obter_ano_letivo_ativo

router = APIRouter()

UPLOAD_DIR = Path("uploads/anexos")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR = Path("backups")
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
EXTENSOES_ANEXO_PERMITIDAS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".doc", ".docx"}
TAMANHO_MAX_ANEXO = 10 * 1024 * 1024

PERMISSOES_PADRAO = {
    "admin": ["*"],
    "ppdt": ["alunos", "registros", "ocorrencias", "dashboard", "relatorios"],
    "biblioteca": ["registros", "dashboard"],
    "coordenador": ["alunos", "registros", "ocorrencias", "dashboard", "relatorios"],
    "diretor_turma": ["alunos", "registros", "ocorrencias", "dashboard", "relatorios"],
}

CONFIG_PADRAO = {
    "escola_nome": "EEEP Governador Virgilio Tavora",
    "escola_endereco": "R. Pergentino Silva, S/N - Seminario, Crato-CE",
    "escola_telefone": "",
    "responsavel_sistema": "Secretaria / Coordenacao",
    "motivos_atraso": "Transporte\nConsulta médica\nExame médico\nAtestado médico\nProblema odontológico\nCompromisso familiar\nQuestão judicial\nAtividade externa da escola",
    "motivos_saida": "Consulta médica\nExame médico\nMal-estar\nResponsável solicitou\nProblema odontológico\nCompromisso familiar\nDoença na família\nQuestão judicial\nAtividade externa da escola",
    "tipos_ocorrencia": "Indisciplina\nConflito entre alunos\nUso indevido de celular\nAgressão verbal\nAgressão física\nDano ao patrimônio\nFalta de material\nOutro",
    "medidas_ocorrencia": "Só registro\nAdvertência + Notificação ao responsável\nSuspensão + Notificação ao responsável\nEncaminhamento para coordenação\nReunião com responsável",
}


class AnoLetivoCreate(BaseModel):
    nome: str
    ano: int
    data_inicio: date
    data_fim: date
    ativo: bool = False


class ConfiguracaoUpdate(BaseModel):
    configuracoes: dict[str, str]


class PermissaoUpdate(BaseModel):
    perfil: str
    permissoes: list[str]


class ListasOperacionaisUpdate(BaseModel):
    motivos_atraso: list[str]
    motivos_saida: list[str]
    tipos_ocorrencia: list[str]
    medidas_ocorrencia: list[str]


class RestaurarBackupRequest(BaseModel):
    confirmacao: str


def localizar_pg_dump():
    encontrado = shutil.which("pg_dump")
    if encontrado:
        return encontrado
    candidatos = [
        r"C:\Program Files\PostgreSQL\17\bin\pg_dump.exe",
        r"C:\Program Files\PostgreSQL\16\bin\pg_dump.exe",
        r"C:\Program Files\PostgreSQL\15\bin\pg_dump.exe",
        r"C:\Program Files\PostgreSQL\14\bin\pg_dump.exe",
        r"C:\Program Files\PostgreSQL\13\bin\pg_dump.exe",
    ]
    return next((c for c in candidatos if Path(c).exists()), None)


def localizar_psql():
    encontrado = shutil.which("psql")
    if encontrado:
        return encontrado
    candidatos = [
        r"C:\Program Files\PostgreSQL\17\bin\psql.exe",
        r"C:\Program Files\PostgreSQL\16\bin\psql.exe",
        r"C:\Program Files\PostgreSQL\15\bin\psql.exe",
        r"C:\Program Files\PostgreSQL\14\bin\psql.exe",
        r"C:\Program Files\PostgreSQL\13\bin\psql.exe",
    ]
    return next((c for c in candidatos if Path(c).exists()), None)


def database_url():
    from app.database import DATABASE_URL
    return DATABASE_URL


def exigir_admin(usuario: Usuario):
    if usuario.perfil != "admin":
        raise HTTPException(status_code=403, detail="Acesso negado")


def exigir_configuracoes(db: Session, usuario: Usuario):
    if not tem_permissao(db, usuario, "configuracoes"):
        raise HTTPException(status_code=403, detail="Acesso negado")


def texto_html_seguro(valor) -> str:
    return escape(str(valor if valor is not None else ""), quote=True)


def exigir_acesso_anexo(
    db: Session,
    usuario: Usuario,
    entidade: str | None = None,
    entidade_id: int | None = None,
):
    if entidade is None and entidade_id is None:
        exigir_admin(usuario)
        return

    if not entidade or entidade_id is None:
        raise HTTPException(status_code=400, detail="Informe a entidade e o identificador do anexo")

    modulo_por_entidade = {
        "aluno": "alunos",
        "registro": "registros",
        "ocorrencia": "ocorrencias",
    }
    modulo = modulo_por_entidade.get(entidade)
    if not modulo:
        raise HTTPException(status_code=400, detail="Entidade de anexo invalida")
    if not tem_permissao(db, usuario, modulo):
        raise HTTPException(status_code=403, detail="Acesso negado")

    if entidade == "aluno":
        aluno_id = entidade_id
    elif entidade == "registro":
        registro = db.query(Registro).filter(Registro.id == entidade_id).first()
        if not registro:
            raise HTTPException(status_code=404, detail="Registro nao encontrado")
        aluno_id = registro.aluno_id
    else:
        ocorrencia = db.query(Ocorrencia).filter(Ocorrencia.id == entidade_id).first()
        if not ocorrencia:
            raise HTTPException(status_code=404, detail="Ocorrencia nao encontrada")
        aluno_id = ocorrencia.aluno_id

    exigir_acesso_aluno(db, usuario, aluno_id)


def registrar_auditoria_sistema(db: Session, usuario: Usuario, acao: str, entidade: str, entidade_id: int | None = None, detalhes: str | None = None, request: Request | None = None):
    auditoria = Auditoria(
        usuario_id=usuario.id,
        usuario_nome=usuario.nome,
        acao=acao,
        entidade=entidade,
        entidade_id=entidade_id,
        detalhes=detalhes,
    )
    if request and hasattr(auditoria, "ip"):
        auditoria.ip = request.client.host if request.client else None
        auditoria.user_agent = request.headers.get("user-agent")
    db.add(auditoria)


def get_configuracoes(db: Session):
    existentes = {c.chave: c.valor for c in db.query(ConfiguracaoSistema).all()}
    for chave, valor in CONFIG_PADRAO.items():
        if chave not in existentes:
            db.add(ConfiguracaoSistema(chave=chave, valor=valor))
            existentes[chave] = valor
    db.commit()
    return existentes


def texto_para_lista(valor: str | None):
    return [linha.strip() for linha in (valor or "").splitlines() if linha.strip()]


def lista_para_texto(lista: list[str]):
    return "\n".join(item.strip() for item in lista if item.strip())


def listas_operacionais(db: Session):
    cfg = get_configuracoes(db)
    return {
        "motivos_atraso": texto_para_lista(cfg.get("motivos_atraso")),
        "motivos_saida": texto_para_lista(cfg.get("motivos_saida")),
        "tipos_ocorrencia": texto_para_lista(cfg.get("tipos_ocorrencia")),
        "medidas_ocorrencia": texto_para_lista(cfg.get("medidas_ocorrencia")),
    }


def parse_data(valor):
    if not valor:
        return None
    if isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor).split("T", 1)[0])


def parse_datetime(valor):
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor
    return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).replace(tzinfo=None)


def caminho_backup_seguro(nome: str):
    caminho = (BACKUP_DIR / nome).resolve()
    pasta_backup = BACKUP_DIR.resolve()
    if not caminho.exists() or caminho.parent != pasta_backup:
        raise HTTPException(status_code=404, detail="Backup nao encontrado")
    return caminho


def gerar_backup_json(db: Session, destino: Path):
    dados = {
        "gerado_em": datetime.now().isoformat(),
        "anos_letivos": [vars(a) for a in db.query(AnoLetivo).all()],
        "alunos": [vars(a) for a in db.query(Aluno).all()],
        "cursos": [vars(c) for c in db.query(Curso).all()],
        "turmas": [vars(t) for t in db.query(Turma).all()],
        "registros": [vars(r) for r in db.query(Registro).all()],
        "ocorrencias": [vars(o) for o in db.query(Ocorrencia).all()],
        "matriculas_historico": [vars(m) for m in db.query(MatriculaHistorico).all()],
        "usuarios": [
            {k: v for k, v in vars(u).items() if k != "senha_hash"}
            for u in db.query(Usuario).all()
        ],
    }
    for lista in dados.values():
        if isinstance(lista, list):
            for item in lista:
                item.pop("_sa_instance_state", None)
    destino.write_text(json.dumps(dados, default=str, ensure_ascii=False, indent=2), encoding="utf-8")


def gerar_backup_sql(destino: Path):
    pg_dump = localizar_pg_dump()
    if not pg_dump:
        raise HTTPException(status_code=500, detail="pg_dump nao encontrado neste servidor. Gere backup JSON ou instale as ferramentas do PostgreSQL.")

    url = urlparse(database_url())
    env = os.environ.copy()
    env["PGPASSWORD"] = url.password or ""
    comando = [
        pg_dump,
        "-h", url.hostname or "localhost",
        "-p", str(url.port or 5432),
        "-U", url.username or "postgres",
        "-d", (url.path or "").lstrip("/"),
        "-f", str(destino),
        "--clean",
        "--if-exists",
    ]
    resultado = subprocess.run(comando, env=env, capture_output=True, text=True)
    if resultado.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Erro ao gerar backup SQL: {resultado.stderr}")


def restaurar_backup_sql(caminho: Path):
    psql = localizar_psql()
    if not psql:
        raise HTTPException(status_code=500, detail="psql nao encontrado neste servidor. Restaure este SQL pelo painel do banco ou instale as ferramentas do PostgreSQL.")

    url = urlparse(database_url())
    env = os.environ.copy()
    env["PGPASSWORD"] = url.password or ""
    comando = [
        psql,
        "-h", url.hostname or "localhost",
        "-p", str(url.port or 5432),
        "-U", url.username or "postgres",
        "-d", (url.path or "").lstrip("/"),
        "-v", "ON_ERROR_STOP=1",
        "-f", str(caminho),
    ]
    resultado = subprocess.run(comando, env=env, capture_output=True, text=True)
    if resultado.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Erro ao restaurar backup SQL: {resultado.stderr}")


def caminho_anexo_seguro(anexo: Anexo):
    caminho = Path(anexo.caminho)
    if anexo.caminho.startswith("/static/uploads/"):
        caminho = Path(anexo.caminho.lstrip("/"))
    caminho = caminho.resolve()
    pasta_upload = UPLOAD_DIR.resolve()
    pasta_static_antiga = Path("static/uploads").resolve()
    if caminho.exists() and (caminho.parent == pasta_upload or caminho.parent == pasta_static_antiga):
        return caminho
    return None


def get_permissoes(db: Session):
    existentes = {p.perfil: json.loads(p.permissoes) for p in db.query(PermissaoPerfil).all()}
    for perfil, permissoes in PERMISSOES_PADRAO.items():
        if perfil not in existentes:
            db.add(PermissaoPerfil(perfil=perfil, permissoes=json.dumps(permissoes)))
            existentes[perfil] = permissoes
    db.commit()
    return existentes


def turma_label(turma: Turma | None, cursos_por_id: dict[int, Curso]):
    if not turma:
        return "-"
    curso = cursos_por_id.get(turma.curso_id)
    return f"{turma.ano}º {turma.letra} - {curso.nome if curso else ''}"


@router.get("/sistema/configuracoes")
def obter_configuracoes(db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    return get_configuracoes(db)


@router.put("/sistema/configuracoes")
def salvar_configuracoes(dados: ConfiguracaoUpdate, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    for chave, valor in dados.configuracoes.items():
        item = db.query(ConfiguracaoSistema).filter(ConfiguracaoSistema.chave == chave).first()
        if not item:
            item = ConfiguracaoSistema(chave=chave, valor=valor)
            db.add(item)
        else:
            item.valor = valor
            item.atualizado_em = datetime.now()
    registrar_auditoria_sistema(db, usuario, "salvou", "configuracoes", None, "configuracoes gerais", request)
    db.commit()
    return {"mensagem": "Configuracoes salvas"}


@router.get("/sistema/listas-operacionais")
def obter_listas_operacionais(db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    if not any(tem_permissao(db, usuario, modulo) for modulo in ["configuracoes", "registros", "ocorrencias"]):
        raise HTTPException(status_code=403, detail="Acesso negado")
    return listas_operacionais(db)


@router.put("/sistema/listas-operacionais")
def salvar_listas_operacionais(dados: ListasOperacionaisUpdate, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    valores = {
        "motivos_atraso": lista_para_texto(dados.motivos_atraso),
        "motivos_saida": lista_para_texto(dados.motivos_saida),
        "tipos_ocorrencia": lista_para_texto(dados.tipos_ocorrencia),
        "medidas_ocorrencia": lista_para_texto(dados.medidas_ocorrencia),
    }
    for chave, valor in valores.items():
        item = db.query(ConfiguracaoSistema).filter(ConfiguracaoSistema.chave == chave).first()
        if not item:
            item = ConfiguracaoSistema(chave=chave, valor=valor)
            db.add(item)
        else:
            item.valor = valor
            item.atualizado_em = datetime.now()
    registrar_auditoria_sistema(db, usuario, "salvou", "listas_operacionais", None, "motivos, medidas e tipos", request)
    db.commit()
    return {"mensagem": "Listas salvas"}


@router.get("/sistema/anos-letivos")
def listar_anos_letivos(db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    obter_ano_letivo_ativo(db)
    db.commit()
    return db.query(AnoLetivo).order_by(AnoLetivo.ano.desc()).all()


@router.post("/sistema/anos-letivos")
def criar_ano_letivo(dados: AnoLetivoCreate, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    if dados.ativo:
        db.query(AnoLetivo).update({AnoLetivo.ativo: False})
    ano = AnoLetivo(**dados.model_dump())
    db.add(ano)
    db.flush()
    registrar_auditoria_sistema(db, usuario, "criou", "ano_letivo", ano.id, ano.nome, request)
    db.commit()
    db.refresh(ano)
    return ano


@router.put("/sistema/anos-letivos/{ano_id}/ativar")
def ativar_ano_letivo(ano_id: int, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    ano = db.query(AnoLetivo).filter(AnoLetivo.id == ano_id).first()
    if not ano:
        raise HTTPException(status_code=404, detail="Ano letivo nao encontrado")
    if getattr(ano, "encerrado", False):
        raise HTTPException(status_code=400, detail="Ano letivo encerrado nao pode ser ativado")
    db.query(AnoLetivo).update({AnoLetivo.ativo: False})
    ano.ativo = True
    registrar_auditoria_sistema(db, usuario, "ativou", "ano_letivo", ano.id, ano.nome, request)
    db.commit()
    return {"mensagem": "Ano letivo ativado"}


@router.put("/sistema/anos-letivos/{ano_id}/encerrar")
def encerrar_ano_letivo(ano_id: int, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    ano = db.query(AnoLetivo).filter(AnoLetivo.id == ano_id).first()
    if not ano:
        raise HTTPException(status_code=404, detail="Ano letivo nao encontrado")
    ano.encerrado = True
    ano.ativo = False
    registrar_auditoria_sistema(db, usuario, "encerrou", "ano_letivo", ano.id, ano.nome, request)
    db.commit()
    return {"mensagem": "Ano letivo encerrado"}


@router.get("/sistema/permissoes")
def listar_permissoes(db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    return get_permissoes(db)


@router.put("/sistema/permissoes")
def salvar_permissoes(dados: PermissaoUpdate, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_configuracoes(db, usuario)
    item = db.query(PermissaoPerfil).filter(PermissaoPerfil.perfil == dados.perfil).first()
    if not item:
        item = PermissaoPerfil(perfil=dados.perfil, permissoes=json.dumps(dados.permissoes))
        db.add(item)
    else:
        item.permissoes = json.dumps(dados.permissoes)
        item.atualizado_em = datetime.now()
    registrar_auditoria_sistema(db, usuario, "salvou", "permissoes", None, dados.perfil, request)
    db.commit()
    return {"mensagem": "Permissoes salvas"}


@router.get("/sistema/auditoria")
def listar_auditoria(
    usuario_nome: str | None = Query(None),
    acao: str | None = Query(None),
    entidade: str | None = Query(None),
    data_inicio: date | None = Query(None),
    data_fim: date | None = Query(None),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_usuario_atual),
):
    exigir_configuracoes(db, usuario)
    query = db.query(Auditoria)
    if usuario_nome:
        query = query.filter(Auditoria.usuario_nome.ilike(f"%{usuario_nome}%"))
    if acao:
        query = query.filter(Auditoria.acao.ilike(f"%{acao}%"))
    if entidade:
        query = query.filter(Auditoria.entidade.ilike(f"%{entidade}%"))
    if data_inicio:
        query = query.filter(Auditoria.criado_em >= datetime.combine(data_inicio, datetime.min.time()))
    if data_fim:
        query = query.filter(Auditoria.criado_em <= datetime.combine(data_fim, datetime.max.time()))
    return query.order_by(Auditoria.criado_em.desc()).limit(500).all()


@router.get("/sistema/backups")
def listar_backups(db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_admin(usuario)
    arquivos = []
    caminhos = list(BACKUP_DIR.glob("backup_*")) + list(BACKUP_DIR.glob("anexos_*"))
    for caminho in sorted(caminhos, key=lambda p: p.stat().st_mtime, reverse=True):
        arquivos.append({
            "nome": caminho.name,
            "tamanho": caminho.stat().st_size,
            "criado_em": datetime.fromtimestamp(caminho.stat().st_mtime),
            "url": app_url(f"/api/sistema/backups/{caminho.name}")
        })
    return arquivos


@router.post("/sistema/backups")
async def gerar_backup(request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_admin(usuario)
    tipo = request.query_params.get("tipo")
    if not tipo:
        form = await request.form()
        tipo = str(form.get("tipo") or "auto")
    agora = datetime.now().strftime("%Y%m%d_%H%M%S")
    tipo = (tipo or "auto").lower()
    if tipo not in ["auto", "sql", "json"]:
        raise HTTPException(status_code=400, detail="Tipo de backup invalido")

    if tipo == "sql" or (tipo == "auto" and localizar_pg_dump()):
        nome = f"backup_{agora}.sql"
        destino = BACKUP_DIR / nome
        gerar_backup_sql(destino)
        tipo_gerado = "sql"
    else:
        nome = f"backup_{agora}.json"
        destino = BACKUP_DIR / nome
        gerar_backup_json(db, destino)
        tipo_gerado = "json"

    registrar_auditoria_sistema(db, usuario, "gerou", "backup", None, nome, request)
    db.commit()
    return {
        "nome": nome,
        "tamanho": destino.stat().st_size,
        "url": app_url(f"/api/sistema/backups/{nome}"),
        "tipo": tipo_gerado,
    }


@router.post("/sistema/backups/anexos")
def gerar_backup_anexos(request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_admin(usuario)
    agora = datetime.now().strftime("%Y%m%d_%H%M%S")
    nome = f"anexos_{agora}.zip"
    destino = BACKUP_DIR / nome
    anexos = db.query(Anexo).order_by(Anexo.criado_em).all()
    manifesto = []

    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as pacote:
        for anexo in anexos:
            caminho = caminho_anexo_seguro(anexo)
            existe = bool(caminho)
            manifesto.append({
                "id": anexo.id,
                "entidade": anexo.entidade,
                "entidade_id": anexo.entidade_id,
                "nome_original": anexo.nome_original,
                "nome_arquivo": anexo.nome_arquivo,
                "content_type": anexo.content_type,
                "tamanho": anexo.tamanho,
                "enviado_por_nome": anexo.enviado_por_nome,
                "criado_em": anexo.criado_em.isoformat() if anexo.criado_em else None,
                "incluido_no_zip": existe,
            })
            if existe:
                pasta = f"{anexo.entidade}_{anexo.entidade_id}"
                pacote.write(caminho, f"{pasta}/{anexo.nome_arquivo}")

        pacote.writestr(
            "manifesto_anexos.json",
            json.dumps({
                "gerado_em": datetime.now().isoformat(),
                "total_anexos": len(anexos),
                "total_arquivos_incluidos": sum(1 for item in manifesto if item["incluido_no_zip"]),
                "anexos": manifesto,
            }, ensure_ascii=False, indent=2),
        )

    registrar_auditoria_sistema(db, usuario, "gerou", "backup_anexos", None, nome, request)
    db.commit()
    return {
        "nome": nome,
        "tamanho": destino.stat().st_size,
        "url": app_url(f"/api/sistema/backups/{nome}"),
        "tipo": "anexos",
        "total_anexos": len(anexos),
        "total_arquivos": sum(1 for item in manifesto if item["incluido_no_zip"]),
    }


@router.post("/sistema/backups/restaurar-upload")
async def restaurar_backup_upload(
    request: Request,
    confirmacao: str = Form(...),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_usuario_atual),
):
    exigir_admin(usuario)
    extensao = Path(arquivo.filename or "").suffix.lower()
    if extensao not in [".json", ".sql"]:
        raise HTTPException(status_code=400, detail="Envie um arquivo .json ou .sql")

    agora = datetime.now().strftime("%Y%m%d_%H%M%S")
    nome_seguro = f"upload_restore_{agora}{extensao}"
    destino = BACKUP_DIR / nome_seguro
    destino.write_bytes(await arquivo.read())

    if extensao == ".sql":
        if confirmacao != "RESTAURAR SQL":
            raise HTTPException(status_code=400, detail="Digite RESTAURAR SQL para confirmar")
        restaurar_backup_sql(destino)
        return {"mensagem": "Backup SQL enviado para restauracao com sucesso"}

    if confirmacao != "RESTAURAR":
        raise HTTPException(status_code=400, detail="Digite RESTAURAR para confirmar")

    return restaurar_backup(nome_seguro, RestaurarBackupRequest(confirmacao=confirmacao), request, db, usuario)


@router.get("/sistema/backups/{nome}")
def baixar_backup(nome: str, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_admin(usuario)
    caminho = caminho_backup_seguro(nome)
    registrar_auditoria_sistema(db, usuario, "baixou", "backup", None, nome, request)
    db.commit()
    return FileResponse(caminho, filename=nome, media_type="application/octet-stream")


@router.post("/sistema/backups/{nome}/restaurar")
def restaurar_backup(nome: str, dados: RestaurarBackupRequest, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_admin(usuario)
    caminho = caminho_backup_seguro(nome)
    extensao = caminho.suffix.lower()
    if extensao == ".sql":
        if dados.confirmacao != "RESTAURAR SQL":
            raise HTTPException(status_code=400, detail="Digite RESTAURAR SQL para confirmar")
        restaurar_backup_sql(caminho)
        return {"mensagem": "Backup SQL restaurado com sucesso"}
    if dados.confirmacao != "RESTAURAR":
        raise HTTPException(status_code=400, detail="Digite RESTAURAR para confirmar")
    if extensao != ".json":
        raise HTTPException(status_code=400, detail="A restauracao aceita backups JSON ou SQL.")

    conteudo = json.loads(caminho.read_text(encoding="utf-8"))
    try:
        db.query(MatriculaHistorico).delete()
        db.query(Ocorrencia).delete()
        db.query(Registro).delete()
        db.query(Aluno).delete()
        db.query(Turma).delete()
        db.query(Curso).delete()
        if conteudo.get("anos_letivos") is not None:
            db.query(AnoLetivo).delete()

        for item in conteudo.get("anos_letivos", []):
            db.add(AnoLetivo(
                id=item.get("id"),
                nome=item.get("nome"),
                ano=item.get("ano"),
                data_inicio=parse_data(item.get("data_inicio")),
                data_fim=parse_data(item.get("data_fim")),
                ativo=bool(item.get("ativo")),
                encerrado=bool(item.get("encerrado")),
                criado_em=parse_datetime(item.get("criado_em")) or datetime.now(),
            ))
        db.flush()
        for item in conteudo.get("cursos", []):
            db.add(Curso(id=item.get("id"), nome=item.get("nome"), sigla=item.get("sigla")))
        db.flush()
        for item in conteudo.get("turmas", []):
            db.add(Turma(id=item.get("id"), ano=item.get("ano"), letra=item.get("letra"), curso_id=item.get("curso_id")))
        db.flush()
        for item in conteudo.get("alunos", []):
            db.add(Aluno(
                id=item.get("id"),
                nome=item.get("nome"),
                matricula=item.get("matricula"),
                data_nascimento=parse_data(item.get("data_nascimento")),
                responsavel=item.get("responsavel"),
                contato_responsavel=item.get("contato_responsavel"),
                turma_id=item.get("turma_id"),
                status=item.get("status") or "ativo",
                ano_letivo_id=item.get("ano_letivo_id"),
            ))
        db.flush()
        for item in conteudo.get("registros", []):
            db.add(Registro(
                id=item.get("id"),
                aluno_id=item.get("aluno_id"),
                data=parse_data(item.get("data")),
                tipo=item.get("tipo"),
                aula=item.get("aula"),
                aula_retorno_prevista=item.get("aula_retorno_prevista"),
                aula_retorno_real=item.get("aula_retorno_real"),
                tipo_saida=item.get("tipo_saida"),
                status_retorno=item.get("status_retorno"),
                motivo=item.get("motivo"),
                tem_documento=item.get("tem_documento"),
                observacoes=item.get("observacoes"),
                ano_letivo_id=item.get("ano_letivo_id"),
                criado_em=parse_datetime(item.get("criado_em")) or datetime.now(),
            ))
        for item in conteudo.get("ocorrencias", []):
            db.add(Ocorrencia(
                id=item.get("id"),
                aluno_id=item.get("aluno_id"),
                data=parse_data(item.get("data")),
                tipo=item.get("tipo"),
                descricao=item.get("descricao"),
                medida=item.get("medida"),
                registrado_por=item.get("registrado_por"),
                responsavel_notificado=item.get("responsavel_notificado"),
                numero_ocorrencia=item.get("numero_ocorrencia"),
                gravidade=item.get("gravidade") or "Leve",
                status=item.get("status") or "Aberta",
                acoes_tomadas=item.get("acoes_tomadas"),
                editado_por=item.get("editado_por"),
                editado_em=parse_datetime(item.get("editado_em")),
                ano_letivo_id=item.get("ano_letivo_id"),
            ))
        for item in conteudo.get("matriculas_historico", []):
            db.add(MatriculaHistorico(
                id=item.get("id"),
                aluno_id=item.get("aluno_id"),
                turma_id=item.get("turma_id"),
                ano_letivo_id=item.get("ano_letivo_id"),
                status=item.get("status") or "ativo",
                data_inicio=parse_data(item.get("data_inicio")) or date.today(),
                data_fim=parse_data(item.get("data_fim")),
                criado_em=parse_datetime(item.get("criado_em")) or datetime.now(),
            ))
        registrar_auditoria_sistema(db, usuario, "restaurou", "backup", None, nome, request)
        db.commit()
    except Exception as erro:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Erro ao restaurar backup: {erro}")
    return {"mensagem": "Backup restaurado com sucesso"}


@router.get("/sistema/anexos")
def listar_anexos(entidade: str | None = None, entidade_id: int | None = None, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    exigir_acesso_anexo(db, usuario, entidade, entidade_id)
    query = db.query(Anexo)
    if entidade:
        query = query.filter(Anexo.entidade == entidade)
    if entidade_id:
        query = query.filter(Anexo.entidade_id == entidade_id)
    anexos = query.order_by(Anexo.criado_em.desc()).limit(100).all()
    return [
        {
            "id": anexo.id,
            "entidade": anexo.entidade,
            "entidade_id": anexo.entidade_id,
            "nome_original": anexo.nome_original,
            "nome_arquivo": anexo.nome_arquivo,
            "content_type": anexo.content_type,
            "tamanho": anexo.tamanho,
            "enviado_por_nome": anexo.enviado_por_nome,
            "criado_em": anexo.criado_em,
            "url": app_url(f"/api/sistema/anexos/{anexo.id}/download"),
        }
        for anexo in anexos
    ]


@router.post("/sistema/anexos")
async def enviar_anexo(
    request: Request,
    entidade: str = Form(...),
    entidade_id: int = Form(...),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_usuario_atual),
):
    exigir_acesso_anexo(db, usuario, entidade, entidade_id)
    extensao = Path(arquivo.filename or "arquivo").suffix.lower()
    if extensao not in EXTENSOES_ANEXO_PERMITIDAS:
        raise HTTPException(status_code=400, detail="Tipo de arquivo nao permitido")
    nome_arquivo = f"{uuid.uuid4().hex}{extensao}"
    caminho = UPLOAD_DIR / nome_arquivo
    conteudo = await arquivo.read()
    if len(conteudo) > TAMANHO_MAX_ANEXO:
        raise HTTPException(status_code=400, detail="Arquivo maior que 10 MB")
    caminho.write_bytes(conteudo)

    anexo = Anexo(
        entidade=entidade,
        entidade_id=entidade_id,
        nome_original=arquivo.filename or nome_arquivo,
        nome_arquivo=nome_arquivo,
        caminho=str(caminho),
        content_type=arquivo.content_type,
        tamanho=len(conteudo),
        enviado_por_id=usuario.id,
        enviado_por_nome=usuario.nome,
    )
    db.add(anexo)
    db.flush()
    registrar_auditoria_sistema(db, usuario, "anexou", entidade, entidade_id, anexo.nome_original, request)
    db.commit()
    db.refresh(anexo)
    return {
        "id": anexo.id,
        "nome_original": anexo.nome_original,
        "url": app_url(f"/api/sistema/anexos/{anexo.id}/download"),
    }


@router.get("/sistema/anexos/{anexo_id}/download")
def baixar_anexo(anexo_id: int, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    anexo = db.query(Anexo).filter(Anexo.id == anexo_id).first()
    if not anexo:
        raise HTTPException(status_code=404, detail="Anexo nao encontrado")
    exigir_acesso_anexo(db, usuario, anexo.entidade, anexo.entidade_id)
    caminho = caminho_anexo_seguro(anexo)
    if not caminho:
        raise HTTPException(status_code=404, detail="Arquivo nao encontrado")
    registrar_auditoria_sistema(db, usuario, "baixou", "anexo", anexo.id, anexo.nome_original, request)
    db.commit()
    return FileResponse(caminho, filename=anexo.nome_original, media_type=anexo.content_type or "application/octet-stream")


@router.delete("/sistema/anexos/{anexo_id}")
def excluir_anexo(anexo_id: int, request: Request, db: Session = Depends(get_db), usuario: Usuario = Depends(get_usuario_atual)):
    anexo = db.query(Anexo).filter(Anexo.id == anexo_id).first()
    if not anexo:
        raise HTTPException(status_code=404, detail="Anexo nao encontrado")
    exigir_acesso_anexo(db, usuario, anexo.entidade, anexo.entidade_id)
    caminho = caminho_anexo_seguro(anexo)
    if caminho:
        caminho.unlink()
    registrar_auditoria_sistema(db, usuario, "excluiu", "anexo", anexo.id, anexo.nome_original, request)
    db.delete(anexo)
    db.commit()
    return {"mensagem": "Anexo excluido"}


@router.get("/sistema/relatorios/oficial", response_class=HTMLResponse)
def relatorio_oficial(
    tipo: str = Query("turmas"),
    turma_id: int | None = Query(None),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(get_usuario_atual),
):
    exigir_configuracoes(db, usuario)
    config = get_configuracoes(db)
    cursos = {c.id: c for c in db.query(Curso).all()}
    turmas = {t.id: t for t in db.query(Turma).all()}
    alunos = db.query(Aluno).all()
    if turma_id:
        alunos = [a for a in alunos if a.turma_id == turma_id]
    registros = db.query(Registro).all()
    ocorrencias = db.query(Ocorrencia).all()

    linhas = []
    titulo = "Relatório por turma"
    if tipo == "alunos":
        titulo = "Relatório de alunos"
        for aluno in alunos:
            linhas.append([aluno.nome, aluno.matricula, turma_label(turmas.get(aluno.turma_id), cursos), aluno.status])
        cabecalho = ["Aluno", "Matrícula", "Turma", "Status"]
    elif tipo == "ocorrencias":
        titulo = "Relatório de ocorrências"
        for ocorrencia in ocorrencias:
            aluno = next((a for a in alunos if a.id == ocorrencia.aluno_id), None)
            if aluno:
                linhas.append([str(ocorrencia.data), aluno.nome, turma_label(turmas.get(aluno.turma_id), cursos), ocorrencia.tipo, ocorrencia.gravidade or "Leve", ocorrencia.status or "Aberta"])
        cabecalho = ["Data", "Aluno", "Turma", "Tipo", "Gravidade", "Status"]
    else:
        for turma in turmas.values():
            if turma_id and turma.id != turma_id:
                continue
            ids = [a.id for a in alunos if a.turma_id == turma.id]
            linhas.append([
                turma_label(turma, cursos),
                len(ids),
                sum(1 for r in registros if r.aluno_id in ids and r.tipo == "Atraso"),
                sum(1 for r in registros if r.aluno_id in ids and r.tipo != "Atraso"),
                sum(1 for o in ocorrencias if o.aluno_id in ids),
            ])
        cabecalho = ["Turma", "Alunos", "Atrasos", "Saídas", "Ocorrências"]

    turma_filtro = turmas.get(turma_id) if turma_id else None
    filtros_usados = [
        f"Tipo: {titulo}",
        f"Turma: {turma_label(turma_filtro, cursos) if turma_filtro else 'Todas'}",
        f"Emitido por: {usuario.nome}",
    ]
    numero_documento = f"REL-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    tabela = "".join(
        f"<tr><td class='num'>{indice}</td>" + "".join(f"<td>{texto_html_seguro(col)}</td>" for col in linha) + "</tr>"
        for indice, linha in enumerate(linhas, start=1)
    )
    head = "<th class='num'>#</th>" + "".join(f"<th>{texto_html_seguro(col)}</th>" for col in cabecalho)
    filtros_html = "".join(f"<span>{texto_html_seguro(item)}</span>" for item in filtros_usados)
    logo_url = app_url('/static/img/logo-escola.png')
    return f"""
    <!doctype html>
    <html lang="pt-BR">
    <head>
        <meta charset="utf-8">
        <title>{texto_html_seguro(titulo)}</title>
        <style>
            @page {{ size: A4; margin: 14mm; }}
            body {{ font-family: Arial, sans-serif; color: #111; margin: 0; font-size: 12px; }}
            .barra-acoes {{ margin-top: 18px; text-align: right; }}
            .barra-acoes button {{ border: 1px solid #0d6efd; background: #0d6efd; color: #fff; border-radius: 4px; padding: 8px 12px; cursor: pointer; }}
            .topo {{ display: flex; align-items: center; gap: 18px; border-bottom: 3px solid #0d6efd; padding-bottom: 12px; margin-bottom: 12px; }}
            .logo {{ width: 82px; height: 82px; object-fit: contain; }}
            .cabecalho {{ flex: 1; text-align: center; }}
            h1 {{ margin: 0; font-size: 20px; text-transform: uppercase; }}
            h2 {{ margin: 8px 0 0; font-size: 17px; }}
            .sub {{ margin-top: 4px; color: #555; }}
            .documento {{ text-align: right; color: #555; margin-bottom: 10px; }}
            .filtros {{ display: flex; flex-wrap: wrap; gap: 8px; border: 1px solid #ccc; background: #f8f9fa; padding: 8px; margin: 12px 0 16px; }}
            .filtros span {{ border-right: 1px solid #ccc; padding-right: 8px; }}
            .filtros span:last-child {{ border-right: 0; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 11px; }}
            th, td {{ border: 1px solid #999; padding: 6px; text-align: left; vertical-align: top; }}
            th {{ background: #e9ecef; font-weight: 700; }}
            tr:nth-child(even) td {{ background: #fbfbfb; }}
            .num {{ width: 32px; text-align: center; }}
            .assinaturas {{ display: grid; grid-template-columns: 1fr 1fr; gap: 46px; margin-top: 58px; }}
            .assinatura {{ text-align: center; }}
            .assinatura .linha {{ border-top: 1px solid #111; margin-bottom: 5px; }}
            .rodape {{ margin-top: 28px; display: flex; justify-content: space-between; font-size: 10px; color: #555; border-top: 1px solid #ccc; padding-top: 8px; }}
            @media print {{ .barra-acoes {{ display: none; }} }}
        </style>
    </head>
    <body>
        <div class="topo">
            <img class="logo" src="{logo_url}" onerror="this.style.display='none'">
            <div class="cabecalho">
                <h1>{texto_html_seguro(config.get("escola_nome", ""))}</h1>
                <div class="sub">{texto_html_seguro(config.get("escola_endereco", ""))}</div>
                <h2>{texto_html_seguro(titulo)}</h2>
            </div>
        </div>
        <div class="documento">Documento {numero_documento} | Emitido em {datetime.now().strftime("%d/%m/%Y %H:%M")}</div>
        <div class="filtros">{filtros_html}</div>
        <table><thead><tr>{head}</tr></thead><tbody>{tabela}</tbody></table>
        <div class="assinaturas">
            <div class="assinatura"><div class="linha"></div>Responsável pela emissão</div>
            <div class="assinatura"><div class="linha"></div>Gestão / Coordenação</div>
        </div>
        <div class="rodape">
            <div>Sistema de Gestão Escolar</div>
            <div>{numero_documento}</div>
        </div>
        <div class="barra-acoes"><button onclick="window.print()">Imprimir / salvar em PDF</button></div>
    </body>
    </html>
    """
