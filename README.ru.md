<div align="center">

<p>
  <a href="https://github.com/Larom4ik/mcp-visual-paradigm/blob/main/README.md">EN English</a> &middot; <strong>RU Русский</strong>
</p>

<img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/banner.png" alt="MCP Visual Paradigm" width="880">

<p>
  <a href="https://pypi.org/project/mcp-visual-paradigm/"><img src="https://img.shields.io/pypi/v/mcp-visual-paradigm?style=flat-square&color=2563eb" alt="PyPI"></a>
  <a href="https://github.com/Larom4ik/mcp-visual-paradigm/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Larom4ik/mcp-visual-paradigm/ci.yml?style=flat-square&label=CI" alt="CI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-stdio-412991?style=flat-square" alt="MCP"></a>
  <a href="https://www.visual-paradigm.com/"><img src="https://img.shields.io/badge/Visual%20Paradigm-14.x--18.x%2B-00599C?style=flat-square" alt="Visual Paradigm 14-18+"></a>
  <a href="https://github.com/Larom4ik/mcp-visual-paradigm/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License"></a>
</p>

<p>
  <a href="#возможности">Возможности</a> &middot;
  <a href="#установка">Установка</a> &middot;
  <a href="#подключение-к-клиентам">Подключение</a> &middot;
  <a href="#примеры-запросов">Примеры</a> &middot;
  <a href="#как-это-устроено">Как устроено</a> &middot;
  <a href="#справочник">Команды и тулы</a> &middot;
  <a href="#частые-проблемы">FAQ</a>
</p>

</div>

---

**MCP Visual Paradigm** связывает Visual Paradigm с AI-клиентами (Claude Desktop, Cursor, VS Code, Windsurf, Antigravity) по протоколу Model Context Protocol. Вместо ручной расстановки блоков и правки кривого импорта из XML можно описать задачу, дать файл с ТЗ или папку с кодом — и получить готовые нативные диаграммы прямо в окне Visual Paradigm.

<div align="center">
  <img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/demo.gif" alt="Демонстрация работы MCP Visual Paradigm" width="880">
</div>

---

## Возможности

- **Прямой рендер в Visual Paradigm (Live Sync)**: сервер передаёт JSON по локальному адресу `127.0.0.1:19842` (порт можно переопределить через `VP_MCP_PORT`) в лёгкий Java 8 плагин (~120 КБ JAR), который создаёт нативные модели и фигуры через VP OpenAPI — с родным `fitSize()`, 90° маршрутизацией стрелок, авто-раскладкой и расстановкой подписей.
- **Поддержка Visual Paradigm 14.x – 18.x+**: плагин собран под байткод Java 8 без привязки к конкретной версии VP или тяжёлым фреймворкам. Проверен на VP 16.2 и совместим с версиями 14–18+.
- **Полный набор System Design (16 нативных диаграмм + универсальный движок OpenAPI)**: все **14 официальных диаграмм UML 2.5**, **100% Conceptual/Logical/Physical ERD** (составные PK, views, индексы, триггеры, процедуры, последовательности, `ON DELETE`/`ON UPDATE`), **Data Flow Diagrams (DFD)**, а также доступ ко всем **1 318** типам моделей и **93** типам диаграмм VP через `vp_catalog` и `raw_elements`.
- **1-в-1 оформление Visual Paradigm и живой патчинг**: нативные цвета, градиенты, толщина/пунктир рамок, шрифты, стереотипы, типизированные Tagged Values, видимость секций (compartments) и мгновенный `POST /patch` прямо на открытой диаграмме без перерисовки.
- **Переключатель AI Vision в панели VP**: кнопка **Vision: OFF / ON** во вкладке `MCP` позволяет в один клик включать и выключать визуальную проверку. По умолчанию выключена (0 лишних токенов); при включении плагин выгружает диаграмму через нативный `exportDiagramAsImage` (не скриншот экрана) и прикрепляет сжатый PNG к ответу MCP, чтобы модель сама видела результат.
- **Сохранение ручной раскладки и откат (`undo`)**: при обновлении существующей диаграммы плагин по умолчанию сохраняет твои ручные координаты фигур и точки изгиба стрелок (`preserve_layout=true`), а сервер хранит 10 последних снимков модели для отката через `patch_diagram(ops=[{"op": "undo"}])`.
- **Экономный расход контекста**: всего **10** инструментов с полными `ToolAnnotations` и схемами параметров, ресурсы по требованию (`vp://dsl-guide`, `vp://styling-guide`) и компактный однострочный DSL (на 72–87% меньше токенов по сравнению с сырым JSON с координатами).
- **Локальный сканер кода**: парсит Python, C# (.NET / EF Core), TypeScript/JavaScript, Prisma и SQL DDL локально на машине и сразу отправляет модель в Visual Paradigm, не загружая исходники в чат LLM.
- **Двустороннее чтение из VP**: считывает уже открытые в Visual Paradigm диаграммы обратно в чат — с колонками таблиц, SQL-типами, ограничениями `PK`/`FK`/`UNIQUE`, атрибутами, методами и связями. Можно дорабатывать ручные диаграммы или генерировать по ним SQL-миграции и код.
- **Граф проекта, трекер задач и память стиля**: хранит темпоральный граф сущностей, список сделанных/оставшихся задач, сохранённые решения и детектор ручных правок в VP в `.vp-mcp/architecture_graph.json`, а привычки оформления — в `~/.vp-mcp/style_profile.json`.
- **Оффлайн-режим (XMI 2.1)**: если Visual Paradigm закрыт или плагин не установлен, диаграмма сохраняется в `.xmi` файл для импорта через `Project -> Import -> XMI...`.

