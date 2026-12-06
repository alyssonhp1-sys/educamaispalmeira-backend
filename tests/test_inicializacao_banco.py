"""Inicialização de PostgreSQL vazio. Não toca nos bancos já em uso."""
import os
import tempfile
import unittest
import uuid
from pathlib import Path

from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.engine.url import make_url

from src.config import ConfiguracaoInsegura
from src.migracoes import REVISION_BASELINE, REVISION_HEAD
from tests.support import apontar_banco_teste, preparar_ambiente_teste

BANCOS_PROTEGIDOS = frozenset({
    "educamais",
    "educamais_pg_test",
    "educamais_migracao_test",
    "educamais_restore_test",
    "postgres",
    "template0",
    "template1",
})
PREFIXO_DESCARTAVEL = "educamais_render_vazio_"


def _nome_descartavel():
    nome = PREFIXO_DESCARTAVEL + uuid.uuid4().hex[:12]
    if nome in BANCOS_PROTEGIDOS or not nome.startswith(PREFIXO_DESCARTAVEL):
        raise RuntimeError("Nome de banco descartável recusado.")
    return nome


def _uri_teste():
    from src.config import resolver_uri_teste_postgresql
    return resolver_uri_teste_postgresql()


def _uri_exclusiva():
    return (os.environ.get("EDUCAMAIS_INIT_TEST_DATABASE_URI") or "").strip() or None


class InicializacaoLocalTest(unittest.TestCase):
    def test_comando_gunicorn_escuta_em_todas_as_interfaces(self):
        from scripts.iniciar_web import comando_gunicorn
        comando = comando_gunicorn("10000")
        self.assertEqual(comando[0], "gunicorn")
        self.assertIn("wsgi:app", comando)
        self.assertIn("--bind", comando)
        self.assertIn("0.0.0.0:10000", comando)
        self.assertNotIn("127.0.0.1:10000", comando)

    def test_sqlite_e_recusado_sem_criar_tabela(self):
        from sqlalchemy import inspect
        from src import create_app, db
        from src.inicializacao_banco import inicializar_postgres_vazio

        self._env = os.environ.copy()
        from src.config import Config
        uri_anterior = Config.SQLALCHEMY_DATABASE_URI
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        self._db_path = tmp.name
        try:
            preparar_ambiente_teste(demo=False)
            os.environ["EDUCAMAIS_ENV"] = "development"
            apontar_banco_teste("sqlite:///" + Path(self._db_path).resolve().as_posix())
            app = create_app(preparar_schema=False)
            with app.app_context():
                with self.assertRaises(ConfiguracaoInsegura) as ctx:
                    inicializar_postgres_vazio()
                self.assertIn("PostgreSQL", str(ctx.exception))
                self.assertEqual(inspect(db.engine).get_table_names(), [])
                db.session.remove()
                db.engine.dispose()
        finally:
            os.environ.clear()
            os.environ.update(self._env)
            preparar_ambiente_teste(demo=True)
            from src.config import Config
            Config.SQLALCHEMY_DATABASE_URI = uri_anterior
            try:
                os.unlink(self._db_path)
            except OSError:
                pass

    @patch("src.inicializacao_banco.dialecto_atual", return_value="postgresql")
    @patch("src.inicializacao_banco.tabelas_publicas", return_value=set())
    @patch("src.inicializacao_banco.revisao_atual", return_value="head-teste")
    @patch("flask_migrate.upgrade")
    def test_banco_sem_tabelas_aplica_o_schema_uma_vez(self, upgrade, _revisao, _tabelas, _dialeto):
        from src.inicializacao_banco import ACAO_SCHEMA_CRIADO, inicializar_postgres_vazio
        resultado = inicializar_postgres_vazio()
        upgrade.assert_called_once_with()
        self.assertEqual(resultado["acao"], ACAO_SCHEMA_CRIADO)

    @patch("src.inicializacao_banco.dialecto_atual", return_value="postgresql")
    @patch("src.inicializacao_banco.tabelas_publicas", return_value={"alembic_version", "usuario"})
    @patch("src.inicializacao_banco.revisao_head", return_value="head-teste")
    @patch("src.inicializacao_banco.revisao_atual", return_value="head-teste")
    @patch("flask_migrate.upgrade")
    def test_banco_na_revisao_atual_nao_migra(self, upgrade, _atual, _head, _tabelas, _dialeto):
        from src.inicializacao_banco import ACAO_INALTERADO, inicializar_postgres_vazio
        resultado = inicializar_postgres_vazio()
        upgrade.assert_not_called()
        self.assertEqual(resultado["acao"], ACAO_INALTERADO)
        self.assertEqual(resultado["revisao"], "head-teste")

    @patch("src.inicializacao_banco.dialecto_atual", return_value="postgresql")
    @patch("src.inicializacao_banco.tabelas_publicas", return_value={"alembic_version", "aluno"})
    @patch("src.inicializacao_banco.revisao_head", return_value="head-teste")
    @patch("src.inicializacao_banco.revisao_atual", return_value="revisao-antiga")
    @patch("flask_migrate.upgrade")
    def test_revisao_antiga_nao_e_atualizada(self, upgrade, _atual, _head, _tabelas, _dialeto):
        from src.inicializacao_banco import inicializar_postgres_vazio
        with self.assertRaises(ConfiguracaoInsegura) as ctx:
            inicializar_postgres_vazio()
        upgrade.assert_not_called()
        self.assertIn("revisao-antiga", str(ctx.exception))

    @patch("src.inicializacao_banco.dialecto_atual", return_value="postgresql")
    @patch("src.inicializacao_banco.tabelas_publicas", return_value={"aluno"})
    @patch("flask_migrate.upgrade")
    def test_tabelas_sem_alembic_nao_sao_apagadas(self, upgrade, _tabelas, _dialeto):
        from src.inicializacao_banco import inicializar_postgres_vazio
        with self.assertRaises(ConfiguracaoInsegura) as ctx:
            inicializar_postgres_vazio()
        upgrade.assert_not_called()
        self.assertIn("alembic_version", str(ctx.exception))


