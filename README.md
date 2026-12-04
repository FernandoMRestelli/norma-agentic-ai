# Norma Agentic AI

Asistente que toma los pedidos de los clientes de una distribuidora de perfumería por **Telegram**. El cliente
escribe, manda un audio o la foto de una lista escrita a mano; el asistente la interpreta, busca cada producto en el
catálogo, le propone el pedido por el mismo chat y, **solo cuando el cliente lo acepta**, registra la orden. El equipo
sigue los pedidos y el stock desde un dashboard.

> **El LLM interpreta; el backend valida y registra; el cliente confirma; el equipo controla la operación.**

```
Cliente (Telegram) ──► texto / audio / foto
                         │  audio ─► transcripción (AUDIO_*)
                         │  foto  ─► lectura a JSON (LLM_VISION_*)
                         ▼
                Agente (LLM_*) ──► busca cada renglón en el catálogo (CATALOG_FILE o Sheet 1)
                         │
                         ▼
              Propuesta en el chat ──► el cliente acepta ──► orden en data/pedidos.csv (y Sheet 2)
                                                                   │
                                          Dashboard del operador ◄─┘   Trazas en MLflow (opcional)
```

## Puesta en marcha (Docker)

Solo hace falta [Docker Desktop](https://www.docker.com/products/docker-desktop/). Con lo mínimo de abajo queda andando
el bot, la API con el dashboard y MLflow, contra el catálogo de prueba.

1. **Crear el `.env`** a partir del ejemplo:

   ```bash
   cp .env.example .env
   ```

2. **Completar lo mínimo** en `.env` (el resto ya trae un valor que anda; ver [Configuración](#configuración)):

   | Variable | Qué poner | Dónde se consigue |
   |---|---|---|
   | `LLM_API_KEY` | La clave del LLM del agente (por defecto OpenAI `gpt-6-luna`) | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
   | `TELEGRAM_BOT_TOKEN` | El token de tu bot | En Telegram, `/newbot` en [@BotFather](https://t.me/BotFather) |
   | `TELEGRAM_ALLOWED_USER_IDS` | Tu id de Telegram (o `*` para abrir el bot a cualquiera) | Escribile al bot con todo andando: te responde tu id |
   | `OPERATOR_TOKEN` | Una contraseña larga inventada por vos | La pide el dashboard y protege `/orders` y `/dashboard` |

   Para que el bot lea fotos, sumá `LLM_VISION_PROVIDER=openai`, `LLM_VISION_MODEL=gpt-6.1-terra` y la clave en
   `LLM_VISION_API_KEY` (puede ser la misma de OpenAI). Para audios, `AUDIO_ENABLED=true` con su proveedor. Ver
   [Configuración](#configuración).

3. **Verificar las claves** (prueba Telegram, el LLM y las planillas sin mostrar ninguna clave):

   ```bash
   docker compose run --rm api python -m internal.verificar_claves
   ```

4. **Levantar todo**: la API, el bot y MLflow.

   ```bash
   docker compose --profile bot --profile mlflow up -d --build
   ```

   `docker compose up` sin perfiles levanta solo la API. Telegram admite **un solo proceso por bot**: si otra
   persona ya corre el mismo token, el bot responde `409 Conflict` y hay que usar un bot propio.

5. **Revisar el arranque** en el log del bot:

   ```bash
   docker compose logs bot
   ```

   Tiene que decir algo como:

   ```
   Bot @tu_bot escuchando, 1 usuarios en la lista blanca
   Catálogo: data_example/catalogo_test.csv, 394 productos de 12 marcas; VISION_MARCAS activo
   ```

6. **Escribirle al bot** un pedido, por ejemplo «2 sh keratina Nordika x900 y 6 ox 40 vol Duomo». Si es la primera
   vez, te contesta con tu id: ponelo en `TELEGRAM_ALLOWED_USER_IDS` y reiniciá el bot con
   `docker compose --profile bot up -d --force-recreate bot`.

Lo que queda corriendo:

| Qué | Dónde |
|---|---|
| Bot de Telegram | Tu bot, desde la app de Telegram |
| Dashboard del operador | http://localhost:8000/dashboard/ui (pide `OPERATOR_TOKEN`) |
| Documentación de la API | http://localhost:8000/docs |
| MLflow (trazas del agente) | http://localhost:5001, solo con `MLFLOW_ENABLED=true` en `.env` (ver [MLflow](#monitoreo-con-mlflow)) |

El código de `internal/` está montado en los contenedores: la API recarga sola los cambios y el bot se reinicia con
`docker compose --profile bot restart bot`. Un cambio en `.env` necesita recrear el contenedor
(`up -d --force-recreate`), porque se lee al crearlo. La imagen se reconstruye (`--build`) solo si cambian los
`requirements*.txt`, el `Dockerfile` o `frontend/`. La base SQLite, los pedidos y las trazas quedan en `data/`, que git
ignora.

### Sin Docker (Python local)

Requiere **Python 3.12 o superior** (en macOS: `brew install python@3.12`).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m internal.verificar_claves
uvicorn internal.main:app --reload        # API y dashboard
python -m internal.telegram_polling       # el bot, en otra terminal
```

En producción no se usa ninguna de las dos opciones: corre la imagen publicada de una release con
`docker-compose.prod.yml` (ver [Producción](CONTRIBUTING.md#producción)).

## Configuración

Todo se configura con variables de entorno en `.env`. [`.env.example`](.env.example) trae cada variable con su
explicación; esta es la guía por tema. Las credenciales de Google (cuenta de servicio) van en `credentials/`, que no
se sube a GitHub.

### Modelos

| Variable | Para qué | Valores |
|---|---|---|
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` | El LLM del agente | `openai` (por defecto, `gpt-6-luna`), `gemini`, `groq` u `openrouter`. Los free tier pueden usar lo que se les manda: **solo datos simulados** |
| `LLM_VISION_PROVIDER`, `LLM_VISION_MODEL`, `LLM_VISION_API_KEY` | Leer fotos de pedidos. Vacío: a una foto le pide que lo escriba | `openai` con `gpt-6.1-terra`, que ganó el [benchmark de manuscritos](docs/benchmark-manuscritos/README.md); también `openrouter`, `gemini`, o locales `huggingface` y `mlx` (sin clave, con `requirements-vision-local.txt`). Los de API necesitan `LLM_VISION_API_KEY` aunque sea la misma clave de `LLM_API_KEY` |
| `VISION_MARCAS` | Suma las marcas del catálogo al prompt de la lectura | `true` por defecto, como en el benchmark |
| `AUDIO_ENABLED`, `AUDIO_PROVIDER`, `AUDIO_MODEL`, `AUDIO_API_KEY`, `AUDIO_MARCAS` | Transcribir audios. Apagado: a un audio le pide que lo escriba | `openai` (`gpt-4o-mini-transcribe`, validado en el [piloto de audio](docs/benchmark-audio/README.md)); también `gemini` o `groq`. `AUDIO_MARCAS=true` por defecto suma las marcas del catálogo como pista al STT. Sin `AUDIO_API_KEY` usa `LLM_API_KEY` si el proveedor es el mismo |

### Catálogo y pedidos

| Variable | Para qué | Por defecto |
|---|---|---|
| `CATALOG_FILE` | El catálogo local | `data_example/catalogo_test.csv`: 394 productos y 12 marcas inventadas, el mismo de las evaluaciones y del benchmark. El catálogo real va en `data/catalogo.csv` y lo usa producción ([qué catálogo usa cada entorno](docs/spec/planillas.md#35-qué-catálogo-usa-cada-entorno)) |
| `ORDERS_FILE`, `ORDER_LINES_FILE` | Dónde se guardan las órdenes confirmadas | `data/pedidos.csv` y `data/pedidos_lineas.csv` |
| `GOOGLE_CREDENTIALS_FILE`, `CATALOG_SHEET_ID`, `ORDERS_SHEET_ID` (y `*_WORKSHEET`) | Leer el catálogo de una planilla de Google (Sheet 1) y copiar los pedidos a otra (Sheet 2) | Vacíos: solo los CSV. Cómo configurarlas en la [spec de planillas](docs/spec/planillas.md#10-verificación-con-las-planillas-reales) |

### Telegram y operador

| Variable | Para qué |
|---|---|
| `TELEGRAM_BOT_TOKEN` | El token del bot |
| `TELEGRAM_ALLOWED_USER_IDS` | Ids que el bot atiende, separados por coma. Vacío: nadie. Con `*`, **cualquiera**: el gasto va a tu clave, el texto de los mensajes no va a MLflow y sigue el tope de 10 mensajes por minuto por cliente ([spec del canal](docs/spec/canal-telegram.md#36-bot-abierto)) |
| `TELEGRAM_WEBHOOK_SECRET` | Solo para recibir por webhook en un servidor, en vez de polling |
| `OPERATOR_TOKEN` | Protege `/orders/*` y `/dashboard/*`. Sin valor, quedan cerrados |
| `OPERATOR_TELEGRAM_CHAT_ID`, `DASHBOARD_PUBLIC_URL` | Opcionales: chat/grupo de Telegram donde el bot avisa ante derivaciones o productos `a_consultar` (sin datos personales del cliente) y enlace público opcional al dashboard |

Hay dos tipos de bot: uno **de desarrollo** por integrante, con su propio id en la lista, para programar sin pisar a
los demás, y uno **beta compartido**, que corre en un solo lugar, para que los pedidos de todos caigan en la misma base
([spec del canal](docs/spec/canal-telegram.md)). Cada persona tiene su chat privado y el sistema la trata como un
cliente distinto (`telegram:<id>`).

### Agente y conversación (opcionales)

| Variable | Para qué | Por defecto |
|---|---|---|
| `MESSAGE_GROUP_SECONDS` | Espera más mensajes seguidos del mismo cliente antes de contestar (máx. 20 s) | `6` s (`0`: contesta cada mensaje) |
| `AGENT_MAX_ITERATIONS`, `AGENT_MAX_SECONDS_PER_TURN`, `AGENT_MAX_TOKENS_PER_TURN` | Tope de cada respuesta del agente | `50`, `300` s y `200000` tokens |
| `AGENT_ORQUESTADOR` | Turno con orquestador y sub-loops ([spec](docs/spec/orquestador-y-sub-loops.md)) | `false` |
| `CONVERSATION_TIMEOUT_HOURS` | Horas sin actividad antes de descartar un borrador abierto | `24` |

### Monitoreo con MLflow

[MLflow](https://mlflow.org/) guarda cada turno del agente como una traza: cada llamada al LLM y cada tool, con
tokens, latencia, skills, proveedor, modelo y versión del prompt ([spec del agente §10.1](docs/spec/agente.md#101-observabilidad-con-mlflow)).

| Variable | Para qué | Por defecto |
|---|---|---|
| `MLFLOW_ENABLED` | Prende las trazas. Apagado, no se importa mlflow | `false` en desarrollo; producción lo deja siempre prendido |
| `MLFLOW_TRACKING_URI` | Dónde está el servidor | `http://localhost:5001`; con docker compose se fija `http://mlflow:5000` |
| `MLFLOW_EXPERIMENT` | Experimento | `norma-agente` |
| `MLFLOW_TRACE_TEXT` | Suma el texto de los mensajes y el prompt a la traza, para depurar | `false`. Solo con `APP_ENV=development` y datos simulados, y se ignora con el bot abierto (RNF-03) |

Con `MLFLOW_ENABLED=true` y el servidor levantado (perfil `mlflow`), abrí http://localhost:5001 → experimento
`norma-agente` → pestaña **Traces** (no Runs) y recargá la página para ver las nuevas. Sin Docker, el servidor se
levanta con:

```bash
mkdir -p data/mlflow
mlflow server --port 5001 --backend-store-uri sqlite:///data/mlflow/mlflow.db --artifacts-destination data/mlflow/artifacts
```

### Base interna

`DATABASE_URL` (por defecto `sqlite:///./data/norma.db`; el compose la fija en `/app/data/norma.db`) guarda
conversaciones, borradores y órdenes. El estado del agente va en `data/checkpoints.db`.

## Tests y evaluaciones

```bash
ruff check .
python -m pytest -q                       # con Docker: docker compose run --rm api pytest
python -m internal.evaluar_busqueda --fallas
```

Los tests no usan red, ni el `.env`, ni la base de quien los corre. La evaluación del buscador tampoco llama a ningún
LLM. Las que sí llaman a un modelo **cuestan plata con tu clave**: corrélas con `--max-llamadas` y avisá antes.

| Comando | Qué mide |
|---|---|
| `python -m internal.evaluar_agente --set pedidos --max-llamadas 150 --precio 0.10,0.50` | El agente completo sobre casos con resultado esperado (`mensajes`, `pedidos` o `adversariales`); `--mlflow` guarda la corrida y `comparar_corridas` compara dos |
| `python -m internal.evaluar_manuscritos puntuar <corrida>` | El [benchmark de pedidos escritos a mano](docs/benchmark-manuscritos/README.md), sin volver a llamar a los modelos (`correr` es lo que cuesta) |
| `python -m internal.leer_imagen <foto> --proveedor openai --modelo gpt-6.1-terra` | La lectura de una foto a JSON, sola |
| `python -m internal.sensor_calidad --dias 7` | El uso real, desde las trazas y la base, sin modificar nada |

## Cómo funciona

1. El mensaje entra por el bot de Telegram (`internal/telegram_polling.py` por polling, o el webhook de
   `internal/api/`). WhatsApp y el chat web quedan para la v2.
2. `internal/services/message_service.py` lo pasa a texto: transcribe el audio o lee la foto a JSON.
3. El agente (`internal/agent/`) interpreta el pedido con sus skills y BR (`internal/skills/`) y usa las tools
   (`internal/tools/`) para buscar cada renglón en el catálogo, con una búsqueda tolerante a errores de tipeo,
   abreviaturas y marcas mal escritas.
4. Arma un **borrador** y se lo propone al cliente; lo que no encuentra o es dudoso, lo pregunta.
5. Solo cuando el cliente acepta, `internal/services/order_service.py` revalida el stock y registra **una** orden en
   `data/pedidos.csv` y, si está configurada, en Sheet 2. El operador la sigue desde el dashboard.

El detalle de cada pieza está en [docs/architecture.md](docs/architecture.md).

## Estructura

| Archivo o carpeta | Rol |
|---|---|
| `internal/main.py` | App FastAPI y rutas, incluido el dashboard (`/dashboard/ui`) |
| `internal/config.py` | Configuración por variables de entorno (`.env`) |
| `internal/api/` | Webhook de Telegram, órdenes y dashboard (con `OPERATOR_TOKEN`), y el chat web (responde `501`) |
| `internal/agent/` | El agente, sus instrucciones, guardrails y la interfaz neutral del LLM |
| `internal/skills/` | Skills del agente: cada una con su `skill.md` y sus BR |
| `internal/tools/` | Acciones del agente: catálogo, stock y borradores |
| `internal/services/` | Orquestador, búsqueda, audio, visión, confirmación, órdenes, Google Sheets y Telegram |
| `internal/telegram_polling.py` | El bot de Telegram por polling |
| `internal/verificar_claves.py` | Prueba las claves de Telegram, del LLM y de las planillas sin mostrarlas |
| `internal/evaluar_*.py`, `comparar_*.py`, `sensor_calidad.py` | Evaluaciones y medición del uso real |
| `internal/schemas/` | Contratos de datos: pedido (borrador y orden), catálogo e imagen leída |
| `internal/database/` | Base interna (SQLite en `data/`) |
| `frontend/src/Dashboard/` | El dashboard del operador |
| `data_example/` | Datos inventados y versionados: el catálogo de prueba, los casos de evaluación y el benchmark ([README](data_example/README.md)) |
| `data/` | Bases, pedidos, trazas y fotos locales; git la ignora |
| `tests/` | Un archivo por módulo; `conftest.py` aísla los tests y `fixtures/` tiene el catálogo chico y las imágenes |
| `docs/spec/` | Las specs: del MVP y de cada parte (agente, canal, planillas, búsqueda, benchmark…) |
| `docker-compose.yml` / `docker-compose.prod.yml` | Desarrollo (monta el código) / producción (imagen de una release) |
| `.github/` | CI: tests, lint, secretos, reglas de PR e imagen de release |

## Documentación

- [Spec del MVP](docs/spec/README.md): qué tiene que hacer el sistema (fuente de verdad), con la [spec del agente](docs/spec/agente.md)
- [Arquitectura](docs/architecture.md): piezas del sistema y dónde vive cada archivo
- [Roadmap](docs/roadmap.md): etapas del MVP
- [Cómo trabajamos](CONTRIBUTING.md): spec primero, ramas, PR, reglas del CI, changelog, versiones, releases y producción
- [Changelog](CHANGELOG.md): historial de cambios por versión
- [Mejoras](MEJORAS.md): estado actual, limitaciones y próximos pasos
- [Benchmark del agente y baselines](docs/benchmark-agente/README.md): evaluación funcional en 3 sets (con grupo reservado) y [comparación contra baselines](docs/benchmark-agente/baselines.md)
- [Benchmark de pedidos escritos a mano](docs/benchmark-manuscritos/README.md): qué modelo lee mejor las fotos
- [Piloto de pedidos por audio](docs/benchmark-audio/README.md): evaluación end-to-end de notas de voz (`AR01`–`AR10`)
- [Presentación del proyecto](docs/presentacion/presentacion-opcion-3-v6.html): diapositivas de exposición final y [guion](docs/presentacion/guion-v6.md)
- [Revisión de antecedentes](docs/antecedentes.md): soluciones de mercado y estado del arte en literatura
- [Fuentes de datos](docs/data/fuentes.md): catálogo, pedidos privados y accesos