---

## Поддерживаемые диаграммы

| Диаграмма | `diagram_type` | Что поддерживается |
| :--- | :--- | :--- |
| Диаграмма классов | `class` | Вложенные пакеты, `Class`, `Interface`, `Enumeration` (литералы), `DataType`, `PrimitiveType`, `Signal`, `AssociationClass`, шаблоны `<T>`, модификаторы `static`/`readonly`/`derived`, все UML-связи + `<<import>>`/`<<merge>>` |
| ER-диаграмма (БД) | `erd` | Концептуальная / логическая / физическая `DBTable`, составные PK, `DEFAULT`/`CHECK`/`IDENTITY`, `DBIndex`, `DBTrigger`, `DBView`, `Stored Procedures`, `DBSequence`, identifying/non-identifying FK, `ON DELETE`/`ON UPDATE` |
| Диаграмма прецедентов | `use_case` | Акторы, System Boundary, прецеденты, Association, `<<Include>>`, `<<Extend>>` с именованными `extension points`, Generalization |
| Диаграмма состояний | `state` | Все 14 типов UML 2.5: Initial, State (`entry`/`do`/`exit`), составные/Region, Choice, Junction, Fork, Join, Shallow/Deep History (`H`/`H*`), Entry/Exit Points, Submachine, Terminate, Final, `trigger [guard] / effect` |
| Диаграмма активности | `activity` | Дорожки (`ActivityPartition`), Initial, Action, CallBehavior, SendSignal, AcceptEvent, Timer, Decision, Merge, Fork, Join, ObjectNode, DataStore, CentralBuffer, Final, FlowFinal |
| Диаграмма развёртывания | `deployment` | Уровневые `Node`, `<<device>>`, `<<executionEnvironment>>`, `DeploymentSpecification`, артефакты `<<artifact>>` и `Component`, каналы с протоколами |
| Диаграмма компонентов | `component` | Вложенные пакеты, компоненты, артефакты, стереотипы, порты, нативные интерфейсы Ball & Socket, Realization, Usage (`<<use>>`), Dependency, Association |
| Диаграмма последовательности | `sequence` | Линии жизни акторов/объектов, Sync/Async/Return/Self/Create/Destroy вызовы, все 12 операторов `CombinedFragment` (`alt`, `opt`, `loop`, `par`, `break`, `critical`, `neg`, `assert`, `strict`, `seq`, `ignore`, `consider`) |
| Диаграмма объектов | `object` | `InstanceSpecification` (`obj : Class`), слоты (`Slot`), связи `Link` |
| Диаграмма пакетов | `package` | Вложенные `Package`, `Model`, `Subsystem`, `<<import>>`, `<<merge>>`, `<<access>>`, `Containment`, `Dependency` |
| Композитная структура | `composite_structure` | `StructuredClass`, внутренние `Part` (с кратностью), `Port`, `Collaboration`, `CollaborationUse`, `Connector` |
| Диаграмма коммуникации | `communication` | Участники (Lifeline/Actor), связи с нумерованными сообщениями (`1:`, `1.1:`, `2:`) |
| Обзор взаимодействия | `interaction_overview` | Initial, Final, Decision, Merge, Fork, Join, `InteractionUse` (`ref`), `ControlFlow` |
| Временная диаграмма | `timing` | `TimingFrame`, `StateLifeline` / `ValueLifeline`, `TimeUnit`, `StateCondition`, `TimeMessage` |
| Диаграмма профилей | `profile` | `Profile`, `Stereotype` (с атрибутами), `<<metaclass>>`, `<<extend>>`, `Generalization` |
| Диаграмма потоков (DFD) | `dfd` | Yourdon / Gane & Sarson: внешние сущности `DFExternalEntity`, нумерованные процессы `DFProcess` (с `location`), хранилища `DFDataStore`, одно- и двунаправленные `DFDataFlow` |

