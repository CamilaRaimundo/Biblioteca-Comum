"""Leitura e escrita de arquivo.

Centralizado por um motivo pratico: o Parquet so e deterministico se a gravacao
pedir isso explicitamente. Por padrao o pyarrow grava metadado que muda a cada
execucao, e dois arquivos com os mesmos dados saem com hashes diferentes. O
teste de reprodutibilidade compara hash, entao ou isso e tratado num lugar so,
ou cada projeto repete a mesma pegadinha.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd
import pyarrow as pa  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]

if TYPE_CHECKING:
    from collections.abc import Iterable

from shared.registro import obter

_log = obter("shared.arquivos")


def garantir_pasta(caminho: Path) -> Path:
    """Cria a pasta do arquivo, se ainda nao existe, e devolve o caminho."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    return caminho


def indice_e_padrao(df: pd.DataFrame) -> bool:
    """Diz se o indice pode ser descartado sem perder informacao.

    Nao basta checar ``isinstance(df.index, pd.RangeIndex)``. A partir do
    pandas 3.0, ``set_index`` sobre uma coluna em progressao aritmetica tambem
    devolve um RangeIndex: ``[10, 20, 30]`` vira ``RangeIndex(start=10,
    stop=40, step=10)``. Quer dizer que um indice que carrega dado passaria
    pela checagem ingenua e sumiria na gravacao em silencio.

    Padrao aqui e o indice que o pandas cria sozinho: comeca em zero, anda de
    um em um e nao tem nome.
    """
    indice = df.index
    if not isinstance(indice, pd.RangeIndex):
        return False
    if indice.name is not None:
        return False
    return indice.start == 0 and indice.step == 1


def gravar_parquet(df: pd.DataFrame, destino: Path, *, compressao: str = "snappy") -> Path:
    """Grava Parquet de forma reproduzivel.

    ``store_schema=False`` tira o metadado do pandas, que inclui a versao da
    biblioteca e faz o arquivo mudar de hash quando so a versao mudou.
    ``write_statistics=False`` tira as estatisticas por bloco, que dependem da
    ordem em que o escritor dividiu as linhas.

    O preco e perder o indice do pandas, entao a funcao exige indice padrao:
    quem precisa guardar o indice deve transforma-lo em coluna antes, o que
    deixa a intencao visivel no codigo em vez de escondida no arquivo.
    """
    garantir_pasta(destino)
    if not indice_e_padrao(df):
        raise ValueError(
            f"{destino.name}: o DataFrame tem indice nao padrao "
            f"(tipo {type(df.index).__name__}, nome {df.index.name!r}). "
            "Use reset_index() e traga a chave para uma coluna antes de gravar."
        )
    tabela = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(
        tabela,
        destino,
        compression=compressao,
        write_statistics=False,
        store_schema=False,
    )
    _log.info(
        "parquet gravado",
        extra={"arquivo": str(destino), "linhas": len(df), "colunas": len(df.columns)},
    )
    return destino


def ler_parquet(origem: Path) -> pd.DataFrame:
    """Le um Parquet gravado por este modulo.

    A mensagem de erro diz o que fazer em vez de so dizer que o arquivo
    sumiu: quem clona o repositorio nao tem a pasta data/raw, que fica fora
    do git, e precisa rodar a geracao antes.
    """
    if not origem.exists():
        raise FileNotFoundError(f"{origem} nao existe. Rode a etapa que gera este arquivo antes.")
    # Anotacao explicita porque o to_pandas do pyarrow nao tem stub e devolve
    # Any, o que o mypy --strict recusa repassar.
    df: pd.DataFrame = pq.read_table(origem).to_pandas()
    return df


def hash_do_arquivo(caminho: Path) -> str:
    """sha256 em pedacos, para o teste de reprodutibilidade.

    Em pedacos e nao de uma vez porque a base do MIS de Recuperação de Crédito passa de 100 MB e carregar
    tudo na memoria so para calcular hash nao faz sentido.
    """
    digest = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            digest.update(bloco)
    return digest.hexdigest()


def hash_do_dataframe(df: pd.DataFrame) -> str:
    """sha256 do conteudo, sem passar por arquivo.

    Usa ``hash_pandas_object``, que percorre valor a valor e por isso nao
    depende de como o Parquet foi escrito. Serve para comparar duas execucoes
    em memoria.
    """
    linhas = pd.util.hash_pandas_object(df, index=False).to_numpy()
    return hashlib.sha256(linhas.tobytes()).hexdigest()


def tamanho_legivel(caminho: Path) -> str:
    """Tamanho em unidade que cabe na frase do README."""
    restante = float(caminho.stat().st_size)
    for unidade in ("B", "KB", "MB", "GB"):
        if restante < 1024 or unidade == "GB":
            return f"{restante:.1f} {unidade}" if unidade != "B" else f"{int(restante)} B"
        restante /= 1024.0
    return f"{restante:.1f} GB"


def listar_csvs(pasta: Path, padrao: str = "*.csv") -> list[Path]:
    """Lista CSVs em ordem alfabetica.

    A ordenacao importa: ``glob`` devolve na ordem do sistema de arquivos, que
    muda entre Windows e Linux. Sem ``sorted``, a consolidacao do Relatório Gerencial em Excel sairia com
    as linhas em ordem diferente em cada maquina e o hash nao bateria.
    """
    return sorted(pasta.glob(padrao))


def concatenar(partes: Iterable[pd.DataFrame]) -> pd.DataFrame:
    """Empilha DataFrames e devolve indice limpo, pronto para gravar."""
    lista = [p for p in partes if not p.empty]
    if not lista:
        return pd.DataFrame()
    return pd.concat(lista, ignore_index=True)
