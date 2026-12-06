"""Vocabulário controlado compartilhado (status, grupos de resultado, etc.).

Centralizar aqui evita strings soltas e divergência entre módulos.
"""

from __future__ import annotations

from enum import Enum


class UrlSource(str, Enum):
    """Origem da URL catalogada para um município."""

    HEURISTIC = "heuristic"
    SEARCH = "search"
    MANUAL = "manual"
    UNKNOWN = "unknown"


class CheckStatus(str, Enum):
    """Resultado da última verificação HTTP de uma URL (sem navegador)."""

    OK = "ok"
    DNS_ERROR = "dns_error"
    TIMEOUT = "timeout"
    SSL_ERROR = "ssl_error"
    HTTP_ERROR = "http_error"
    CONNECTION_ERROR = "connection_error"
    REDIRECT_ERROR = "redirect_error"
    NOT_A_SITE = "not_a_site"
    NEVER_CHECKED = "never_checked"
    UNKNOWN = "unknown"


class CandidateStatus(str, Enum):
    """Ciclo de vida de uma URL candidata (eixo separado do score e da validação).

    candidate  -> gerada por heuristica/busca, ainda não verificada
    discovered -> idem, mas já registrada com procedência
    validated  -> passou pela validação HTTP com sinais positivos
    selected   -> escolhida automaticamente como melhor candidata do município
    manually_confirmed -> um humano confirmou que pertence a prefeitura
    rejected   -> descartada (humano ou regra) e não deve ser reofertada
    """

    CANDIDATE = "candidate"
    DISCOVERED = "discovered"
    VALIDATED = "validated"
    SELECTED = "selected"
    MANUALLY_CONFIRMED = "manually_confirmed"
    REJECTED = "rejected"


class ConfirmationStatus(str, Enum):
    """Grau de certeza de que a URL do catalogo pertence oficialmente a prefeitura.

    Eixo INDEPENDENTE de ``url_confidence`` (discovery_score) e de
    ``last_check_status`` (validation_status). Um score alto NUNCA implica
    ``MANUALLY_CONFIRMED``: no máximo ``AUTO_SELECTED``.
    """

    NO_URL = "no_url"                      # nenhuma candidata
    NEEDS_MANUAL_REVIEW = "needs_manual_review"  # candidata fraca; aguarda humano
    AUTO_SELECTED = "auto_selected"        # melhor candidata acima do limiar; não confirmada
    MANUALLY_CONFIRMED = "manually_confirmed"  # confirmada por pessoa
    REJECTED = "rejected"                  # revisada e considerada nao-oficial


class CollectionStatus(str, Enum):
    """Situacao do município dentro do processo de coleta."""

    PENDING = "pending"                 # cadastrado, sem URL descoberta
    URL_UNCONFIRMED = "url_unconfirmed"  # URL candidata abaixo do limiar
    EVALUABLE = "evaluable"             # URL confirmada, pronta para avaliar
    EVALUATED = "evaluated"             # já avaliada ao menos uma vez
    FAILED = "failed"                   # última avaliação falhou
    NO_DIGITAL_PRESENCE = "no_digital_presence"  # sem portal acessível verificável


class EvaluationRunStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    ABORTED = "aborted"
    FAILED = "failed"


class RunTrigger(str, Enum):
    FULL = "full"
    SINGLE = "single"
    RETRY_FAILED = "retry_failed"
    RESUME = "resume"


class SiteEvaluationStatus(str, Enum):
    """Desfecho da avaliação de um município dentro de uma execução."""

    SUCCESS = "success"
    SKIPPED_NO_URL = "skipped_no_url"
    NO_DIGITAL_PRESENCE = "no_digital_presence"
    LOAD_FAILED = "load_failed"
    AXE_FAILED = "axe_failed"
    TIMEOUT = "timeout"
    DNS_ERROR = "dns_error"
    SSL_ERROR = "ssl_error"
    HTTP_ERROR = "http_error"
    CONNECTION_ERROR = "connection_error"
    BLOCKED = "blocked"
    BROWSER_ERROR = "browser_error"
    UNKNOWN_ERROR = "unknown_error"


class PresenceCategory(str, Enum):
    """Situação final de cada município para a análise de presença digital.

    Classificação (camada de interpretação) derivada das
    avaliações de uma execução e de suas repescagens (``retry-failed``).
    """

    AVALIADO = "avaliado"                          # (a) portal avaliado pelo axe-core
    SEM_SITE = "sem_site_identificado"             # (b) nenhuma URL oficial encontrada
    INDISPONIVEL = "indisponivel"                  # (c) 2 falhas em dias distintos ou excluido
    BLOQUEIO = "bloqueio_acesso_automatizado"      # (d) recusa o robo (verificar manualmente)
    # Situações que devem ser resolvidas ANTES da análise final:
    AGUARDA_2A_TENTATIVA = "indisponivel_aguarda_2a_tentativa"
    URL_PENDENTE_REVISAO = "url_pendente_de_revisao"
    ERRO_FERRAMENTA = "erro_da_ferramenta"         # falha do pipeline, não do site
    NAO_AVALIADO = "nao_avaliado_na_execucao"


class ResultGroup(str, Enum):
    """Grupos de resultado do axe-core."""

    VIOLATIONS = "violations"
    INCOMPLETE = "incomplete"
    PASSES = "passes"
    INAPPLICABLE = "inapplicable"


class Impact(str, Enum):
    """Níveis de severidade do axe-core."""

    MINOR = "minor"
    MODERATE = "moderate"
    SERIOUS = "serious"
    CRITICAL = "critical"


IMPACT_ORDER: dict[str, int] = {
    Impact.MINOR.value: 1,
    Impact.MODERATE.value: 2,
    Impact.SERIOUS.value: 3,
    Impact.CRITICAL.value: 4,
}
