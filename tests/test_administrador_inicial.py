"""Administrador inicial. Não usa os bancos PostgreSQL já existentes."""
import os
import secrets
import socket
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine.url import make_url

from src.config import ConfiguracaoInsegura
from tests.support import apontar_banco_teste, preparar_ambiente_teste

BANCOS_PROTEGIDOS = frozenset({
    "educamais",
    "educamais_pg_test",
    "educamais_migracao_test",
    "educamais_restore_test",
    "educamais_e5_descartavel",
    "postgres",
    "template0",
    "template1",
})
PORTA_ISOLADA = 55441
BINARIO = Path(r"C:\Program Files\PostgreSQL\18\bin")


def _senha_de_ensaio():
    return "Aa1!" + secrets.token_urlsafe(12)


def _initdb():
    caminho = BINARIO / "initdb.exe"
    return caminho if caminho.is_file() else None


class AdministradorInicialSqliteTest(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.copy()
        from src.config import Config
        self._uri_anterior = Config.SQLALCHEMY_DATABASE_URI
        self.senha = _senha_de_ensaio()
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        preparar_ambiente_teste(demo=False)
        os.environ["EDUCAMAIS_ENV"] = "development"
        os.environ["EDUCAMAIS_DEMO"] = "0"
        apontar_banco_teste("sqlite:///" + Path(self.tmp.name).resolve().as_posix())

    def tearDown(self):
        from src import db
        try:
            db.engine.dispose()
        except RuntimeError:
            pass
        os.environ.clear()
        os.environ.update(self._env)
        preparar_ambiente_teste(demo=True)
        from src.config import Config
        Config.SQLALCHEMY_DATABASE_URI = self._uri_anterior
        try:
            os.unlink(self.tmp.name)
        except OSError:
            pass

    def test_sqlite_nao_cria_conta_nem_revela_senha(self):
        from src import create_app, db
        from src.administrador_inicial import criar_administrador_inicial

        app = create_app(preparar_schema=False)
        with app.app_context():
            with self.assertRaises(ConfiguracaoInsegura) as ctx:
                criar_administrador_inicial(
                    "sec.ficticia", "Secretaria Ficticia", self.senha,
                )
            self.assertNotIn(self.senha, str(ctx.exception))
            self.assertIn("PostgreSQL", str(ctx.exception))
            self.assertEqual(inspect(db.engine).get_table_names(), [])
            db.session.remove()
            db.engine.dispose()

    def test_comando_nao_tem_opcao_de_senha(self):
        from src import create_app

        app = create_app(preparar_schema=False)
        comando = app.cli.commands["educamais"].commands["criar-administrador-inicial"]
        nomes = {parametro.name for parametro in comando.params}
        self.assertNotIn("senha", nomes)
        self.assertNotIn("password", nomes)

    def test_confirmacao_divergente_nao_devolve_valor(self):
        from src.administrador_inicial import confirmar_senha

        with self.assertRaises(ConfiguracaoInsegura) as ctx:
            confirmar_senha(lambda _rotulo: self.senha if _rotulo.startswith("Senha") else "outra")
        self.assertNotIn(self.senha, str(ctx.exception))

    def test_provisionamento_retira_senha_do_ambiente(self):
        from scripts.iniciar_web import executar_provisionamento_admin

        os.environ["EDUCAMAIS_ADMIN_INICIAL_SENHA"] = self.senha
        os.environ["EDUCAMAIS_ADMIN_INICIAL_LOGIN"] = "sec.ficticia"
        os.environ["EDUCAMAIS_ADMIN_INICIAL_NOME"] = "Secretaria Ficticia"
        with self.assertRaises(SystemExit) as ctx:
            executar_provisionamento_admin()
        self.assertNotIn(self.senha, str(ctx.exception))
        self.assertIsNone(os.environ.get("EDUCAMAIS_ADMIN_INICIAL_SENHA"))

    def test_sem_flag_o_helper_nao_pede_provisionamento(self):
        from scripts.iniciar_web import inicializacao_admin_pedida

        os.environ["EDUCAMAIS_PROVISIONAR_ADMIN_INICIAL"] = "0"
        self.assertFalse(inicializacao_admin_pedida())


@unittest.skipUnless(_initdb(), "initdb do PostgreSQL não está disponível")
class AdministradorInicialPostgresIsoladoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._env = os.environ.copy()
        from src.config import Config
        cls._uri_anterior = Config.SQLALCHEMY_DATABASE_URI
        cls.raiz = Path(tempfile.mkdtemp(prefix="educamais-admin-e5-"))
        cls.dados = cls.raiz / "dados"
        cls.senha_cluster = _senha_de_ensaio()
        cls.arquivo_senha = cls.raiz / "senha-cluster.txt"
        cls.arquivo_senha.write_text(cls.senha_cluster, encoding="utf-8")
        cls.nome = "educamais_admin_e5_" + uuid.uuid4().hex[:8]
        if cls.nome in BANCOS_PROTEGIDOS:
            raise RuntimeError("Nome de banco descartável recusado.")
        cls._iniciar_cluster()
        preparar_ambiente_teste(demo=False)
        os.environ["EDUCAMAIS_ENV"] = "development"
        os.environ["EDUCAMAIS_DEMO"] = "0"
        for nome in (
            "EDUCAMAIS_DATABASE_URL",
            "DATABASE_URL",
            "EDUCAMAIS_TEST_DATABASE_URI",
            "EDUCAMAIS_MIGRACAO_TEST_DATABASE_URI",
            "EDUCAMAIS_INIT_TEST_DATABASE_URI",
            "EDUCAMAIS_RESTORE_TEST_DATABASE_URI",
        ):
            os.environ.pop(nome, None)
        cls.uri = (
            "postgresql+psycopg://educamais_e5:%s@127.0.0.1:%s/%s"
            % (cls.senha_cluster, PORTA_ISOLADA, cls.nome)
        )
        url = make_url(cls.uri)
        if url.port != PORTA_ISOLADA or url.database in BANCOS_PROTEGIDOS:
            raise RuntimeError("Destino PostgreSQL recusado.")
        try:
            apontar_banco_teste(cls.uri)
            from src import create_app, db
            from src.inicializacao_banco import inicializar_postgres_vazio
            from src.migracoes import REVISION_HEAD

            app = create_app(preparar_schema=False)
            with app.app_context():
                if db.engine.url.port != PORTA_ISOLADA:
                    raise RuntimeError("A aplicação não apontou para o cluster isolado.")
                criado = inicializar_postgres_vazio()
                if criado["revisao"] != REVISION_HEAD:
                    raise RuntimeError("Revisão inesperada.")
                db.session.remove()
                db.engine.dispose()
        except Exception:
            cls._parar()
            raise

    @classmethod
    def tearDownClass(cls):
        cls._parar()
        try:
            cls.arquivo_senha.unlink()
        except OSError:
            pass
        os.environ.clear()
        os.environ.update(cls._env)
        preparar_ambiente_teste(demo=True)
        from src.config import Config
        Config.SQLALCHEMY_DATABASE_URI = cls._uri_anterior

    @classmethod
    def _iniciar_cluster(cls):
        with socket.socket() as sonda:
            if sonda.connect_ex(("127.0.0.1", PORTA_ISOLADA)) == 0:
                raise RuntimeError("A porta isolada já está em uso.")
        subprocess.run(
            [
                str(_initdb()), "-D", str(cls.dados), "-U", "educamais_e5",
                "-E", "UTF8", "--locale=C", "--pwfile", str(cls.arquivo_senha),
                "-A", "scram-sha-256",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )
        conf = cls.dados / "postgresql.conf"
        with conf.open("a", encoding="utf-8") as arquivo:
            arquivo.write("\nlisten_addresses = '127.0.0.1'\nport = %s\n" % PORTA_ISOLADA)
        subprocess.run(
            [
                str(BINARIO / "pg_ctl.exe"), "-D", str(cls.dados),
                "-l", str(cls.raiz / "postgres.log"),
                "-o", "-p %s" % PORTA_ISOLADA, "start",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=90,
        )
        ambiente = os.environ.copy()
        ambiente["PGPASSWORD"] = cls.senha_cluster
        subprocess.run(
            [
                str(BINARIO / "psql.exe"), "-h", "127.0.0.1", "-p", str(PORTA_ISOLADA),
                "-U", "educamais_e5", "-d", "postgres", "-v", "ON_ERROR_STOP=1",
                "-c", "CREATE DATABASE %s;" % cls.nome,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=ambiente,
            timeout=30,
        )

    @classmethod
    def _parar(cls):
        if not cls.dados.exists():
            return
        subprocess.run(
            [str(BINARIO / "pg_ctl.exe"), "-D", str(cls.dados), "stop", "-m", "fast"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )

    def test_cria_recusa_duplicata_e_autoriza_com_auditoria(self):
        from src import create_app, db
        from src.administrador_inicial import (
            criar_administrador_inicial,
            provisionar_admin_inicial,
        )
        from src.migracoes import REVISION_BASELINE, REVISION_HEAD
        from src.models import AuditLog, Usuario
        from src.passwords import verificar_senha

        senha = _senha_de_ensaio()
        app = create_app(preparar_schema=False)
        with app.app_context():
            if db.engine.url.port != PORTA_ISOLADA:
                self.fail("Destino fora do cluster isolado.")
            criado = criar_administrador_inicial(
                "sec.ficticia.e5", "Secretaria Ficticia", senha,
            )
            self.assertTrue(criado["criado"])
            usuario = Usuario.query.filter_by(login="sec.ficticia.e5").one()
            self.assertEqual(usuario.papel, "dirigente")
            self.assertFalse(usuario.primeiro_acesso)
            self.assertNotEqual(usuario.senha_hash, senha)
            self.assertTrue(verificar_senha(usuario.senha_hash, senha))
            log = AuditLog.query.filter_by(entidade="Usuario", entidade_id=usuario.id).one()
            bruto = str(log.dados_novos)
            self.assertNotIn(senha, bruto)
            self.assertNotIn(usuario.senha_hash, bruto)

            with self.assertRaises(ConfiguracaoInsegura) as duplicado:
                criar_administrador_inicial(
                    "sec.outra.e5", "Outra Secretaria", _senha_de_ensaio(),
                )
            self.assertNotIn(senha, str(duplicado.exception))
            self.assertEqual(
                Usuario.query.filter(Usuario.papel.in_(("dirigente", "secretaria"))).count(),
                1,
            )

            repetido = provisionar_admin_inicial(
                "sec.outra.e5", "Outra Secretaria", _senha_de_ensaio(),
            )
            self.assertFalse(repetido["criado"])
            self.assertEqual(repetido["login"], "sec.ficticia.e5")

            with self.assertRaises(ConfiguracaoInsegura):
                criar_administrador_inicial(
                    "sec.extra.e5",
                    "Extra Ficticia",
                    _senha_de_ensaio(),
                    autorizar_adicional=True,
                    motivo="curto",
                )
            adicional_senha = _senha_de_ensaio()
            extra = criar_administrador_inicial(
                "sec.extra.e5",
                "Extra Ficticia",
                adicional_senha,
                autorizar_adicional=True,
                motivo="ensaio isolado de autorizacao adicional",
            )
            self.assertTrue(extra["criado"])
            trilha = AuditLog.query.filter_by(
                entidade="Usuario", entidade_id=extra["id"],
            ).one()
            self.assertTrue(trilha.dados_novos["autorizacao_adicional"])
            self.assertIn("ensaio isolado", trilha.dados_novos["motivo"])
            self.assertNotIn(adicional_senha, str(trilha.dados_novos))

            db.session.execute(
                text("UPDATE alembic_version SET version_num = :rev"),
                {"rev": REVISION_BASELINE},
            )
            db.session.commit()
            with self.assertRaises(ConfiguracaoInsegura):
                criar_administrador_inicial(
                    "sec.atrasada.e5", "Atrasada Ficticia", _senha_de_ensaio(),
                    autorizar_adicional=True,
                    motivo="nao deve criar com schema antigo",
                )
            revisao = db.session.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
            self.assertEqual(revisao, REVISION_BASELINE)
            self.assertIsNone(Usuario.query.filter_by(login="sec.atrasada.e5").first())
            db.session.execute(
                text("UPDATE alembic_version SET version_num = :rev"),
                {"rev": REVISION_HEAD},
            )
            db.session.commit()
            db.session.remove()
            db.engine.dispose()
