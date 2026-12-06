"""Sobe o processo web com inicialização explícita e opcional.

EDUCAMAIS_INICIALIZAR_BANCO_VAZIO=1 cria o schema somente se o PostgreSQL
não tiver tabelas. Sem essa variável, nenhuma migration é executada.

No Linux o servidor é o Gunicorn, em 0.0.0.0:$PORT. No Windows o Gunicorn
não cria workers; a simulação local usa a Waitress no mesmo endereço.
"""
import os
import sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
os.chdir(RAIZ)


def inicializacao_pedida():
    from src.config import flag_env
    return flag_env("EDUCAMAIS_INICIALIZAR_BANCO_VAZIO")


def inicializacao_admin_pedida():
    from src.config import flag_env
    return flag_env("EDUCAMAIS_PROVISIONAR_ADMIN_INICIAL")


def comando_gunicorn(porta):
    return [
        "gunicorn",
        "wsgi:app",
        "--bind", "0.0.0.0:%s" % porta,
        "--workers", "1",
        "--timeout", "120",
    ]


def executar_inicializacao_explicita():
    from src import create_app, db
    from src.config import ConfiguracaoInsegura
    from src.inicializacao_banco import inicializar_postgres_vazio

    app = create_app(preparar_schema=False)
    try:
        with app.app_context():
            resultado = inicializar_postgres_vazio()
            db.session.remove()
            db.engine.dispose()
    except ConfiguracaoInsegura as exc:
        raise SystemExit(str(exc)) from exc
    print(
        "Inicialização do banco: %s revisão=%s" % (
            resultado["acao"], resultado["revisao"],
        ),
        flush=True,
    )
    return resultado


def executar_provisionamento_admin():
    """Cria o primeiro dirigente só com a flag explícita. Não grava a senha."""
    from src import create_app, db
    from src.administrador_inicial import provisionar_admin_inicial
    from src.config import ConfiguracaoInsegura

    senha = os.environ.pop("EDUCAMAIS_ADMIN_INICIAL_SENHA", None)
    if senha is None:
        senha = ""
    login = (os.environ.get("EDUCAMAIS_ADMIN_INICIAL_LOGIN") or "").strip()
    nome = (os.environ.get("EDUCAMAIS_ADMIN_INICIAL_NOME") or "").strip()
    app = create_app(preparar_schema=False)
    try:
        with app.app_context():
            resultado = provisionar_admin_inicial(login, nome, senha)
            db.session.remove()
            db.engine.dispose()
    except ConfiguracaoInsegura as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        senha = None
    if resultado["criado"]:
        print(
            "Administrador inicial criado para o login %s. "
            "Remova EDUCAMAIS_ADMIN_INICIAL_SENHA do painel do serviço."
            % resultado["login"],
            flush=True,
        )
    else:
        print(
            "Administrador inicial já existe. Nenhuma conta nova foi criada. "
            "Remova EDUCAMAIS_ADMIN_INICIAL_SENHA do painel do serviço.",
            flush=True,
        )
    return resultado


def porta_http():
    bruto = (os.environ.get("PORT") or "10000").strip()
    if not bruto.isdigit():
        raise SystemExit("PORT deve ser um inteiro.")
    return bruto


def main():
    if inicializacao_pedida():
        executar_inicializacao_explicita()
    if inicializacao_admin_pedida():
        executar_provisionamento_admin()
    else:
        os.environ.pop("EDUCAMAIS_ADMIN_INICIAL_SENHA", None)
    porta = porta_http()
    if os.name == "nt":
        print(
            "Windows não executa o Gunicorn. Simulação local com Waitress em "
            "0.0.0.0:%s. No Render o processo é: %s" % (
                porta, " ".join(comando_gunicorn("$PORT")),
            ),
            flush=True,
        )
        from waitress import serve
        import wsgi
        serve(wsgi.app, host="0.0.0.0", port=int(porta), threads=4)
        return 0
    os.execvp("gunicorn", comando_gunicorn(porta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
