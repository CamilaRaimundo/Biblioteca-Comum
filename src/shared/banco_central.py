"""Cliente do SGS, o sistema de series temporais do Banco Central.

Dois projetos usam: o MIS de Recuperação de Crédito ancora a carteira simulada de cobranca na
inadimplencia real, e o Analytics Engineering deflaciona receita pelo IPCA. Por isso o cliente
mora aqui e nao dentro de um deles.

A API e aberta e nao pede autenticacao. O endereco segue o padrao

    https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados

com ``formato``, ``dataInicial`` e ``dataFinal`` como parametros, as datas em
dd/MM/aaaa.

Tres cuidados que a API exige e que nao sao obvios:

1. **Ela devolve numero como texto**, com ponto decimal. Converter na mao e
   necessario, e e onde mora o erro silencioso de somar string.
2. **Ela limita o intervalo** em dez anos por chamada em algumas series. Pedir
   mais devolve erro 500 com corpo em HTML, nao JSON.
3. **Serie sem dado no periodo devolve corpo vazio**, nao lista vazia. Tentar
   fazer json() num corpo vazio levanta excecao que nao diz o que houve.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd
import requests

from shared.registro import obter

if TYPE_CHECKING:
    from collections.abc import Sequence

_log = obter("shared.banco_central")

URL_BASE = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"

SEGUNDOS_DE_ESPERA = 15
TENTATIVAS = 3
ESPERA_ENTRE_TENTATIVAS = 2.0


@dataclass(frozen=True)
class Serie:
    """Uma serie do SGS, com o que e preciso para cita-la."""

    codigo: int
    nome: str
    unidade: str
    periodicidade: str = "mensal"

    @property
    def url(self) -> str:
        return URL_BASE.format(codigo=self.codigo)


# Series usadas no portfolio. O codigo e o nome vieram do portal de dados
# abertos do Banco Central, conferidos em 16/10/2026.
INADIMPLENCIA_PF = Serie(21084, "Inadimplencia da carteira de credito, pessoas fisicas", "%")
INADIMPLENCIA_PF_NAO_CONSIGNADO = Serie(21114, "Inadimplencia, credito pessoal nao consignado", "%")
INADIMPLENCIA_PF_CARTAO_ROTATIVO = Serie(21127, "Inadimplencia, cartao de credito rotativo", "%")
INADIMPLENCIA_PF_VEICULOS = Serie(21129, "Inadimplencia, aquisicao de veiculos", "%")
IPCA = Serie(433, "IPCA, variacao mensal", "%")

SERIES_DO_PORTFOLIO: tuple[Serie, ...] = (
    INADIMPLENCIA_PF,
    INADIMPLENCIA_PF_NAO_CONSIGNADO,
    INADIMPLENCIA_PF_CARTAO_ROTATIVO,
    INADIMPLENCIA_PF_VEICULOS,
    IPCA,
)


class ErroDoBancoCentral(RuntimeError):
    """Falha ao consultar a API, com a causa no texto."""


def _converter(linhas: Sequence[dict[str, Any]], serie: Serie) -> pd.DataFrame:
    """Converte a resposta em DataFrame com tipo certo.

    A API devolve ``{"data": "01/01/2025", "valor": "3.89"}``. O valor vem
    como texto com ponto decimal, independente da localidade.
    """
    if not linhas:
        return pd.DataFrame(
            {"data": pd.Series(dtype="datetime64[ns]"), "valor": pd.Series(dtype="float64")}
        )

    df = pd.DataFrame(linhas)
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")

    invalidos = int(df["valor"].isna().sum())
    if invalidos:
        _log.warning(
            "valores que nao converteram",
            extra={"serie": serie.codigo, "quantidade": invalidos},
        )

    df["codigo_serie"] = serie.codigo
    df["nome_serie"] = serie.nome
    return df[["data", "valor", "codigo_serie", "nome_serie"]]


def buscar(
    serie: Serie,
    inicio: date | None = None,
    fim: date | None = None,
    *,
    sessao: requests.Session | None = None,
) -> pd.DataFrame:
    """Busca uma serie no SGS.

    Sem ``inicio`` e ``fim``, traz a serie inteira. Levanta
    ``ErroDoBancoCentral`` com a causa quando nao da.
    """
    parametros: dict[str, str] = {"formato": "json"}
    if inicio:
        parametros["dataInicial"] = inicio.strftime("%d/%m/%Y")
    if fim:
        parametros["dataFinal"] = fim.strftime("%d/%m/%Y")

    cliente = sessao or requests.Session()
    ultima_falha: Exception | None = None

    for tentativa in range(1, TENTATIVAS + 1):
        try:
            resposta = cliente.get(serie.url, params=parametros, timeout=SEGUNDOS_DE_ESPERA)
            resposta.raise_for_status()

            # Corpo vazio significa serie sem dado no periodo. Fazer json()
            # aqui levantaria erro que nao diz o que houve.
            if not resposta.text.strip():
                _log.warning("serie sem dado no periodo", extra={"serie": serie.codigo})
                return _converter([], serie)

            try:
                linhas = resposta.json()
            except json.JSONDecodeError as erro:
                # Em erro, a API devolve HTML. O trecho ajuda a diagnosticar.
                raise ErroDoBancoCentral(
                    f"serie {serie.codigo} devolveu resposta que nao e JSON. "
                    f"Inicio do corpo: {resposta.text[:200]!r}"
                ) from erro

            _log.info(
                "serie obtida",
                extra={"serie": serie.codigo, "linhas": len(linhas)},
            )
            return _converter(linhas, serie)

        except requests.RequestException as erro:
            ultima_falha = erro
            if tentativa < TENTATIVAS:
                espera = ESPERA_ENTRE_TENTATIVAS * tentativa
                _log.warning(
                    "falha na consulta, tentando de novo",
                    extra={"serie": serie.codigo, "tentativa": tentativa, "espera": espera},
                )
                time.sleep(espera)

    raise ErroDoBancoCentral(
        f"serie {serie.codigo} falhou apos {TENTATIVAS} tentativas: {ultima_falha}"
    ) from ultima_falha


def buscar_varias(
    series: Sequence[Serie],
    inicio: date | None = None,
    fim: date | None = None,
) -> pd.DataFrame:
    """Busca varias series e empilha num DataFrame so."""
    sessao = requests.Session()
    partes = [buscar(serie, inicio, fim, sessao=sessao) for serie in series]
    return pd.concat(partes, ignore_index=True)


def salvar_cache(df: pd.DataFrame, destino: Path) -> Path:
    """Guarda a resposta em disco.

    O cache nao e so otimizacao: ele e o que permite reproduzir o numero
    publicado no README. A serie do Banco Central e revisada, entao a mesma
    consulta feita daqui a seis meses pode devolver valor diferente para o
    mesmo mes.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(destino, index=False)
    _log.info("cache gravado", extra={"arquivo": str(destino), "linhas": len(df)})
    return destino


def ler_cache(origem: Path) -> pd.DataFrame | None:
    """Le o cache, ou devolve None quando ele nao existe."""
    if not origem.exists():
        return None
    return pd.read_parquet(origem)


def buscar_com_cache(
    serie: Serie,
    cache: Path,
    inicio: date | None = None,
    fim: date | None = None,
    *,
    forcar: bool = False,
) -> pd.DataFrame:
    """Usa o cache quando existe; busca e grava quando nao.

    ``forcar=True`` ignora o cache. Util para atualizar o dado de propósito,
    sabendo que o numero do README pode mudar.
    """
    if not forcar:
        guardado = ler_cache(cache)
        if guardado is not None:
            _log.info("usando cache", extra={"arquivo": str(cache)})
            return guardado

    df = buscar(serie, inicio, fim)
    salvar_cache(df, cache)
    return df
