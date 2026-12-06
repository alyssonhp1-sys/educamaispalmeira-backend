"""Inicialização explícita de um PostgreSQL vazio.

Não é chamada por create_app. Não faz DROP, downgrade nem upgrade em banco
que já tenha tabela. Uma revisão Alembic diferente da atual também fica
como está: o operador aplica flask db upgrade depois do backup.
"""
from sqlalchemy import inspect

from src.config import ConfiguracaoInsegura
from src.migracoes import dialecto_atual, revisao_atual, revisao_head

ACAO_SCHEMA_CRIADO = "schema_criado"
ACAO_INALTERADO = "inalterado"


def tabelas_publicas():
    insp = inspect(db_engine())
    try:
        nomes = insp.get_table_names(schema="public")
    except TypeError:
        nomes = insp.get_table_names()
    return {nome for nome in nomes if nome}


def db_engine():
    from src import db
    return db.engine


def inicializar_postgres_vazio():
    """Cria o schema Alembic só quando o PostgreSQL não tem tabelas.

    Retorna a ação executada. Recusa SQLite e qualquer banco que já tenha
    conteúdo, sem alterar tabelas nem a revisão.
    """
    if dialecto_atual() != "postgresql":
        raise ConfiguracaoInsegura(
            "A inicialização de banco vazio só aceita PostgreSQL. "
            "O SQLite local não é alterado."
        )
    tabelas = tabelas_publicas()
    if not tabelas:
        from flask_migrate import upgrade
        upgrade()
        return {"acao": ACAO_SCHEMA_CRIADO, "revisao": revisao_atual()}
    if "alembic_version" not in tabelas:
        raise ConfiguracaoInsegura(
            "O PostgreSQL já tem tabelas e não tem alembic_version. "
            "Nenhuma tabela foi apagada e nenhuma migration foi aplicada."
        )
    atual = revisao_atual()
    head = revisao_head()
    if atual == head:
        return {"acao": ACAO_INALTERADO, "revisao": atual}
    raise ConfiguracaoInsegura(
        "O banco já está na revisão Alembic %s; o código espera %s. "
        "A inicialização não atualiza banco existente. "
        "Após backup, execute: flask db upgrade."
        % (atual, head)
    )
