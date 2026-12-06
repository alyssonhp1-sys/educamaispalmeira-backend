"""Primeiro administrador municipal. Não é endpoint e não cria conta sozinho.

O comando manual pede a senha sem eco. No Render gratuito não há shell nem
job avulso, então o mesmo núcleo pode rodar uma vez no arranque quando
EDUCAMAIS_PROVISIONAR_ADMIN_INICIAL=1. A senha vem do ambiente do serviço,
é retirada da memória do processo antes do servidor escutar e nunca entra
em argumento, log, auditoria ou mensagem de erro.
"""
import re
import secrets

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from src.config import ConfiguracaoInsegura
from src.migracoes import dialecto_atual, exigir_schema_migrado
from src.passwords import SENHA_DEMO_ADMIN, SENHA_MINIMA, hash_senha, senha_atende_minimo

PAPEIS_ADMINISTRATIVOS = ("dirigente", "secretaria")
PAPEL_INICIAL = "dirigente"
LOGIN_RE = re.compile(r"^[A-Za-z0-9._-]{3,50}$")
MOTIVO_MINIMO = 10
LOCK_ID = 581105251


def administrador_ativo():
    """Conta municipal que já consegue autenticar. Sem hash, não está ativa."""
    from src.models import Usuario

    return (
        Usuario.query.filter(Usuario.papel.in_(PAPEIS_ADMINISTRATIVOS))
        .filter(Usuario.senha_hash.isnot(None))
        .filter(Usuario.senha_hash != "")
        .order_by(Usuario.id)
        .first()
    )


def confirmar_senha(leitor):
    """Lê a senha duas vezes. A mensagem de erro não devolve os valores."""
    senha = leitor("Senha do administrador: ")
    confirmacao = leitor("Confirme a senha: ")
    if not _iguais(senha or "", confirmacao or ""):
        raise ConfiguracaoInsegura("A confirmação da senha não confere.")
    return senha


def criar_administrador_inicial(
    login,
    nome,
    senha,
    autorizar_adicional=False,
    motivo=None,
    ao_existir="recusar",
):
    """Cria o dirigente inicial em PostgreSQL na revisão Alembic atual.

    ao_existir='ignorar' é o arranque do Render: não cria outra conta e não
    falha se a primeira já existir. O comando manual recusa, salvo autorização
    explícita com motivo, que fica na auditoria sem a senha.
    """
    _exigir_postgres_na_revisao_atual()
    from src import db
    try:
        if dialecto_atual() == "postgresql":
            db.session.execute(
                text("SELECT pg_advisory_xact_lock(:chave)"),
                {"chave": LOCK_ID},
            )
        return _criar_na_transacao(
            login, nome, senha, autorizar_adicional, motivo, ao_existir,
        )
    except ConfiguracaoInsegura:
        db.session.rollback()
        raise


def _criar_na_transacao(login, nome, senha, autorizar_adicional, motivo, ao_existir):
    existente = administrador_ativo()
    if existente is not None and not autorizar_adicional:
        if ao_existir == "ignorar":
            from src import db
            resultado = {"criado": False, "login": existente.login, "id": existente.id}
            db.session.rollback()
            return resultado
        raise ConfiguracaoInsegura(
            "Já existe uma conta administrativa ativa. "
            "Nenhuma conta nova foi criada."
        )
    motivo_limpo = None
    if existente is not None and autorizar_adicional:
        motivo_limpo = (motivo or "").strip()
        if len(motivo_limpo) < MOTIVO_MINIMO:
            raise ConfiguracaoInsegura(
                "A autorização adicional exige um motivo com pelo menos %s caracteres."
                % MOTIVO_MINIMO
            )
    login_limpo = _validar_login(login)
    nome_limpo = _validar_nome(nome)
    _validar_senha(senha, login_limpo)
    return _persistir(login_limpo, nome_limpo, senha, motivo_limpo)


def provisionar_admin_inicial(login, nome, senha):
    """Arranque: cria só se não houver administrador ativo."""
    return criar_administrador_inicial(
        login, nome, senha, autorizar_adicional=False, ao_existir="ignorar",
    )


def _exigir_postgres_na_revisao_atual():
    if dialecto_atual() != "postgresql":
        raise ConfiguracaoInsegura(
            "O administrador inicial só pode ser criado em PostgreSQL já migrado. "
            "O SQLite local não é alterado."
        )
    exigir_schema_migrado()


def _persistir(login, nome, senha, motivo):
    from src import db
    from src.auditoria import auditar_usuario_criado, sanitizar_dados
    from src.models import Usuario

    usuario = Usuario(
        login=login,
        nome=nome,
        papel=PAPEL_INICIAL,
        senha_hash=hash_senha(senha),
        primeiro_acesso=False,
    )
    db.session.add(usuario)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ConfiguracaoInsegura(
            "O login informado já está em uso. Nenhuma senha foi armazenada em texto."
        )
    log = auditar_usuario_criado(usuario)
    if motivo:
        dados = dict(log.dados_novos or {})
        dados["autorizacao_adicional"] = True
        dados["motivo"] = motivo
        log.dados_novos = sanitizar_dados(dados)
    db.session.commit()
    return {"criado": True, "login": usuario.login, "id": usuario.id}


def _validar_login(login):
    limpo = (login or "").strip()
    if not LOGIN_RE.match(limpo):
        raise ConfiguracaoInsegura(
            "O login do administrador deve ter de 3 a 50 caracteres "
            "e usar apenas letras, números, ponto, hífen ou sublinhado."
        )
    return limpo


def _validar_nome(nome):
    limpo = (nome or "").strip()
    if len(limpo) < 2 or len(limpo) > 150:
        raise ConfiguracaoInsegura(
            "O nome do administrador deve ter entre 2 e 150 caracteres."
        )
    return limpo


def _validar_senha(senha, login):
    if not isinstance(senha, str) or not senha_atende_minimo(senha):
        raise ConfiguracaoInsegura(
            "A senha não atende o mínimo de %s caracteres." % SENHA_MINIMA
        )
    if senha == SENHA_DEMO_ADMIN:
        raise ConfiguracaoInsegura("A senha de demonstração não pode ser usada.")
    if senha.casefold() == (login or "").casefold():
        raise ConfiguracaoInsegura("A senha não pode repetir o login.")


def _iguais(esquerda, direita):
    try:
        return secrets.compare_digest(esquerda, direita)
    except (TypeError, ValueError):
        return False
