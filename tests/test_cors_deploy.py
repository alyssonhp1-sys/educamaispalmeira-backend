"""CORS de publicação. Desligado por padrão; nunca usa origem '*'."""
import os
import tempfile
import unittest
from pathlib import Path

from src.config import ConfiguracaoInsegura
from tests.support import apontar_banco_teste, preparar_ambiente_teste


class CorsDeployTest(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.copy()
        from src.config import Config
        self._old_uri = Config.SQLALCHEMY_DATABASE_URI
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        self._db_path = tmp.name
        preparar_ambiente_teste(demo=True)
        apontar_banco_teste("sqlite:///" + Path(self._db_path).resolve().as_posix())

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        preparar_ambiente_teste(demo=True)
        from src.config import Config
        Config.SQLALCHEMY_DATABASE_URI = self._old_uri
        try:
            os.unlink(self._db_path)
        except OSError:
            pass

    def _app_com_origem(self, origem="https://educamais.vercel.app"):
        os.environ["EDUCAMAIS_CORS_ORIGINS"] = origem
        from src import create_app
        app = create_app()
        app.testing = True
        return app

    def test_01_sem_configuracao_nao_emite_cors(self):
        from src import create_app
        app = create_app()
        resp = app.test_client().get(
            "/health", headers={"Origin": "https://educamais.vercel.app"},
        )
        self.assertIsNone(resp.headers.get("Access-Control-Allow-Origin"))

    def test_02_origem_autorizada_recebe_credencial(self):
        app = self._app_com_origem()
        resp = app.test_client().get(
            "/health", headers={"Origin": "https://educamais.vercel.app"},
        )
        self.assertEqual(
            resp.headers.get("Access-Control-Allow-Origin"),
            "https://educamais.vercel.app",
        )
        self.assertEqual(resp.headers.get("Access-Control-Allow-Credentials"), "true")
        self.assertNotEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
        self.assertIn("Content-Disposition", resp.headers.get("Access-Control-Expose-Headers"))

    def test_03_origem_estranha_continua_fechada(self):
        app = self._app_com_origem()
        resp = app.test_client().get(
            "/health", headers={"Origin": "https://evil.example"},
        )
        self.assertIsNone(resp.headers.get("Access-Control-Allow-Origin"))

    def test_04_preflight_libera_csrf(self):
        app = self._app_com_origem()
        resp = app.test_client().open(
            "/api/auth/login",
            method="OPTIONS",
            headers={
                "Origin": "https://educamais.vercel.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-csrf-token",
            },
        )
        self.assertEqual(resp.status_code, 204)
        self.assertIn("X-CSRF-Token", resp.headers.get("Access-Control-Allow-Headers"))
        self.assertEqual(resp.headers.get("Access-Control-Allow-Credentials"), "true")
        self.assertNotEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")

    def test_05_curinga_e_recusado(self):
        os.environ["EDUCAMAIS_CORS_ORIGINS"] = "*"
        with self.assertRaises(ConfiguracaoInsegura):
            from src.config import validar_origens_cors
            validar_origens_cors("production")

    def test_06_producao_recusa_origem_http(self):
        os.environ["EDUCAMAIS_CORS_ORIGINS"] = "http://localhost:5173"
        with self.assertRaises(ConfiguracaoInsegura):
            from src.config import validar_origens_cors
            validar_origens_cors("production")

    def test_07_producao_com_https_usa_samesite_none(self):
        from flask import Flask
        from src.config import aplicar_configuracao_runtime
        os.environ["EDUCAMAIS_ENV"] = "production"
        os.environ["EDUCAMAIS_SECRET_KEY"] = "chave-producao-de-teste-nao-reutilizar"
        os.environ["EDUCAMAIS_DATABASE_URI"] = "postgresql+psycopg://u:p@127.0.0.1/educamais"
        os.environ["EDUCAMAIS_CORS_ORIGINS"] = "https://educamais.vercel.app/"
        app = Flask("cors-prod")
        aplicar_configuracao_runtime(app)
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "None")
        self.assertEqual(app.config["REMEMBER_COOKIE_SAMESITE"], "None")
        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        self.assertEqual(
            app.config["EDUCAMAIS_CORS_ORIGINS"],
            frozenset({"https://educamais.vercel.app"}),
        )

    def test_08_producao_sem_cors_permanece_lax(self):
        from flask import Flask
        from src.config import aplicar_configuracao_runtime
        os.environ["EDUCAMAIS_ENV"] = "production"
        os.environ["EDUCAMAIS_SECRET_KEY"] = "chave-producao-de-teste-nao-reutilizar"
        os.environ["EDUCAMAIS_DATABASE_URI"] = "postgresql+psycopg://u:p@127.0.0.1/educamais"
        os.environ.pop("EDUCAMAIS_CORS_ORIGINS", None)
        app = Flask("cors-prod-lax")
        aplicar_configuracao_runtime(app)
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")
