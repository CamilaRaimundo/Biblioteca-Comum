"""Qualidade de dados.

A parte dificil de um pipeline nao e transformar: e saber o que foi descartado
e por que. Um filtro silencioso devolve menos linhas, o total continua
plausivel, e ninguem percebe por semanas.

Entao aqui a validacao nunca so derruba linha. Ela devolve as duas metades, o
que passou e o que foi rejeitado com o motivo escrito, e o pipeline grava as
duas. Assim o numero de linhas sempre fecha: entrada = aprovadas + rejeitadas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pandas as pd

if TYPE_CHECKING:
    import pandera.pandas as pa

from shared.registro import obter

_log = obter("shared.qualidade")


@dataclass(frozen=True)
class ResultadoDaValidacao:
    """O que sobrou e o que caiu, com motivo.

    ``rejeitados`` tem as colunas originais mais ``motivo_rejeicao``, para dar
    para abrir o arquivo e ler o que houve sem precisar reproduzir a execucao.
    """

    aprovados: pd.DataFrame
    rejeitados: pd.DataFrame
    nome: str = "sem_nome"
    detalhes: dict[str, int] = field(default_factory=dict)

    @property
    def total_entrada(self) -> int:
        return len(self.aprovados) + len(self.rejeitados)

    @property
    def taxa_de_rejeicao(self) -> float:
        """Fracao rejeitada. Entrada vazia devolve 0.0, e nao divisao por zero."""
        if self.total_entrada == 0:
            return 0.0
        return len(self.rejeitados) / self.total_entrada

    def resumir(self) -> str:
        return (
            f"{self.nome}: {len(self.aprovados)} aprovadas, "
            f"{len(self.rejeitados)} rejeitadas "
            f"({self.taxa_de_rejeicao:.2%} de {self.total_entrada})"
        )


def validar_separando(
    df: pd.DataFrame,
    esquema: pa.DataFrameSchema,
    *,
    nome: str = "sem_nome",
) -> ResultadoDaValidacao:
    """Aplica o esquema e separa aprovados de rejeitados, sem perder linha.

    O ``lazy=True`` e o que faz o pandera juntar todas as falhas antes de
    levantar, em vez de parar na primeira. Sem ele, uma base com cinco tipos de
    problema precisaria de cinco rodadas para ser entendida.
    """
    import pandera.errors as pa_erros

    if df.empty:
        vazio = df.copy()
        vazio["motivo_rejeicao"] = pd.Series(dtype="string")
        return ResultadoDaValidacao(df.copy(), vazio, nome)

    try:
        aprovados = esquema.validate(df, lazy=True)
    except pa_erros.SchemaErrors as erros:
        falhas = erros.failure_cases
        # "index" vem nulo em erro de esquema que nao e de linha (coluna que
        # falta, por exemplo). Esses nao da para atribuir a uma linha.
        indices_ruins = falhas["index"].dropna().astype(int).unique()

        motivos: dict[int, list[str]] = {}
        for _, falha in falhas.dropna(subset=["index"]).iterrows():
            indice = int(falha["index"])
            motivos.setdefault(indice, []).append(f"{falha['column']}: {falha['check']}")

        mascara_ruim = df.index.isin(indices_ruins)
        rejeitados = df[mascara_ruim].copy()
        rejeitados["motivo_rejeicao"] = [
            "; ".join(motivos.get(int(i), ["desconhecido"])) for i in rejeitados.index
        ]

        contagem: dict[str, int] = falhas.groupby("check").size().astype(int).to_dict()
        resultado = ResultadoDaValidacao(
            aprovados=df[~mascara_ruim].copy(),
            rejeitados=rejeitados,
            nome=nome,
            detalhes=contagem,
        )
        _log.warning(resultado.resumir(), extra={"detalhes": contagem})
        return resultado

    vazio = df.iloc[0:0].copy()
    vazio["motivo_rejeicao"] = pd.Series(dtype="string")
    return ResultadoDaValidacao(aprovados, vazio, nome)


def conferir_sem_perda(
    antes: pd.DataFrame | int,
    resultado: ResultadoDaValidacao,
) -> None:
    """Garante que nada sumiu no caminho.

    Parece obvio, mas e justamente o que um ``merge`` mal feito quebra sem
    avisar. Chamar isto depois de cada etapa custa quase nada e pega o erro na
    hora em que ele acontece, nao tres etapas depois.
    """
    total = antes if isinstance(antes, int) else len(antes)
    if total != resultado.total_entrada:
        raise ValueError(
            f"{resultado.nome}: entraram {total} linhas mas aprovadas + "
            f"rejeitadas somam {resultado.total_entrada}. "
            "Alguma etapa descartou linha em silencio."
        )


def perfil_das_colunas(df: pd.DataFrame) -> pd.DataFrame:
    """Retrato rapido de uma tabela: tipo, nulos, distintos e exemplo.

    Serve para o relatorio de qualidade e para a primeira olhada numa base
    nova, antes de decidir qualquer regra.
    """
    linhas: list[dict[str, Any]] = []
    for coluna in df.columns:
        serie = df[coluna]
        nao_nulos = serie.dropna()
        linhas.append(
            {
                "coluna": coluna,
                "tipo": str(serie.dtype),
                "nulos": int(serie.isna().sum()),
                "pct_nulos": round(float(serie.isna().mean()) * 100, 2),
                "distintos": int(serie.nunique(dropna=True)),
                "exemplo": nao_nulos.iloc[0] if len(nao_nulos) else None,
            }
        )
    return pd.DataFrame(linhas)