---

## Установка

### Требования

- **Python 3.10+** (и [`uv`](https://docs.astral.sh/uv/), если хочешь запускать через `uvx` без клонирования репозитория)
- **Visual Paradigm** (14.x, 15.x, 16.x, 17.x или 18.x+, любая редакция) — необязательно, если нужен только экспорт в XMI

### 1. Установить плагин в Visual Paradigm

#### Вариант А: одной командой через `uvx` (проще всего)

Клонировать репозиторий и ставить JDK не нужно — готовый Java 8 JAR уже лежит внутри пакета на PyPI:

```bash
uvx mcp-visual-paradigm install-plugin
```

Команда сама положит плагин в папку пользовательских плагинов Visual Paradigm:
- Windows: `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm`
- macOS: `~/Library/Application Support/VisualParadigm/plugins/com.mcp.visualparadigm`
- Linux: `~/.config/VisualParadigm/plugins/com.mcp.visualparadigm`

#### Вариант Б: из исходников

<details>
<summary>Клонировать репозиторий и собрать плагин локально</summary>

```bash
git clone https://github.com/Larom4ik/mcp-visual-paradigm.git
cd mcp-visual-paradigm
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Установить готовый плагин через CLI (Windows / macOS / Linux):

```bash
python cli.py install-plugin
```

Или пересобрать JAR из исходников на Windows (скрипт сам найдёт установленную версию VP и JDK):

```cmd
install_plugin.bat
```

</details>

### 2. Включить Live Sync в Visual Paradigm

1. Перезапусти Visual Paradigm после установки плагина.
2. Открой вкладку **MCP** на верхней панели инструментов.
3. Нажми **Connect**. Кнопка станет неактивной, а локальный мост запустится на `http://127.0.0.1:19842`.
4. *(По желанию)* Нажми **Vision: OFF**, чтобы переключить в **Vision: ON** (синий глаз с зелёной галочкой), если хочешь, чтобы ассистент автоматически видел рендер диаграмм в виде PNG.

Проверить, что плагин установлен и мост отвечает:

```bash
uvx mcp-visual-paradigm status
```

---

## Подключение к клиентам

Добавь блок `visual-paradigm` в конфиг нужного AI-клиента и перезапусти его.

### Claude Desktop

Файл `%APPDATA%\Claude\claude_desktop_config.json` (Windows) или `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

```json
{
  "mcpServers": {
    "visual-paradigm": {
      "command": "uvx",
      "args": ["mcp-visual-paradigm"]
    }
  }
}
```

### Cursor

Файл `.cursor/mcp.json` в проекте (или в глобальных настройках: Settings -> MCP -> Add new global MCP server):

```json
{
  "mcpServers": {
    "visual-paradigm": {
      "command": "uvx",
      "args": ["mcp-visual-paradigm"]
    }
  }
}
```

### VS Code / Windsurf / Antigravity IDE

Тот же блок в `.vscode/mcp.json`, `mcp_config.json` или `.agents/mcp_config.json`:

```json
{
  "mcpServers": {
    "visual-paradigm": {
      "command": "uvx",
      "args": ["mcp-visual-paradigm"]
    }
  }
}
```

<details>
<summary>Если запускаешь из локально клонированной папки вместо <code>uvx</code></summary>

Замени `C:\\path\\to\\mcp-visual-paradigm` (или `/path/to/mcp-visual-paradigm` на macOS/Linux) на свой путь к репозиторию:

```json
{
  "mcpServers": {
    "visual-paradigm": {
      "command": "C:\\path\\to\\mcp-visual-paradigm\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\mcp-visual-paradigm\\main.py"]
    }
  }
}
```

</details>

---

## Примеры запросов

После подключения можно просто писать в чат:

- *«Прочитай `tz.docx` и построй в Visual Paradigm ER-диаграмму под PostgreSQL и Use Case диаграмму».*
- *«Просканируй папку `./src` и построй Class и Component диаграммы без чтения исходников в чат».*
- *«Посмотри на открытую диаграмму в Visual Paradigm, запомни мой стиль оформления и применяй его дальше».*
- *«Считай открытую ER-диаграмму из Visual Paradigm и сгенерируй SQL-миграции под PostgreSQL и модели Pydantic / EF Core».*
- *«Добавь таблицу `notifications` со связью 1:N к `users` и аккуратно перестрой стрелки».*
- *«Какие диаграммы затронет изменение сущности `Учредитель`?»*

---

## Как это устроено

### Две части

1. **Python MCP-сервер (`main.py` / `cli.py`)**: общается с AI-клиентом по MCP `stdio`, разбирает компактный DSL, проверяет модель линтером, сканирует локальные репозитории и ведёт локальную память проекта.
2. **Java-плагин для Visual Paradigm (`plugin/`)**: поднимает локальный HTTP-сервер на `127.0.0.1:19842` внутри JVM Visual Paradigm (`/health`, `/project`, `/render`, `/layout`, `/import`, `/export_image`).

### Автоматическая проверка геометрии и AI Vision

После каждого рендера или авто-раскладки плагин сам проверяет координаты всех фигур и возвращает краткий отчёт (`overlaps`, `out_of_parent`, общие габариты). Базовые проблемы с наложениями видны сразу и без лишнего расхода токенов.

Если нужна именно визуальная проверка, нажми **Vision: OFF** на панели `MCP` в Visual Paradigm (переключится в **Vision: ON**). В этом режиме плагин выгружает готовую диаграмму через нативный API `exportDiagramAsImage` (работает даже при свёрнутом окне VP), сжимает картинку до ширины `<= 1024px` и передаёт её напрямую в MCP как `ImageContent`.

### Граф проекта и память стиля

Оба файла хранятся локально в читаемом JSON (папка `.vp-mcp/` добавлена в `.gitignore`):

- `.vp-mcp/architecture_graph.json` — хранит сущности всех 8 типов диаграмм, историю связей во времени (`valid_from` / `valid_until`), междиаграммные ссылки, список выполненных и оставшихся задач, сохранённые решения и детектор ручных правок в VP.
- `~/.vp-mcp/style_profile.json` — хранит твои привычки оформления (язык, диалект SQL, стиль стрелок, вертикальные пакеты, уровень детализации, личные правила) между разными проектами. Можно задать вручную или считать с готовой диаграммы через `project_memory(action="learn_style")`.

### Примеры готовых диаграмм

Нативный экспорт из Visual Paradigm 16.2 без ручных правок:

<div align="center">
  <img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/showcase.png" alt="Примеры диаграмм из Visual Paradigm" width="880">
</div>

---

## Справочник

### Команды CLI

```bash
uvx mcp-visual-paradigm                  # Запуск MCP-сервера по stdio
uvx mcp-visual-paradigm install-plugin   # Установка универсального плагина в VP
uvx mcp-visual-paradigm uninstall-plugin # Удаление плагина из VP
uvx mcp-visual-paradigm status           # Проверка плагина и Live Sync
uvx mcp-visual-paradigm --version        # Показать версию
```

### MCP-инструменты

| Инструмент | Что делает |
| :--- | :--- |
| `build_diagram` | Строит любую из 8 диаграмм (или `batch`) за 1 вызов и рендерит в VP (сохраняет ручную раскладку при `preserve_layout=true`, или пишет XMI в оффлайне). |
| `patch_diagram` | Точечные правки пакетом (`add_attribute`, `add_method`, `add_column`, `add_relation`, `add_note`, `set_doc`, `remove`, `clear`, `undo`). |
| `scan_codebase` | Локально парсит Python, C#, TypeScript, Prisma или SQL в `class`, `erd` или `component` диаграмму. |
| `project_memory` | Работа с графом проекта (`summary`, `query`, `impact`, `remember`, `tasks`, `timeline`, `sync_vp`, `clear`) и профилем стиля (`set_style`, `learn_style`). |
| `inspect_project` | Инспекция модели в памяти и/или открытых диаграмм в VP (`detailed=True` отдаёт колонки, типы, атрибуты, методы, связи и геометрию). |
| `layout_diagram` | Повторная раскладка в VP (`auto`, `hierarchical`, `orthogonal`, `tree`, `organic`, `route_only`) и смена стиля стрелок (`rectilinear`, `straight`, `curved`). |
| `export_diagram` | Синхронизация в VP (`live`), экспорт автономного XMI 2.1 (`xmi`) или выгрузка картинки (`png`, с флагом `return_image` или по тумблеру AI Vision). |
| `read_requirements` | Читает файлы ТЗ (`.docx`, `.md`, `.txt`, `.json`) в Markdown. |
| `get_blueprint` | Возвращает эталонный пример спецификации для выбранного типа диаграммы. |

### MCP Resources и Prompts

- **Resources**: `vp://dsl-guide` (справка по компактному синтаксису), `vp://style-profile` (профиль стиля), `vp://architecture-graph` (граф сущностей проекта), `vp://work-log` (задачи и история работы).
- **Prompts**: `spec_to_architecture`, `code_to_diagrams`, `vp_to_code`, `audit_diagram`.

<details>
<summary>Примеры компактного DSL</summary>

**ER-диаграмма**
```json
{
  "entities": [
    {
      "name": "users",
      "columns": ["id: int4 PK", "email: varchar(255) NOT NULL UNIQUE", "created_at: timestamp NOT NULL"]
    },
    {
      "name": "orders",
      "columns": ["id: int4 PK", "user_id: int4 FK NOT NULL", "total: numeric(15, 2) NOT NULL"]
    }
  ],
  "relations": ["users 1:N orders"]
}
```

**Диаграмма классов**
```json
{
  "packages": [{"name": "Services"}, {"name": "Domain"}],
  "classes": [
    {
      "name": "OrderService",
      "package": "Services",
      "attributes": ["- repo: IOrderRepository"],
      "methods": ["+ createOrder(userId: int): Order"]
    },
    {
      "name": "IOrderRepository",
      "package": "Domain",
      "is_interface": true,
      "methods": ["+ save(order: Order): void"]
    }
  ],
  "relations": ["OrderService ..> IOrderRepository <<use>>"]
}
```

**Диаграмма компонентов (с интерфейсами Ball & Socket)**
```json
{
  "components": [
    "WebClient [package]",
    "api @WebClient",
    "REST API [interface]",
    "Backend [package]",
    "Controllers @Backend"
  ],
  "relations": [
    "api ..> REST API <<use>>",
    "Controllers ..> REST API"
  ]
}
```

</details>

---

## Частые проблемы

- **Плагин не появился в Visual Paradigm**: полностью перезапусти Visual Paradigm после `install-plugin`. Проверь, что в `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm` лежат `plugin.xml` и `lib/mcp-plugin.jar`.
- **Live Sync не отвечает на `127.0.0.1:19842`**: открой вкладку **MCP** в Visual Paradigm и нажми **Connect**. Можно проверить вручную в браузере по адресу `http://127.0.0.1:19842/health`. Если порт `19842` занят другим приложением, задай переменную `VP_MCP_PORT` для Visual Paradigm и MCP-клиента.
- **Правки после обновления плагина не применяются**: Visual Paradigm держит JAR в памяти до полного закрытия — после обновления плагина всегда перезапускай программу.
- **Стрелки, которые рисую руками, стали квадратными (90°)**: плагин выставляет стиль `Rectilinear` только для сгенерированной диаграммы (на остальные проекты это не влияет). Вернуть обычные линии можно через ПКМ по фону диаграммы -> `Connectors -> Style -> Oblique`.
- **Работа без запущенного Visual Paradigm**: если VP закрыт, `build_diagram` автоматически сохранит `.xmi` файл — его можно потом импортировать через `Project -> Import -> XMI...`.

---

## Лицензия

MIT — подробнее в [LICENSE](LICENSE).
