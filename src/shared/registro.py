"""Configuracao de log.

Pipeline de dados que usa ``print`` vira um problema no dia em que ele roda
sozinho: nao da para saber de que etapa veio a linha, nem filtrar por
gravidade, nem mandar para arquivo sem mexer no codigo. Entao nada de print
fora de CLI.

A saida sai em duas formas. No terminal, texto curto, porque e uma pessoa
lendo. Em arquivo ou quando a variavel ``LOG_JSON`` esta ligada, uma linha JSON
por evento, que e o formato que qualquer coletor consegue indexar depois.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import UTC, datetime
from typing import Any

_JA_CONFIGURADO = False


class FormatoJson(logging.Formatter):
    """Serializa o evento em uma linha JSON.

    Os campos extras passados em ``logger.info("...", extra={"linhas": 10})``
    entram no mesmo objeto, o que permite consultar depois por valor e nao por
    pedaco de texto.
    """

    # Atributos que o logging ja coloca em todo registro. Tudo que nao esta
    # nesta lista veio do "extra" de quem chamou, e e isso que interessa.
    _PADRAO = frozenset(
        [
            "args",
            "asctime",
            "created",
            "exc_info",
            "exc_text",
            "filename",
            "funcName",
            "levelname",
            "levelno",
            "lineno",
            "module",
            "msecs",
            "message",
            "msg",
            "name",
            "pathname",
            "process",
            "processName",
            "relativeCreated",
            "stack_info",
            "thread",
            "threadName",
            "taskName",
        ]
    )

    def format(self, record: logging.LogRecord) -> str:
        evento: dict[str, Any] = {
            "momento": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "nivel": record.levelname,
            "origem": record.name,
            "mensagem": record.getMessage(),
        }
        for chave, valor in record.__dict__.items():
            if chave not in self._PADRAO and not chave.startswith("_"):
                evento[chave] = valor
        if record.exc_info:
            evento["excecao"] = self.formatException(record.exc_info)
        return json.dumps(evento, ensure_ascii=False, default=str)


def configurar(
    nivel: str | int = "INFO",
    *,
    json_saida: bool | None = None,
    forcar: bool = False,
) -> None:
    """Prepara o logging do processo. Chamar uma vez, no ponto de entrada.

    ``json_saida=None`` deixa a variavel de ambiente ``LOG_JSON`` decidir, o que
    permite trocar o formato na hora de rodar sem editar codigo.
    """
    global _JA_CONFIGURADO
    if _JA_CONFIGURADO and not forcar:
        return

    if json_saida is None:
        json_saida = os.getenv("LOG_JSON", "").lower() in {"1", "true", "sim"}

    raiz = logging.getLogger()
    for antigo in list(raiz.handlers):
        raiz.removeHandler(antigo)

    # stderr e nao stdout: assim o log nao se mistura com a saida de dados
    # quando alguem redireciona o comando para um arquivo.
    saida = logging.StreamHandler(sys.stderr)
    if json_saida:
        saida.setFormatter(FormatoJson())
    else:
        saida.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-7s %(name)-28s %(message)s",
                datefmt="%H:%M:%S",
            )
        )
    # Toda linha escrita durante uma execução de pipeline leva o id dela.
    from shared.execucao import FiltroDeExecucao

    saida.addFilter(FiltroDeExecucao())
    raiz.addHandler(saida)
    raiz.setLevel(nivel)

    # Estas duas falam demais em nivel INFO e abafam o que interessa.
    logging.getLogger("faker").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    _JA_CONFIGURADO = True


def obter(nome: str) -> logging.Logger:
    """Logger nomeado pelo modulo que chama, no padrao ``mis_credito.pipeline.silver``."""
    return logging.getLogger(nome)
