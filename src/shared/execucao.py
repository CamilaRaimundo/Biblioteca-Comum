"""Observabilidade de cada execução de pipeline ou de modelo.

Serviço tem requisição para medir; pipeline tem execução. O que se quer saber
de uma execução é o mesmo em todos os projetos:

* ela rodou? quando foi o último sucesso? (o alerta mais útil de dados é o de
  "não rodou", porque pipeline parado não dá erro nenhum);
* quanto tempo levou;
* quantas linhas entraram, saíram e foram rejeitadas, e por qual motivo.

Uso:

    with execucao("mis_credito", "executar", pasta_metricas) as ex:
        ex.contar("lidas", 1200)
        ex.rejeitar("data_invalida", 3)

Durante o bloco, toda linha de log ganha o campo ``execucao`` com o id da
rodada, para juntar no coletor tudo o que a mesma execução escreveu. Ao sair,
as métricas são gravadas no formato de texto do Prometheus, que o textfile
collector do node_exporter (ou o Alloy) lê da pasta. O carimbo de sucesso fica
num arquivo separado: uma falha depois não apaga a data do último sucesso.
"""

from __future__ import annotations

import functools
import logging
import os
import re
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path

from prometheus_client import CollectorRegistry, Gauge, write_to_textfile

_log = logging.getLogger("shared.execucao")
_atual: ContextVar[str | None] = ContextVar("execucao_atual", default=None)
_objeto_atual: ContextVar[Execucao | None] = ContextVar("execucao_objeto", default=None)

# Nome de projeto, etapa e motivo viram rótulo de métrica e nome de arquivo.
# Lista fechada de caracteres: nada de barra, ponto ou espaço vindo de fora.
NOME_VALIDO = re.compile(r"^[a-z0-9_]{1,40}$")


class NomeInvalido(ValueError):
    """Rótulo fora do padrão permitido."""


def _conferir(nome: str) -> str:
    if not NOME_VALIDO.match(nome):
        raise NomeInvalido(f"use só minúscula, dígito e sublinhado: {nome!r}")
    return nome


def _normalizar(motivo: str) -> str:
    """Motivo de rejeição vem do dado (nome de coluna, regra). Em vez de
    derrubar o pipeline por um caractere, vira rótulo seguro."""
    limpo = re.sub(r"[^a-z0-9_]+", "_", motivo.lower()).strip("_")[:40]
    return limpo or "sem_motivo"


class FiltroDeExecucao(logging.Filter):
    """Coloca o id da execução em andamento em todo registro de log."""

    def filter(self, record: logging.LogRecord) -> bool:
        atual = _atual.get()
        if atual is not None:
            record.execucao = atual
        return True


@dataclass
class Execucao:
    projeto: str
    etapa: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    linhas: dict[str, int] = field(default_factory=dict)
    rejeitadas: dict[str, int] = field(default_factory=dict)

    def contar(self, tipo: str, quantidade: int) -> None:
        if quantidade < 0:
            raise ValueError("quantidade não pode ser negativa")
        chave = _conferir(tipo)
        self.linhas[chave] = self.linhas.get(chave, 0) + quantidade

    def rejeitar(self, motivo: str, quantidade: int) -> None:
        if quantidade < 0:
            raise ValueError("quantidade não pode ser negativa")
        chave = _normalizar(motivo)
        self.rejeitadas[chave] = self.rejeitadas.get(chave, 0) + quantidade


def _gravar(
    destino: Path,
    execucao: Execucao,
    duracao: float,
    sucesso: bool,
    agora: float,
) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    rotulos = {"projeto": execucao.projeto, "etapa": execucao.etapa}

    registro = CollectorRegistry()
    Gauge(
        "pipeline_execucao_duracao_segundos",
        "Duração da última execução.",
        list(rotulos),
        registry=registro,
    ).labels(**rotulos).set(duracao)
    Gauge(
        "pipeline_ultima_execucao_timestamp_segundos",
        "Fim da última execução, com ou sem sucesso.",
        [*rotulos, "status"],
        registry=registro,
    ).labels(**rotulos, status="sucesso" if sucesso else "falha").set(agora)
    linhas = Gauge(
        "pipeline_linhas",
        "Linhas por tipo na última execução.",
        [*rotulos, "tipo"],
        registry=registro,
    )
    for tipo, quantidade in execucao.linhas.items():
        linhas.labels(**rotulos, tipo=tipo).set(quantidade)
    rejeitadas = Gauge(
        "pipeline_linhas_rejeitadas",
        "Linhas rejeitadas por motivo na última execução.",
        [*rotulos, "motivo"],
        registry=registro,
    )
    for motivo, quantidade in execucao.rejeitadas.items():
        rejeitadas.labels(**rotulos, motivo=motivo).set(quantidade)
    base = f"{execucao.projeto}_{execucao.etapa}"
    write_to_textfile(str(destino / f"{base}.prom"), registro)

    if sucesso:
        marco = CollectorRegistry()
        Gauge(
            "pipeline_ultimo_sucesso_timestamp_segundos",
            "Fim do último sucesso. O alerta de 'não rodou' compara com time().",
            list(rotulos),
            registry=marco,
        ).labels(**rotulos).set(agora)
        write_to_textfile(str(destino / f"{base}_sucesso.prom"), marco)


@contextmanager
def execucao(
    projeto: str,
    etapa: str,
    pasta_metricas: Path | None = None,
    relogio: Callable[[], float] = time.time,
) -> Iterator[Execucao]:
    atual = Execucao(_conferir(projeto), _conferir(etapa))
    token = _atual.set(atual.id)
    token_objeto = _objeto_atual.set(atual)
    inicio = time.perf_counter()
    _log.info("execução iniciada", extra={"projeto": projeto, "etapa": etapa})
    sucesso = False
    try:
        yield atual
        sucesso = True
    finally:
        duracao = time.perf_counter() - inicio
        _log.log(
            logging.INFO if sucesso else logging.ERROR,
            "execução concluída" if sucesso else "execução falhou",
            extra={
                "projeto": projeto,
                "etapa": etapa,
                "duracao_s": round(duracao, 3),
                "linhas": dict(atual.linhas),
                "rejeitadas": dict(atual.rejeitadas),
            },
        )
        if pasta_metricas is not None:
            _gravar(pasta_metricas, atual, duracao, sucesso, relogio())
        _objeto_atual.reset(token_objeto)
        _atual.reset(token)


class SemExecucao(RuntimeError):
    """`atual()` chamado fora de uma execução."""


def atual() -> Execucao:
    """A execução em andamento, para o comando registrar as contagens."""
    corrente = _objeto_atual.get()
    if corrente is None:
        raise SemExecucao("nenhuma execução em andamento")
    return corrente


def pasta_de_metricas() -> Path:
    """Pasta lida pelo textfile collector. Vem do ambiente (12-Factor)."""
    return Path(os.environ.get("PIPELINE_METRICAS_DIR", "metricas"))


def medir(projeto: str, etapa: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Decorador para comando de linha de comando: a função inteira vira uma execução.

    `functools.wraps` mantém a assinatura original, que é o que o Typer lê para
    montar as opções do comando.
    """
    _conferir(projeto)
    _conferir(etapa)

    def decorador(funcao: Callable[..., None]) -> Callable[..., None]:
        @functools.wraps(funcao)
        def envolvida(*args: object, **kwargs: object) -> None:
            with execucao(projeto, etapa, pasta_de_metricas()):
                funcao(*args, **kwargs)

        return envolvida

    return decorador
