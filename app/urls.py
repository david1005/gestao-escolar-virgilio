from urllib.parse import urlsplit
from app.config import ROOT_PATH, normalizar_root_path


def app_url(caminho: str = '/') -> str:
    """Build a same-origin app path without trusting proxy-supplied prefixes."""
    partes = urlsplit(caminho)
    if (not caminho.startswith('/') or caminho.startswith('//') or partes.scheme or partes.netloc
            or any(c in caminho for c in ('\\', '\r', '\n'))
            or '%' in partes.path or any(p in {'.', '..'} for p in partes.path.split('/'))):
        raise ValueError('A URL deve ser um caminho interno absoluto.')
    if ROOT_PATH and (partes.path == ROOT_PATH or partes.path.startswith(ROOT_PATH + '/')):
        return caminho
    return ROOT_PATH + caminho


def caminho_interno(request) -> str:
    caminho = request.scope['path']
    raiz = request.scope.get('root_path', '').rstrip('/')
    if raiz and (caminho == raiz or caminho.startswith(raiz + '/')):
        return caminho[len(raiz):] or '/'
    return caminho
