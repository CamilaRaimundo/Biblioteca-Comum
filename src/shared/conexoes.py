"""Conexoes de banco.

Tres bancos aparecem no portfolio porque sao os tres que as vagas citam:
PostgreSQL e SQL Server nos anuncios, e DuckDB porque roda em arquivo e deixa
o teste de SQL rapido sem precisar de container.

Nenhuma senha mora aqui. Tudo vem de variavel de ambiente, com um padrao de
desenvolvimento que so funciona contra o ``docker-compose.yml`` deste
repositorio. Se um dia esse padrao vazar, ele abre um container local vazio.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text

if TYPE_CHECKING:
    from collections.abc import Iterator

    import duckdb
    from sqlalchemy import Engine
    from sqlalchemy.engine import Connection


@dataclass(frozen=True)
class DadosDeConexao:
    """Endereco de um banco, montado a partir do ambiente."""

    host: str
    porta: int
    banco: str
    usuario: str
    senha: str

    def url_postgres(self) -> str:
        # quote_plus na senha porque "@" e ":" dentro dela quebram a URL de um
        # jeito que da erro de host inexistente, e nao de senha errada.
        return (
            f"postgresql+psycopg://{self.usuario}:{quote_plus(self.senha)}"
            f"@{self.host}:{self.porta}/{self.banco}"
        )

    def url_sqlserver(self) -> str:
        # TrustServerCertificate porque o container usa certificado
        # autoassinado. Em producao isso seria um erro; aqui o banco so existe
        # na maquina de quem roda o teste.
        parametros = quote_plus(
            "DRIVER={ODBC Driver 18 for SQL Server};"
            f"SERVER={self.host},{self.porta};"
            f"DATABASE={self.banco};"
            f"UID={self.usuario};PWD={self.senha};"
            "TrustServerCertificate=yes;Encrypt=yes"
        )
        return f"mssql+pyodbc:///?odbc_connect={parametros}"


def postgres_do_ambiente() -> DadosDeConexao:
    """Le PGHOST, PGPORT, PGDATABASE, PGUSER e PGPASSWORD.

    Os nomes sao os mesmos que o ``psql`` usa, entao quem ja tem essas
    variaveis exportadas nao precisa configurar nada.
    """
    return DadosDeConexao(
        host=os.getenv("PGHOST", "localhost"),
        porta=int(os.getenv("PGPORT", "55432")),
        banco=os.getenv("PGDATABASE", "bi_portfolio"),
        usuario=os.getenv("PGUSER", "bi"),
        senha=os.getenv("PGPASSWORD", "bi_local_dev"),
    )


def sqlserver_do_ambiente() -> DadosDeConexao:
    """Le MSSQL_HOST, MSSQL_PORT, MSSQL_DATABASE, MSSQL_USER e MSSQL_PASSWORD."""
    return DadosDeConexao(
        host=os.getenv("MSSQL_HOST", "localhost"),
        porta=int(os.getenv("MSSQL_PORT", "51433")),
        banco=os.getenv("MSSQL_DATABASE", "master"),
        usuario=os.getenv("MSSQL_USER", "sa"),
        senha=os.getenv("MSSQL_PASSWORD", "Bi_Local_Dev_2026!"),
    )


SEGUNDOS_PARA_DESISTIR = 5
"""Tempo maximo esperando o banco responder.

Sem limite, uma tentativa contra endereco que nao responde fica presa ate o
sistema operacional desistir sozinho, o que no Windows passa de vinte
segundos. Em pipeline isso vira trava sem explicacao; em teste, vira suite que
nunca termina.
"""


def motor_postgres(
    dados: DadosDeConexao | None = None, *, segundos: int = SEGUNDOS_PARA_DESISTIR
) -> Engine:
    """Engine do PostgreSQL.

    ``pool_pre_ping`` custa uma ida ao banco por conexao reaproveitada e evita
    o erro de conexao morta quando o container foi reiniciado entre um teste e
    outro, que e uma falha chata de diagnosticar.
    """
    dados = dados or postgres_do_ambiente()
    return create_engine(
        dados.url_postgres(),
        pool_pre_ping=True,
        future=True,
        connect_args={"connect_timeout": segundos},
    )


def motor_sqlserver(
    dados: DadosDeConexao | None = None, *, segundos: int = SEGUNDOS_PARA_DESISTIR
) -> Engine:
    dados = dados or sqlserver_do_ambiente()
    return create_engine(
        dados.url_sqlserver(),
        pool_pre_ping=True,
        future=True,
        connect_args={"timeout": segundos},
    )


def banco_respondendo(motor: Engine) -> bool:
    """Diz se da para consultar o banco agora.

    Usada pelos testes de integracao para pular com mensagem clara em vez de
    estourar um rastro de pilha de driver, que nao ajuda ninguem a entender que
    a unica coisa faltando era ``docker compose up -d``.
    """
    try:
        with motor.connect() as conexao:
            conexao.execute(text("SELECT 1"))
    except Exception:
        return False
    return True


@contextmanager
def duckdb_em_memoria() -> Iterator[duckdb.DuckDBPyConnection]:
    """Banco descartavel para teste de SQL.

    Fecha sozinho no fim do bloco. Nao serve para tudo: o DuckDB nao tem a
    mesma sintaxe do PostgreSQL em alguns pontos, e por isso as consultas do SQL Analítico
    tambem rodam no PostgreSQL real nos testes de integracao.
    """
    import duckdb

    conexao = duckdb.connect(":memory:")
    try:
        yield conexao
    finally:
        conexao.close()


@contextmanager
def transacao(motor: Engine) -> Iterator[Connection]:
    """Bloco transacional: confirma no fim, desfaz se levantar excecao."""
    with motor.begin() as conexao:
        yield conexao
