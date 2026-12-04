"""Cliente da Torre de Controle para os robôs.

Copie este arquivo para a pasta da automação. Ele só usa a biblioteca padrão do Python:
não é preciso instalar nada.

Configuração, por variáveis de ambiente:
    TORRE_API_KEY  chave da automação, gerada no painel (obrigatória para registrar)
    TORRE_URL      endereço da Torre (padrão: http://127.0.0.1:8000)

Uso:
    from torre_client import TorreRun

    with TorreRun(automation_id=3) as execucao:
        execucao.etapa = "consultando o CA SDM"
        fazer_o_trabalho()

Regra de ouro: o monitor nunca derruba o monitorado. Se a Torre estiver fora do ar,
o robô segue trabalhando e só registra um aviso no próprio log.
"""

import json
import logging
import os
import traceback
import urllib.request
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self

logger = logging.getLogger("torre_client")

DEFAULT_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT = 5.0
MAX_ERROR_LENGTH = 2000

# Quem envia as requisições: (url, cabeçalhos, corpo, tempo limite) -> corpo da resposta.
# Nos testes, é trocado por um falso, como o relógio do DashboardService.
Sender = Callable[[str, dict[str, str], bytes | None, float], bytes]

# A Torre fica na mesma máquina: o proxy da rede corporativa não pode se meter no caminho.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _urllib_send(url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> bytes:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with _OPENER.open(request, timeout=timeout) as response:
        data: bytes = response.read()
    return data


def describe_error(exc: BaseException, tb: TracebackType | None, etapa: str | None = None) -> str:
    """Tipo do erro e onde aconteceu. Sem o texto da exceção: ele pode conter dados de clientes."""
    descricao = type(exc).__name__
    frames = traceback.extract_tb(tb) if tb is not None else []
    if frames:
        ultimo = frames[-1]
        descricao += f" em {os.path.basename(ultimo.filename)}:{ultimo.lineno} ({ultimo.name})"
    if etapa:
        descricao += f" · etapa: {etapa}"
    return descricao[:MAX_ERROR_LENGTH]


class TorreClient:
    """Fala com a API da Torre. Nunca levanta exceção: em caso de problema, só registra no log."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        send: Sender = _urllib_send,
    ) -> None:
        self._api_key = api_key if api_key is not None else os.environ.get("TORRE_API_KEY", "")
        self._base_url = (base_url or os.environ.get("TORRE_URL") or DEFAULT_URL).rstrip("/")
        self._timeout = timeout
        self._send = send

    @property
    def enabled(self) -> bool:
        return bool(self._api_key)

    def start(self, automation_id: int) -> int | None:
        """Avisa que a execução começou. Devolve o id da execução, ou None se não deu."""
        body = self._post(f"/automations/{automation_id}/runs")
        run_id = body.get("id") if body else None
        return run_id if isinstance(run_id, int) else None

    def finish(self, run_id: int) -> None:
        self._post(f"/runs/{run_id}/finish")

    def fail(self, run_id: int, error_message: str) -> None:
        mensagem = error_message[:MAX_ERROR_LENGTH] or "Erro sem descrição"
        self._post(f"/runs/{run_id}/fail", {"error_message": mensagem})

    def _post(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        headers = {"X-API-Key": self._api_key, "Accept": "application/json"}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        try:
            raw = self._send(self._base_url + path, headers, body, self._timeout)
            parsed = json.loads(raw) if raw else None
        except Exception as exc:  # proposital: a Torre nunca pode derrubar o robô
            # A chave nunca vai para o log: só o caminho e o motivo.
            logger.warning("Torre indisponível (%s): %s", path, exc)
            return None
        return parsed if isinstance(parsed, dict) else None


class TorreRun:
    """Registra uma execução na Torre: começo, fim com sucesso ou falha."""

    def __init__(self, automation_id: int, client: TorreClient | None = None) -> None:
        self.automation_id = automation_id
        self.client = client or TorreClient()
        self.run_id: int | None = None
        # O robô pode dizer em que etapa está. Vai junto na mensagem de erro, se houver.
        self.etapa: str | None = None

    def __enter__(self) -> Self:
        if not self.client.enabled:
            logger.warning("TORRE_API_KEY não configurada: esta execução não será registrada.")
            return self
        self.run_id = self.client.start(self.automation_id)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        # Retorna None (e não True): o erro do robô continua acontecendo, nunca é engolido.
        if self.run_id is None:
            return
        # sys.exit(0) também é um fim normal, apesar de vir como exceção.
        if exc is None or (isinstance(exc, SystemExit) and exc.code in (0, None)):
            self.client.finish(self.run_id)
        else:
            self.client.fail(self.run_id, describe_error(exc, tb, self.etapa))