@unittest.skipUnless(
    _uri_teste() or _uri_exclusiva(),
    "nenhum PostgreSQL de teste disponível",
)
class InicializacaoPostgresVazioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        exclusiva = _uri_exclusiva()
        if exclusiva:
            url = make_url(exclusiva)
            if url.database in BANCOS_PROTEGIDOS:
                raise RuntimeError("A URI exclusiva aponta para um banco protegido.")
            cls.nome = url.database
            cls.uri = exclusiva
            cls.admin = None
            return
        cls.nome = _nome_descartavel()
        cls.admin = _engine_catalogo()
        try:
            with cls.admin.connect() as conn:
                conn.execute(text("CREATE DATABASE %s" % cls.nome))
        except Exception as exc:
            cls.admin.dispose()
            if "permissão" in str(exc).lower() or "permission" in str(exc).lower():
                raise unittest.SkipTest(
                    "O papel de teste não pode criar banco. "
                    "Use EDUCAMAIS_INIT_TEST_DATABASE_URI em um cluster descartável."
                ) from exc
            raise
        base = make_url(_uri_teste())
        cls.uri = base.set(database=cls.nome).render_as_string(hide_password=False)

    @classmethod
    def tearDownClass(cls):
        from src import db
        db.session.remove()
        db.engine.dispose()
        if cls.admin is not None:
            _descartar(cls.admin, cls.nome)
            cls.admin.dispose()

    def setUp(self):
        self._env = os.environ.copy()
        from src.config import Config
        self._old_uri = Config.SQLALCHEMY_DATABASE_URI
        preparar_ambiente_teste(demo=False)
        os.environ["EDUCAMAIS_ENV"] = "development"
        os.environ["EDUCAMAIS_DEMO"] = "0"
        apontar_banco_teste(self.uri)

    def tearDown(self):
        from src import db
        db.session.remove()
        db.engine.dispose()
        os.environ.clear()
        os.environ.update(self._env)
        preparar_ambiente_teste(demo=True)
        from src.config import Config
        Config.SQLALCHEMY_DATABASE_URI = self._old_uri

    def test_vazio_cria_schema_e_banco_com_dados_permanece(self):
        from src import create_app, db
        from src.inicializacao_banco import (
            ACAO_INALTERADO,
            ACAO_SCHEMA_CRIADO,
            inicializar_postgres_vazio,
            tabelas_publicas,
        )
        from src.models import Usuario
        from src.passwords import hash_senha

        app = create_app(preparar_schema=False)
        with app.app_context():
            db.session.execute(text("CREATE TABLE legado_manual (id integer)"))
            db.session.commit()
            with self.assertRaises(ConfiguracaoInsegura) as ocupado:
                inicializar_postgres_vazio()
            self.assertIn("alembic_version", str(ocupado.exception))
            self.assertIn("legado_manual", tabelas_publicas())
            self.assertNotIn("usuario", tabelas_publicas())
            db.session.execute(text("DROP TABLE legado_manual"))
            db.session.commit()

            criado = inicializar_postgres_vazio()
            self.assertEqual(criado["acao"], ACAO_SCHEMA_CRIADO)
            self.assertEqual(criado["revisao"], REVISION_HEAD)
            db.session.add(Usuario(
                login="op-init",
                nome="Operador de teste",
                senha_hash=hash_senha("senha-temporaria-teste"),
                papel="dirigente",
                primeiro_acesso=False,
            ))
            db.session.commit()
            repetido = inicializar_postgres_vazio()
            self.assertEqual(repetido["acao"], ACAO_INALTERADO)
            self.assertEqual(Usuario.query.filter_by(login="op-init").count(), 1)

            db.session.execute(
                text("UPDATE alembic_version SET version_num = :rev"),
                {"rev": REVISION_BASELINE},
            )
            db.session.commit()
            with self.assertRaises(ConfiguracaoInsegura) as atrasado:
                inicializar_postgres_vazio()
            self.assertIn(REVISION_BASELINE, str(atrasado.exception))
            revisao = db.session.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
            self.assertEqual(revisao, REVISION_BASELINE)
            self.assertEqual(Usuario.query.filter_by(login="op-init").count(), 1)
            db.session.remove()
            db.engine.dispose()


def _engine_catalogo():
    base = make_url(_uri_teste())
    ultimo = None
    for nome in ("postgres", base.database):
        uri = base.set(database=nome).render_as_string(hide_password=False)
        engine = create_engine(uri, isolation_level="AUTOCOMMIT")
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return engine
        except Exception as exc:
            ultimo = exc
            engine.dispose()
    raise unittest.SkipTest("Catálogo PostgreSQL indisponível: %s" % type(ultimo).__name__)


def _descartar(admin, nome):
    if nome in BANCOS_PROTEGIDOS or not nome.startswith(PREFIXO_DESCARTAVEL):
        raise RuntimeError("Recusa ao descartar banco protegido.")
    with admin.connect() as conn:
        conn.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :nome AND pid <> pg_backend_pid()"
            ),
            {"nome": nome},
        )
        conn.execute(text("DROP DATABASE IF EXISTS %s" % nome))
