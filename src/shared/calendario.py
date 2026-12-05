"""Tabela calendario.

Todo modelo estrela precisa de uma. Sem ela, a inteligencia de tempo do Power
BI nao funciona direito: o DAX precisa de uma tabela de datas continua, sem
buraco, marcada como tabela de datas, para calcular acumulado no ano e mesmo
periodo do ano anterior.

Dia util aqui conta feriado nacional. Feriado estadual e municipal fica de
fora de proposito, porque a base simula uma operacao com sites em cidades
diferentes e nao faria sentido marcar como nao util um dia que so parou em uma
delas.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

# Feriados nacionais fixos: dia e mes.
_FIXOS = {
    (1, 1): "Confraternizacao Universal",
    (4, 21): "Tiradentes",
    (5, 1): "Dia do Trabalho",
    (9, 7): "Independencia",
    (10, 12): "Nossa Senhora Aparecida",
    (11, 2): "Finados",
    (11, 15): "Proclamacao da Republica",
    (11, 20): "Consciencia Negra",
    (12, 25): "Natal",
}
# A Consciencia Negra virou feriado nacional pela Lei 14.759/2023, valendo de
# 2024 em diante. Antes disso era feriado so em parte dos estados, entao
# marcar o ano importa para quem simula serie historica longa.
_PRIMEIRO_ANO_CONSCIENCIA_NEGRA = 2024


def _pascoa(ano: int) -> date:
    """Domingo de Pascoa pelo algoritmo de Meeus para o calendario gregoriano.

    Carnaval e Corpus Christi se contam a partir dele, e sao os dois feriados
    que mais pesam numa operacao de cobranca: a semana de carnaval derruba o
    volume de contato e, sem marcar isso, a comparacao mes a mes acusa uma
    queda que e so calendario.
    """
    a = ano % 19
    b, c = divmod(ano, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


def feriados_nacionais(ano: int) -> dict[date, str]:
    """Feriados nacionais do ano, fixos e moveis."""
    resultado: dict[date, str] = {}
    for (mes, dia), nome in _FIXOS.items():
        if (mes, dia) == (11, 20) and ano < _PRIMEIRO_ANO_CONSCIENCIA_NEGRA:
            continue
        resultado[date(ano, mes, dia)] = nome

    pascoa = _pascoa(ano)
    resultado[pascoa - pd.Timedelta(days=48).to_pytimedelta()] = "Carnaval (segunda)"
    resultado[pascoa - pd.Timedelta(days=47).to_pytimedelta()] = "Carnaval (terca)"
    resultado[pascoa - pd.Timedelta(days=2).to_pytimedelta()] = "Sexta-feira Santa"
    resultado[pascoa + pd.Timedelta(days=60).to_pytimedelta()] = "Corpus Christi"
    return resultado


def montar(inicio: date, fim: date) -> pd.DataFrame:
    """Calendario diario de ``inicio`` a ``fim``, inclusive nas duas pontas.

    Colunas pensadas para o que o painel precisa filtrar e agrupar, e nada
    alem disso. ``ano_mes`` vem como texto AAAA-MM porque ordena certo em
    qualquer ferramenta sem precisar de coluna de ordenacao separada.
    """
    if inicio > fim:
        raise ValueError(f"inicio ({inicio}) depois do fim ({fim})")

    datas = pd.date_range(inicio, fim, freq="D")
    feriados: dict[date, str] = {}
    for ano in range(inicio.year, fim.year + 1):
        feriados.update(feriados_nacionais(ano))

    df = pd.DataFrame({"data": datas})
    df["ano"] = df["data"].dt.year
    df["mes"] = df["data"].dt.month
    df["dia"] = df["data"].dt.day
    df["ano_mes"] = df["data"].dt.strftime("%Y-%m")
    df["trimestre"] = df["data"].dt.quarter
    df["semana_do_ano"] = df["data"].dt.isocalendar().week.astype(int)
    df["dia_da_semana"] = df["data"].dt.day_of_week  # 0 = segunda
    df["nome_do_dia"] = df["dia_da_semana"].map(
        {0: "Segunda", 1: "Terca", 2: "Quarta", 3: "Quinta", 4: "Sexta", 5: "Sabado", 6: "Domingo"}
    )
    df["nome_do_mes"] = df["mes"].map(
        {
            1: "Janeiro",
            2: "Fevereiro",
            3: "Marco",
            4: "Abril",
            5: "Maio",
            6: "Junho",
            7: "Julho",
            8: "Agosto",
            9: "Setembro",
            10: "Outubro",
            11: "Novembro",
            12: "Dezembro",
        }
    )
    df["fim_de_semana"] = df["dia_da_semana"] >= 5
    chaves = df["data"].dt.date
    df["feriado"] = chaves.map(lambda d: d in feriados)
    df["nome_do_feriado"] = chaves.map(lambda d: feriados.get(d, ""))
    df["dia_util"] = ~(df["fim_de_semana"] | df["feriado"])

    # Numero do dia util dentro do mes. E assim que a area de cobranca fala:
    # "a concentracao de pagamento acontece do 5o dia util em diante".
    df["dia_util_do_mes"] = (
        df.groupby(df["data"].dt.to_period("M"))["dia_util"].cumsum().where(df["dia_util"], 0)
    ).astype(int)

    return df
