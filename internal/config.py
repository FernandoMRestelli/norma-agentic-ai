"""Configuración central leída desde variables de entorno (.env)."""

from functools import lru_cache

from pydantic import PrivateAttr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_version: str = "dev"  # la imagen de cada release la fija con el número del tag

    # LLM de texto (ver internal/agent/llm.py): openai (pago) o los free tier gemini, groq, openrouter
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None

    # Lectura de imágenes (internal/services/vision_service.py): openai, openrouter, gemini, huggingface (local) o mlx
    # (local cuantizado, solo Mac con Apple Silicon).
    # Vacío: las fotos reciben el pedido de escribirlo (RF-32)
    llm_vision_provider: str | None = None
    llm_vision_model: str | None = None
    llm_vision_api_key: str | None = None
    # Suma las marcas del catálogo a las instrucciones de la lectura, para leer nombres de marca mal escritos.
    # Solo marcas: ni productos ni precios. Activo por defecto, como en el benchmark de manuscritos (RF-164)
    vision_marcas: bool = True

    # Módulo de Audio (Speech-to-Text). Proveedores: gemini, groq, openai
    audio_enabled: bool = False
    audio_provider: str | None = None
    audio_model: str | None = None
    audio_api_key: str | None = None
    # Suma las marcas del catálogo al prompt de transcripción (RF-178). Solo marcas: ni productos ni precios
    audio_marcas: bool = True

    # Google Sheets / Catálogo local (docs/spec/planillas.md). Sin los ids, todo sale y va a los CSV
    google_credentials_file: str | None = None
    catalog_sheet_id: str | None = None
    orders_sheet_id: str | None = None
    catalog_worksheet: str | None = None  # hoja dentro de Sheet 1; vacío: la primera
    orders_worksheet: str | None = None  # hoja dentro de Sheet 2; vacío: la primera
    catalog_file: str = "data_example/catalogo_test.csv"  # el de prueba, el mismo de las evaluaciones
    orders_file: str = "data/pedidos.csv"
    # Una fila por línea de cada orden (RF-75). Vacío: junto a ORDERS_FILE, con `_lineas` en el nombre
    order_lines_file: str | None = None
    order_lines_worksheet: str | None = None  # hoja de Sheet 2 para las líneas; vacío: no se escriben en Google

    # Telegram: canal del MVP (D-53, docs/spec/canal-telegram.md)
    telegram_bot_token: str | None = None
    telegram_webhook_secret: str | None = None  # header X-Telegram-Bot-Api-Secret-Token
    telegram_allowed_user_ids: str = ""  # ids numéricos separados por coma, o * para abrir el bot (RF-165)

    # Presupuesto de un turno del agente (RNF-16): un turno es la respuesta a un mensaje del cliente, no la
    # conversación. Al llegar a cualquiera de los topes el agente cierra con lo que ya encontró
    agent_max_iterations: int = 50
    agent_max_seconds_per_turn: float = 300.0
    # Tope de gasto del turno: tokens de entrada y salida, con los sub-loops (RF-122). 0: sin tope
    agent_max_tokens_per_turn: int = 200_000
    # Turno con orquestador y sub-loops (docs/spec/orquestador-y-sub-loops.md). Apagado: el loop de hoy (RF-95)
    agent_orquestador: bool = False

    # Segundos que el canal espera más mensajes del mismo cliente antes de abrir el turno (RF-74, D-26). 0: no espera
    message_group_seconds: float = 6.0

    # Vencimiento de la conversación por inactividad (RF-28, D-07): tras estas horas sin mensajes, vence y su borrador
    # queda descartado. El siguiente mensaje abre una conversación nueva con contexto limpio
    conversation_timeout_hours: float = 24.0

    # Operador / Dashboard (autenticación de endpoints de gestión de órdenes y alertas proactivas RF-170)
    operator_token: str | None = None
    operator_telegram_chat_id: str | None = None  # ID de usuario o grupo de Telegram para alertas; vacío = desactivado
    dashboard_public_url: str | None = None  # URL opcional del Dashboard para incluir enlace en alertas al operador

    # Base interna
    database_url: str = "sqlite:///./data/norma.db"
    checkpoint_db: str = "data/checkpoints.db"  # estado del grafo del agente

    # Trazas del agente en MLflow (internal/agent/observabilidad.py). Apagado: no se importa mlflow
    mlflow_enabled: bool = False
    mlflow_tracking_uri: str = "http://localhost:5001"  # en macOS el 5000 lo ocupa AirPlay
    mlflow_experiment: str = "norma-agente"
    # Guarda el texto de los mensajes y el prompt en la traza. Solo en desarrollo y con datos simulados (RNF-03)
    mlflow_trace_text: bool = False
    # Si MLFLOW_TRACE_TEXT venía prendido y se apagó por el bot abierto, para avisarlo al arrancar (CA-282)
    _mlflow_trace_text_ignorado: bool = PrivateAttr(default=False)

    @model_validator(mode="after")
    def _texto_solo_en_desarrollo(self) -> "Settings":
        if self.mlflow_trace_text and self.app_env != "development":
            raise ValueError("MLFLOW_TRACE_TEXT solo se puede prender con APP_ENV=development (RNF-03)")
        return self

    @model_validator(mode="after")
    def _sin_texto_con_el_bot_abierto(self) -> "Settings":
        """Con el bot abierto puede escribir cualquiera, con datos reales: el texto no va a la traza (RF-166)."""
        self._mlflow_trace_text_ignorado = self.mlflow_trace_text and self.telegram_open
        if self._mlflow_trace_text_ignorado:
            self.mlflow_trace_text = False
        return self

    @property
    def _telegram_allowed_parts(self) -> list[str]:
        return [part for part in self.telegram_allowed_user_ids.replace(" ", "").split(",") if part]

    @property
    def telegram_open(self) -> bool:
        """`*` en TELEGRAM_ALLOWED_USER_IDS: el bot atiende a cualquiera (RF-165, D-54)."""
        return "*" in self._telegram_allowed_parts

    @property
    def telegram_allowed_ids(self) -> set[int]:
        return {int(part) for part in self._telegram_allowed_parts if part != "*"}

    def telegram_allows(self, user_id: int) -> bool:
        return self.telegram_open or user_id in self.telegram_allowed_ids

    def describe_telegram_access(self) -> str:
        """Para el arranque: abierto o cuántos ids, y si se ignora MLFLOW_TRACE_TEXT (CA-282)."""
        if not self.telegram_open:
            return f"{len(self.telegram_allowed_ids)} usuarios en la lista blanca"
        aviso = "; MLFLOW_TRACE_TEXT se ignora: el texto no va a la traza" if self._mlflow_trace_text_ignorado else ""
        return f"abierto a cualquier usuario{aviso}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
