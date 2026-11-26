# Inventario de Rotas do Portal GVT

Inventario dos decorators existentes. `ROOT_PATH` e aplicado na geracao das URLs;
os decorators internos permanecem inalterados. Exemplos externos abaixo usam `/gescola`.
As permissoes e dependencias de cada handler continuam sendo verificadas pelo backend.

| Metodo | Caminho interno completo | Caminho externo | Arquivo e handler |
|---|---|---|---|
| GET | `/login` | `/gescola/login` | `app/main.py:pagina_login` |
| GET | `/` | `/gescola/` | `app/main.py:root` |
| GET | `/manual` | `/gescola/manual` | `app/main.py:pagina_manual` |
| GET | `/notificacoes/preferencias` | `/gescola/notificacoes/preferencias` | `app/main.py:pagina_preferencias_notificacao` |
| GET | `/notificacoes` | `/gescola/notificacoes` | `app/main.py:pagina_notificacoes` |
| GET | `/alunos` | `/gescola/alunos` | `app/main.py:pagina_alunos` |
| GET | `/registros` | `/gescola/registros` | `app/main.py:pagina_registros` |
| GET | `/ocorrencias` | `/gescola/ocorrencias` | `app/main.py:pagina_ocorrencias` |
| GET | `/dashboard` | `/gescola/dashboard` | `app/main.py:pagina_dashboard` |
| GET | `/aluno/{aluno_id}` | `/gescola/aluno/{aluno_id}` | `app/main.py:pagina_aluno` |
| GET | `/usuarios` | `/gescola/usuarios` | `app/main.py:pagina_usuarios` |
| GET | `/configuracoes` | `/gescola/configuracoes` | `app/main.py:pagina_configuracoes` |
| POST | `/api/cursos/` | `/gescola/api/cursos/` | `app/routes/aluno.py:criar_curso` |
| GET | `/api/cursos/` | `/gescola/api/cursos/` | `app/routes/aluno.py:listar_cursos` |
| PUT | `/api/cursos/{curso_id}` | `/gescola/api/cursos/{curso_id}` | `app/routes/aluno.py:editar_curso` |
| POST | `/api/turmas/` | `/gescola/api/turmas/` | `app/routes/aluno.py:criar_turma` |
| GET | `/api/turmas/` | `/gescola/api/turmas/` | `app/routes/aluno.py:listar_turmas` |
| PUT | `/api/turmas/{turma_id}` | `/gescola/api/turmas/{turma_id}` | `app/routes/aluno.py:editar_turma` |
| POST | `/api/alunos/` | `/gescola/api/alunos/` | `app/routes/aluno.py:criar_aluno` |
| GET | `/api/alunos/` | `/gescola/api/alunos/` | `app/routes/aluno.py:listar_alunos` |
| GET | `/api/alunos/virada-ano/previa` | `/gescola/api/alunos/virada-ano/previa` | `app/routes/aluno.py:previa_virada_ano` |
| POST | `/api/alunos/virada-ano` | `/gescola/api/alunos/virada-ano` | `app/routes/aluno.py:realizar_virada_ano` |
| GET | `/api/alunos/{aluno_id}` | `/gescola/api/alunos/{aluno_id}` | `app/routes/aluno.py:buscar_aluno` |
| PUT | `/api/alunos/{aluno_id}` | `/gescola/api/alunos/{aluno_id}` | `app/routes/aluno.py:editar_aluno` |
| DELETE | `/api/alunos/{aluno_id}` | `/gescola/api/alunos/{aluno_id}` | `app/routes/aluno.py:excluir_aluno` |
| POST | `/api/alunos/importar-csv` | `/gescola/api/alunos/importar-csv` | `app/routes/aluno.py:importar_alunos_csv` |
| POST | `/api/alunos/importar-csv/preview` | `/gescola/api/alunos/importar-csv/preview` | `app/routes/aluno.py:preview_importar_alunos_csv` |
| POST | `/api/auth/login` | `/gescola/api/auth/login` | `app/routes/auth.py:login` |
| POST | `/api/auth/logout` | `/gescola/api/auth/logout` | `app/routes/auth.py:logout` |
| GET | `/api/auth/me` | `/gescola/api/auth/me` | `app/routes/auth.py:me` |
| GET | `/api/usuarios/` | `/gescola/api/usuarios/` | `app/routes/auth.py:listar_usuarios` |
| POST | `/api/usuarios/` | `/gescola/api/usuarios/` | `app/routes/auth.py:criar_usuario` |
| PUT | `/api/usuarios/{usuario_id}` | `/gescola/api/usuarios/{usuario_id}` | `app/routes/auth.py:editar_usuario` |
| DELETE | `/api/usuarios/{usuario_id}` | `/gescola/api/usuarios/{usuario_id}` | `app/routes/auth.py:excluir_usuario` |
| PUT | `/api/usuarios/{usuario_id}/resetar-senha` | `/gescola/api/usuarios/{usuario_id}/resetar-senha` | `app/routes/auth.py:resetar_senha_usuario` |
| PUT | `/api/auth/trocar-senha` | `/gescola/api/auth/trocar-senha` | `app/routes/auth.py:trocar_senha` |
| GET | `/api/dashboard/gerencial` | `/gescola/api/dashboard/gerencial` | `app/routes/dashboard.py:dashboard_gerencial` |
| GET | `/api/dashboard/resumo` | `/gescola/api/dashboard/resumo` | `app/routes/dashboard.py:resumo_geral` |
| GET | `/api/dashboard/atrasos-por-turma` | `/gescola/api/dashboard/atrasos-por-turma` | `app/routes/dashboard.py:atrasos_por_turma` |
| GET | `/api/dashboard/ocorrencias-por-turma` | `/gescola/api/dashboard/ocorrencias-por-turma` | `app/routes/dashboard.py:ocorrencias_por_turma` |
| GET | `/api/dashboard/ranking-ocorrencias` | `/gescola/api/dashboard/ranking-ocorrencias` | `app/routes/dashboard.py:ranking_ocorrencias` |
| GET | `/api/dashboard/ranking-atrasos` | `/gescola/api/dashboard/ranking-atrasos` | `app/routes/dashboard.py:ranking_atrasos` |
| GET | `/api/dashboard/aluno/{aluno_id}` | `/gescola/api/dashboard/aluno/{aluno_id}` | `app/routes/dashboard.py:dashboard_aluno` |
| GET | `/api/notificacoes/preferencias` | `/gescola/api/notificacoes/preferencias` | `app/routes/notificacoes.py:obter_preferencias` |
| PUT | `/api/notificacoes/preferencias` | `/gescola/api/notificacoes/preferencias` | `app/routes/notificacoes.py:salvar_preferencias` |
| GET | `/api/notificacoes/resumo` | `/gescola/api/notificacoes/resumo` | `app/routes/notificacoes.py:resumo` |
| GET | `/api/notificacoes/` | `/gescola/api/notificacoes/` | `app/routes/notificacoes.py:listar` |
| PUT | `/api/notificacoes/ler-todas` | `/gescola/api/notificacoes/ler-todas` | `app/routes/notificacoes.py:ler_todas` |
| PUT | `/api/notificacoes/{id}/ler` | `/gescola/api/notificacoes/{id}/ler` | `app/routes/notificacoes.py:ler` |
| GET | `/api/notificacoes/{id}/abrir` | `/gescola/api/notificacoes/{id}/abrir` | `app/routes/notificacoes.py:abrir` |
| POST | `/api/ocorrencias/` | `/gescola/api/ocorrencias/` | `app/routes/ocorrencia.py:criar_ocorrencia` |
| GET | `/api/ocorrencias/` | `/gescola/api/ocorrencias/` | `app/routes/ocorrencia.py:listar_ocorrencias` |
| GET | `/api/ocorrencias/aluno/{aluno_id}` | `/gescola/api/ocorrencias/aluno/{aluno_id}` | `app/routes/ocorrencia.py:ocorrencias_por_aluno` |
| GET | `/api/ocorrencias/contar/{aluno_id}` | `/gescola/api/ocorrencias/contar/{aluno_id}` | `app/routes/ocorrencia.py:contar_ocorrencias` |
| PUT | `/api/ocorrencias/{ocorrencia_id}` | `/gescola/api/ocorrencias/{ocorrencia_id}` | `app/routes/ocorrencia.py:editar_ocorrencia` |
| DELETE | `/api/ocorrencias/{ocorrencia_id}` | `/gescola/api/ocorrencias/{ocorrencia_id}` | `app/routes/ocorrencia.py:excluir_ocorrencia` |
| POST | `/api/registros/` | `/gescola/api/registros/` | `app/routes/registro.py:criar_registro` |
| GET | `/api/registros/` | `/gescola/api/registros/` | `app/routes/registro.py:listar_registros` |
| GET | `/api/registros/aluno/{aluno_id}` | `/gescola/api/registros/aluno/{aluno_id}` | `app/routes/registro.py:registros_por_aluno` |
| PUT | `/api/registros/{registro_id}` | `/gescola/api/registros/{registro_id}` | `app/routes/registro.py:editar_registro` |
| PUT | `/api/registros/{registro_id}/confirmar-retorno` | `/gescola/api/registros/{registro_id}/confirmar-retorno` | `app/routes/registro.py:confirmar_retorno` |
| DELETE | `/api/registros/{registro_id}` | `/gescola/api/registros/{registro_id}` | `app/routes/registro.py:excluir_registro` |
| GET | `/api/sistema/configuracoes` | `/gescola/api/sistema/configuracoes` | `app/routes/sistema.py:obter_configuracoes` |
| PUT | `/api/sistema/configuracoes` | `/gescola/api/sistema/configuracoes` | `app/routes/sistema.py:salvar_configuracoes` |
| GET | `/api/sistema/listas-operacionais` | `/gescola/api/sistema/listas-operacionais` | `app/routes/sistema.py:obter_listas_operacionais` |
| PUT | `/api/sistema/listas-operacionais` | `/gescola/api/sistema/listas-operacionais` | `app/routes/sistema.py:salvar_listas_operacionais` |
| GET | `/api/sistema/anos-letivos` | `/gescola/api/sistema/anos-letivos` | `app/routes/sistema.py:listar_anos_letivos` |
| POST | `/api/sistema/anos-letivos` | `/gescola/api/sistema/anos-letivos` | `app/routes/sistema.py:criar_ano_letivo` |
| PUT | `/api/sistema/anos-letivos/{ano_id}/ativar` | `/gescola/api/sistema/anos-letivos/{ano_id}/ativar` | `app/routes/sistema.py:ativar_ano_letivo` |
| PUT | `/api/sistema/anos-letivos/{ano_id}/encerrar` | `/gescola/api/sistema/anos-letivos/{ano_id}/encerrar` | `app/routes/sistema.py:encerrar_ano_letivo` |
| GET | `/api/sistema/permissoes` | `/gescola/api/sistema/permissoes` | `app/routes/sistema.py:listar_permissoes` |
| PUT | `/api/sistema/permissoes` | `/gescola/api/sistema/permissoes` | `app/routes/sistema.py:salvar_permissoes` |
| GET | `/api/sistema/auditoria` | `/gescola/api/sistema/auditoria` | `app/routes/sistema.py:listar_auditoria` |
| GET | `/api/sistema/backups` | `/gescola/api/sistema/backups` | `app/routes/sistema.py:listar_backups` |
| POST | `/api/sistema/backups` | `/gescola/api/sistema/backups` | `app/routes/sistema.py:gerar_backup` |
| POST | `/api/sistema/backups/anexos` | `/gescola/api/sistema/backups/anexos` | `app/routes/sistema.py:gerar_backup_anexos` |
| POST | `/api/sistema/backups/restaurar-upload` | `/gescola/api/sistema/backups/restaurar-upload` | `app/routes/sistema.py:restaurar_backup_upload` |
| GET | `/api/sistema/backups/{nome}` | `/gescola/api/sistema/backups/{nome}` | `app/routes/sistema.py:baixar_backup` |
| POST | `/api/sistema/backups/{nome}/restaurar` | `/gescola/api/sistema/backups/{nome}/restaurar` | `app/routes/sistema.py:restaurar_backup` |
| GET | `/api/sistema/anexos` | `/gescola/api/sistema/anexos` | `app/routes/sistema.py:listar_anexos` |
| POST | `/api/sistema/anexos` | `/gescola/api/sistema/anexos` | `app/routes/sistema.py:enviar_anexo` |
| GET | `/api/sistema/anexos/{anexo_id}/download` | `/gescola/api/sistema/anexos/{anexo_id}/download` | `app/routes/sistema.py:baixar_anexo` |
| DELETE | `/api/sistema/anexos/{anexo_id}` | `/gescola/api/sistema/anexos/{anexo_id}` | `app/routes/sistema.py:excluir_anexo` |
| GET | `/api/sistema/relatorios/oficial` | `/gescola/api/sistema/relatorios/oficial` | `app/routes/sistema.py:relatorio_oficial` |

A montagem de estaticos tambem permanece interna: `/static/{path}` ->
`/gescola/static/{path}`. CSS, JS, imagens e fontes passam pela mesma montagem.

Em desenvolvimento, `/docs`, `/redoc` e `/openapi.json` sao endpoints do framework;
o prefixo se aplica a suas URLs. Em producao esses tres endpoints continuam desabilitados.

As barras finais fazem parte do contrato existente: por exemplo, `/api/alunos`
redireciona para `/api/alunos/`, preservando o prefixo publico e o esquema confiavel.
