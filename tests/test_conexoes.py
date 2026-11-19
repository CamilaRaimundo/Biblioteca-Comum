"""Testes das conexoes.

A montagem da URL e testada sempre; o acesso ao banco so quando o container
esta de pe, e nesse caso o teste leva a marca `integration`. Sem container, o
teste pula com a mensagem dizendo o que falta, em vez de estourar um rastro de
driver que nao ajuda ninguem.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from shared.conexoes import (
    DadosDeConexao,
    banco_respondendo,
    duckdb_em_memoria,
    motor_postgres,
    postgres_do_ambiente,
    sqlserver_do_ambiente,
    transacao,
)


class TestMontagemDeUrl:
    def test_url_do_postgres(self):
        dados = DadosDeConexao("srv", 5432, "banco", "usuario", "senha")
        assert dados.url_postgres() == "postgresql+psycopg://usuario:senha@srv:5432/banco"

    def test_senha_com_arroba_e_escapada(self):
        # Sem escapar, o "@" encerra a parte de credencial e o host vira
        # "senha", dando erro de host inexistente em vez de senha errada.
        url = DadosDeConexao("srv", 5432, "b", "u", "se@nha").url_postgres()
        assert "se%40nha" in url
        assert url.count("@") == 1

    def test_senha_com_dois_pontos_e_barra_e_escapada(self):
        url = DadosDeConexao("srv", 5432, "b", "u", "a:b/c").url_postgres()
        assert "a%3Ab%2Fc" in url

    def test_url_do_sqlserver_tem_o_driver_18(self):
        url = DadosDeConexao("srv", 1433, "b", "sa", "s").url_sqlserver()
        assert "ODBC+Driver+18+for+SQL+Server" in url

    def test_url_do_sqlserver_confia_no_certificado_do_container(self):
        assert (
            "TrustServerCertificate%3Dyes"
            in DadosDeConexao("srv", 1433, "b", "sa", "s").url_sqlserver()
        )

    def test_dados_de_conexao_sao_imutaveis(self):
        with pytest.raises(Exception):  # noqa: B017
            DadosDeConexao("a", 1, "b", "c", "d").host = "outro"  # type: ignore[misc]


class TestLeituraDoAmbiente:
    def test_padrao_do_postgres_aponta_para_o_compose(self):
        dados = postgres_do_ambiente()
        assert dados.porta == 55432  # porta fora da padrao, para nao brigar com banco local
        assert dados.banco == "bi_portfolio"

    def test_variavel_de_ambiente_tem_prioridade(self, monkeypatch):
        monkeypatch.setenv("PGHOST", "outro.servidor")
        monkeypatch.setenv("PGPORT", "6000")
        dados = postgres_do_ambiente()
        assert dados.host == "outro.servidor"
        assert dados.porta == 6000

    def test_padrao_do_sqlserver(self):
        assert sqlserver_do_ambiente().porta == 51433

    def test_sqlserver_le_do_ambiente(self, monkeypatch):
        monkeypatch.setenv("MSSQL_HOST", "mssql.local")
        assert sqlserver_do_ambiente().host == "mssql.local"


class TestDuckDb:
    def test_consulta_simples(self):
        with duckdb_em_memoria() as con:
            assert con.execute("SELECT 42").fetchone() == (42,)

    def test_fecha_sozinho_no_fim_do_bloco(self):
        with duckdb_em_memoria() as con:
            pass
        with pytest.raises(Exception):  # noqa: B017 - conexao fechada
            con.execute("SELECT 1")

    def test_cria_tabela_e_agrega(self):
        with duckdb_em_memoria() as con:
            con.execute("CREATE TABLE t (categoria TEXT, valor INT)")
            con.execute("INSERT INTO t VALUES ('a', 10), ('a', 20), ('b', 5)")
            linhas = con.execute(
                "SELECT categoria, SUM(valor) FROM t GROUP BY categoria ORDER BY categoria"
            ).fetchall()
        assert linhas == [("a", 30), ("b", 5)]

    def test_le_dataframe_do_pandas(self):
        import pandas as pd

        df = pd.DataFrame({"x": [1, 2, 3]})
        with duckdb_em_memoria() as con:
            # O DuckDB enxerga o DataFrame pelo nome da variavel local, entao
            # "df" precisa existir no escopo mesmo sem ser usado diretamente.
            con.register("df", df)
            total = con.execute("SELECT SUM(x) FROM df").fetchone()
        assert total == (6,)


class TestBancoRespondendo:
    def test_devolve_falso_para_endereco_que_nao_existe(self):
        morto = DadosDeConexao("127.0.0.1", 1, "x", "y", "z")
        assert banco_respondendo(motor_postgres(morto, segundos=1)) is False

    def test_desiste_rapido_em_vez_de_travar(self):
        """O limite de tempo existe para a suite nao ficar presa.

        Mede de verdade: se alguem tirar o connect_timeout, este teste passa a
        levar mais de vinte segundos no Windows e falha aqui.
        """
        import time

        morto = DadosDeConexao("127.0.0.1", 1, "x", "y", "z")
        inicio = time.monotonic()
        banco_respondendo(motor_postgres(morto, segundos=1))
        assert time.monotonic() - inicio < 10


@pytest.mark.integration
class TestContraPostgresReal:
    """So roda com `docker compose up -d`."""

    @pytest.fixture(scope="class")
    def motor(self):
        motor = motor_postgres()
        if not banco_respondendo(motor):
            pytest.skip("PostgreSQL fora do ar. Rode: docker compose up -d")
        return motor

    def test_responde(self, motor):
        assert banco_respondendo(motor) is True

    def test_versao_e_a_16(self, motor):
        with motor.connect() as con:
            versao = con.execute(text("SHOW server_version")).scalar_one()
        assert str(versao).startswith("16")

    def test_transacao_confirma(self, motor):
        with transacao(motor) as con:
            con.execute(text("CREATE TEMP TABLE t_ok (v INT)"))
            con.execute(text("INSERT INTO t_ok VALUES (1)"))
            assert con.execute(text("SELECT COUNT(*) FROM t_ok")).scalar_one() == 1

    def test_transacao_desfaz_quando_levanta(self, motor):
        with motor.begin() as con:
            con.execute(text("CREATE TABLE IF NOT EXISTS t_rollback (v INT)"))
            con.execute(text("DELETE FROM t_rollback"))

        with pytest.raises(RuntimeError), transacao(motor) as con:
            con.execute(text("INSERT INTO t_rollback VALUES (99)"))
            raise RuntimeError("forcando o desfazer")

        with motor.connect() as con:
            assert con.execute(text("SELECT COUNT(*) FROM t_rollback")).scalar_one() == 0

        with motor.begin() as con:
            con.execute(text("DROP TABLE t_rollback"))

    def test_acento_atravessa_a_conexao(self, motor):
        with motor.connect() as con:
            assert con.execute(text("SELECT 'negociação'")).scalar_one() == "negociação"
