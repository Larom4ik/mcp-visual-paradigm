<div align="center">

<p>
  <a href="https://github.com/Larom4ik/mcp-visual-paradigm/blob/main/README.md">EN English</a> &middot; <strong>RU Русский</strong>
</p>

<img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/banner.png" alt="MCP Visual Paradigm" width="880">

<p>
  <a href="https://pypi.org/project/mcp-visual-paradigm/"><img src="https://img.shields.io/pypi/v/mcp-visual-paradigm?style=flat-square&color=2563eb" alt="PyPI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-stdio-412991?style=flat-square" alt="MCP"></a>
  <a href="https://www.visual-paradigm.com/"><img src="https://img.shields.io/badge/Visual%20Paradigm-14.x--18.x%2B-00599C?style=flat-square" alt="Visual Paradigm 14-18+"></a>
  <a href="https://github.com/Larom4ik/mcp-visual-paradigm/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License"></a>
</p>

<p>
  <a href="#возможности">Возможности</a> &middot;
  <a href="#поддерживаемые-диаграммы">Диаграммы</a> &middot;
  <a href="#примеры-диаграмм">Showcase</a> &middot;
  <a href="#установка">Установка</a> &middot;
  <a href="#подключение-к-клиентам">Подключение</a> &middot;
  <a href="#как-это-устроено">Как устроено</a> &middot;
  <a href="#справочник">Команды и тулы</a> &middot;
  <a href="#частые-проблемы">FAQ</a>
</p>

</div>

---

**MCP Visual Paradigm** связывает Visual Paradigm с AI-клиентами (Claude Desktop, Cursor, VS Code, Windsurf, Antigravity) по протоколу Model Context Protocol. Вместо ручной расстановки блоков и правки кривого XML можно описать задачу, дать файл с ТЗ (`.docx` / `.md`) или папку с кодом — и получить готовые нативные диаграммы **System Design** и **Business Design** прямо внутри Visual Paradigm, с 90° маршрутизацией стрелок, без наложений и с нативным оформлением 1-в-1.

<div align="center">
  <img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/demo.gif" alt="Демонстрация работы MCP Visual Paradigm" width="880">
</div>

---

## Возможности

- **Прямой рендер в Visual Paradigm (Live Sync)**: сервер передаёт JSON по локальному адресу `127.0.0.1:19842` (порт переопределяется через `VP_MCP_PORT`) в лёгкий Java 8 плагин (~136 КБ JAR), который создаёт нативные модели и фигуры через официальный VP OpenAPI — с родным `fitSize()`, 90° маршрутизацией стрелок, авто-раскладкой и расстановкой подписей.
- **Поддержка Visual Paradigm 14.x – 18.x+**: плагин собран под байткод Java 8 без привязки к конкретной версии VP или тяжёлым фреймворкам. Проверен на VP 16.2 и совместим с версиями 14–18+.
- **Полный охват System Design + Business Design (24 нативных диаграммы + универсальный движок)**:
  - **System Design (16):** все **14 официальных диаграмм UML 2.5**, **100% Conceptual/Logical/Physical ERD** (составные PK, views, индексы, триггеры, процедуры, последовательности, `ON DELETE`/`ON UPDATE`) и **Data Flow Diagrams (DFD)**.
  - **Business Design (8):** **BPMN 2.0** (пулы, Black-Box пулы, дорожки, 9 типов задач, 11 триггеров/результатов событий, 5 шлюзов, условные/default потоки), **ArchiMate 3.x и Value Stream Mapping** (все 79 элементов по 7 слоям + 12 связей), **EPC**, **Process Map**, **Organization Chart**, **Decision Model**, **Decision Table**, а также **Business Motivation Model (BMM) и Business Rules**.
  - **Универсальный движок OpenAPI:** живой доступ ко всем **93** типам диаграмм, **1 318** типам моделей и **544** типам фигур VP (включая `SoaML`, `UserStory`, `ImageShape`, `DiagramOverview`, `Callout`, `TextBox`, `Oval`, `Polygon`, `Freehand`) через `vp_catalog` и `raw_elements`.
- **Встроенные линтеры стандартов**: автоматически проверяют правила UML/ERD, BPMN 2.0 (`SequenceFlow` между пулами → `MessageFlow`, правила Start/End событий, условия на шлюзах), EPC (строгое чередование `Event ↔ Function`) и Org Chart (поиск циклов).
- **1-в-1 оформление Visual Paradigm и живой патчинг**: нативные цвета, градиенты, толщина/пунктир рамок, шрифты, стереотипы, типизированные Tagged Values, видимость секций (compartments) и мгновенный `POST /patch` прямо на открытой диаграмме без перерисовки.
- **Переключатель AI Vision в панели VP**: кнопка **Vision: OFF / ON** во вкладке `MCP` позволяет в один клик включать и выключать визуальную проверку. По умолчанию выключена (0 лишних токенов); при включении плагин выгружает диаграмму через нативный `exportDiagramAsImage` и прикрепляет сжатый PNG к ответу MCP.
- **Сохранение ручной раскладки и откат (`undo`)**: при обновлении существующей диаграммы плагин по умолчанию сохраняет ручные координаты фигур и изгибы стрелок (`preserve_layout=true`), а сервер хранит 10 снимков модели для отката через `patch_diagram(ops=[{"op": "undo"}])`.
- **Экономный расход контекста**: всего **10** инструментов с полными схемами, ресурсы по требованию (`vp://dsl-guide`, `vp://styling-guide`) и компактный однострочный DSL (**на 70–87% меньше токенов**, чем сырой JSON с координатами).
- **Локальный сканер кода и двустороннее чтение из VP**: парсит Python, C# (.NET / EF Core), TypeScript/JavaScript, Prisma и SQL DDL локально, а также считывает открытые в Visual Paradigm диаграммы обратно в чат для правок или генерации кода/SQL.
- **Граф проекта, память стиля и оффлайн XMI 2.1**: хранит граф сущностей, трекер задач, решения и детектор ручных правок в `.vp-mcp/architecture_graph.json`, стиль — в `~/.vp-mcp/style_profile.json`, а при закрытом VP сохраняет `.xmi` файл.

---

## Поддерживаемые диаграммы

### 1. System Design (16 нативных типов)

| Диаграмма | `diagram_type` | Что поддерживается |
| :--- | :--- | :--- |
| Диаграмма классов | `class` | Вложенные пакеты, `Class`, `Interface`, `Enumeration`, `DataType`, `PrimitiveType`, `Signal`, `AssociationClass`, шаблоны `<T>`, модификаторы, все UML-связи + `<<import>>`/`<<merge>>` |
| ER-диаграмма (БД) | `erd` | Концептуальная / логическая / физическая `DBTable`, составные PK, `DEFAULT`/`CHECK`/`IDENTITY`, `DBIndex`, `DBTrigger`, `DBView`, `Stored Procedures`, `DBSequence`, identifying/non-identifying FK, `ON DELETE`/`ON UPDATE` |
| Диаграмма прецедентов | `use_case` | Акторы, System Boundary, прецеденты, Association, `<<Include>>`, `<<Extend>>` с именованными `extension points`, Generalization |
| Диаграмма состояний | `state` | Все 14 типов UML 2.5: Initial, State (`entry`/`do`/`exit`), составные/Region, Choice, Junction, Fork, Join, `H`/`H*`, Entry/Exit Points, Submachine, Terminate, Final, `trigger [guard] / effect` |
| Диаграмма активности | `activity` | Дорожки (`ActivityPartition`), Initial, Action, CallBehavior, SendSignal, AcceptEvent, Timer, Decision, Merge, Fork, Join, ObjectNode, DataStore, CentralBuffer, Final, FlowFinal |
| Диаграмма развёртывания | `deployment` | Уровневые `Node`, `<<device>>`, `<<executionEnvironment>>`, `DeploymentSpecification`, артефакты `<<artifact>>` и `Component`, каналы с протоколами |
| Диаграмма компонентов | `component` | Вложенные пакеты, компоненты, артефакты, стереотипы, порты, нативные интерфейсы Ball & Socket, Realization, Usage (`<<use>>`), Dependency, Association |
| Диаграмма последовательности | `sequence` | Линии жизни акторов/объектов, Sync/Async/Return/Self/Create/Destroy вызовы, все 12 операторов `CombinedFragment` (`alt`, `opt`, `loop`, `par`, `break`, `critical`, `neg`, `assert`, `strict`, `seq`, `ignore`, `consider`) |
| Object, Package, Composite Structure, Communication, Interaction Overview, Timing, Profile, DFD | `object`, `package`, `composite_structure`, `communication`, `interaction_overview`, `timing`, `profile`, `dfd` | Полное покрытие структурных и поведенческих диаграмм UML 2.5 + Data Flow Diagrams (Yourdon / Gane & Sarson) |

### 2. Business Design (8 нативных семейств)

| Диаграмма | `diagram_type` | Нативные элементы VP и раскладка |
| :--- | :--- | :--- |
| BPMN 2.0 | `bpmn` | Горизонтальные Pool (включая Black-Box) и Lane, 9 типов задач (`user`, `service`, `script`, `business_rule`, `send`, `receive`, `manual`, `call_activity`, `subprocess`), 11 триггеров/результатов событий, 5 шлюзов (`xor`, `and`, `or`, `event_xor`, `complex`), DataObject/DataStore, `SequenceFlow` (default/условный), `MessageFlow`, `DataAssociation` |
| ArchiMate 3.x и VSM | `archimate`, `vsm` | Все **79** элементов ArchiMate по слоям Motivation, Strategy, Business, Application, Technology/Physical, Implementation + все **12** связей + стандартная палитра слоёв и метрики Value Stream Mapping |
| EPC | `epc` | `Event`, `Function`, операторы `AND`/`OR`/`XOR`, `OrgUnit`, `Role`, `System`, `InfoResource`, `ProcessPath` с проверкой чередования `Event ↔ Function` |
| Process Map | `process_map` | Горизонтальные цепочки процессов Management / Core / Support (`PMProcess`, `PMProcessLink`) |
| Organization Chart | `org_chart` | `OCUnit` (отделы, должности, роли), `OCLine`, сбалансированное дерево сверху вниз с проверкой циклов |
| Decision Model | `decision_model` | `BusinessDecision`, `RuleFamily` (условия и выводы), `Influence`, `DecisionRuleFamilyRelationship` |
| Decision Table | `decision_table` | Нативная матрица `DTBDecisionTable` со строками условий (`Condition`), действий (`Action`) и правилами (`Rule`) |
| Business Motivation Model и Rules | `bmm`, `business_rules` | Все 33 элемента `BMM*` (`Vision`, `Mission`, `Goal`, `Objective`, `Strategy`, `Tactic`, `BusinessPolicy`, `Influencer`, `Assessment`, `Risk`, `Reward`) + карточки `BusinessRule` |

---

## Примеры диаграмм

Нативный экспорт прямо из **Visual Paradigm 16.2** (без ручной доработки) — **ER-диаграмма (PostgreSQL)**, **Use Case**, **ArchiMate 3.x (Business Design)** и **SoaML Services Architecture**:

<div align="center">
  <img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/showcase.png" alt="Примеры диаграмм Visual Paradigm: ER-диаграмма, Use Case, ArchiMate 3.x, SoaML" width="880">
</div>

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

#### Вариант Б: установка из исходников

<details>
<summary>Клонировать репозиторий и установить или пересобрать плагин локально</summary>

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

Или пересобрать из Java-исходников на Windows (скрипт сам найдёт установленный VP и JDK):

```cmd
install_plugin.bat
```

</details>

### 2. Включить Live Sync в Visual Paradigm

1. Перезапусти Visual Paradigm после установки плагина.
2. Открой вкладку **MCP** в верхней панели Visual Paradigm.
3. Нажми **Connect**. Кнопка `Connect` станет неактивной, а локальный мост поднимется на `http://127.0.0.1:19842`.
4. *(По желанию)* Нажми **Vision: OFF**, чтобы переключить в **Vision: ON** (синий глаз с зелёной галочкой), если хочешь, чтобы ассистент визуально смотрел на готовые диаграммы как PNG.

Проверить, что всё подключено, можно из терминала:

```bash
uvx mcp-visual-paradigm status
```

---

## Подключение к клиентам

Добавь блок `visual-paradigm` в конфиг твоего MCP-клиента и перезапусти клиент.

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

Файл `.cursor/mcp.json` в проекте (или Cursor Settings -> MCP -> Add new global MCP server):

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

Добавь тот же блок в `.vscode/mcp.json`, `mcp_config.json` или `.agents/mcp_config.json`:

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
<summary>Запуск из локального клона репозитория вместо <code>uvx</code></summary>

Подставь свой путь вместо `C:\\path\\to\\mcp-visual-paradigm` (или `/path/to/mcp-visual-paradigm` на macOS/Linux):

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

После подключения можно писать ассистенту напрямую:

- *«Прочитай `spec.docx` и построй в Visual Paradigm BPMN 2.0 процесс, Use Case и ER-диаграмму под PostgreSQL.»*
- *«Построй 5-слойную диаграмму ArchiMate 3.x для интернет-магазина — от бизнес-целей до Kubernetes и PostgreSQL.»*
- *«Просканируй `./src` и сгенерируй диаграмму классов и диаграмму компонентов, не загружая все файлы в чат.»*
- *«Сделай оргструктуру компании (Organization Chart) и таблицу решений (Decision Table) для скидок по заказам.»*
- *«Посмотри на открытую в Visual Paradigm ER-диаграмму, запомни мой стиль именования и оформления для будущих диаграмм.»*
- *«Прочитай открытую ER-диаграмму из Visual Paradigm и сгенерируй SQL-миграции PostgreSQL и модели Pydantic.»*
- *«Какие диаграммы и компоненты затронет изменение сущности `Order`?»*

---

## Как это устроено

### Два компонента

1. **Python MCP-сервер (`main.py` / `cli.py`)**: общается с AI-клиентом по MCP `stdio`, парсит компактный однострочный DSL для System Design и Business Design, запускает линтеры и авто-раскладки без наложений, сканирует локальные репозитории и ведёт память проекта.
2. **Java-плагин для Visual Paradigm (`plugin/`)**: поднимает лёгкий локальный HTTP-сервер на `127.0.0.1:19842` внутри JVM Visual Paradigm. Поддерживает `/health`, `/catalog`, `/project`, `/render`, `/patch`, `/layout`, `/import` и `/export_image`.

### Автоматическая проверка геометрии и AI Vision

После каждого рендера или перекладки плагин проверяет геометрию диаграммы и возвращает счётчики `overlaps`, `out_of_parent` и размеры холста прямо в текстовом ответе — это ловит косяки раскладки без расхода токенов на картинки.

Если нужна ещё и визуальная проверка, переключи кнопку **Vision: OFF** во вкладке `MCP` на **Vision: ON**. Плагин выгрузит диаграмму через нативный `exportDiagramAsImage` (работает даже когда окно VP свёрнуто), сожмёт PNG максимум до `1024px` по ширине и вернёт его как MCP `ImageContent`.

### Граф проекта и память стиля

Оба файла памяти лежат локально в обычном читаемом JSON (папка `.vp-mcp/` добавлена в `.gitignore`):

- `.vp-mcp/architecture_graph.json` — хранит сущности по всем диаграммам, историю изменений (`valid_from` / `valid_until`), междаиграммные связи, трекер задач, сохранённые решения и детектор ручных правок в VP.
- `~/.vp-mcp/style_profile.json` — запоминает язык, SQL-диалект, стиль стрелок, раскладку пакетов, детализацию и личные правила. Можно задать вручную или выучить с открытой диаграммы через `project_memory(action="learn_style")`.

---

## Справочник

### CLI-команды

```bash
uvx mcp-visual-paradigm                  # Запустить MCP stdio сервер (по умолчанию)
uvx mcp-visual-paradigm install-plugin   # Установить универсальный плагин VP
uvx mcp-visual-paradigm uninstall-plugin # Удалить плагин VP
uvx mcp-visual-paradigm status           # Проверить установку плагина и Live Sync
uvx mcp-visual-paradigm --version        # Показать версию
```

### MCP-инструменты (10)

| Инструмент | Назначение |
| :--- | :--- |
| `build_diagram` | Построить любую из **24** нативных диаграмм System/Business Design, `batch` или `raw` (любую из 93 диаграмм VP) и отрендерить напрямую в VP (с сохранением ручной раскладки при `preserve_layout=true`, либо в XMI оффлайн). |
| `patch_diagram` | Точечные правки модели (`add_attribute`, `add_method`, `add_column`, `add_relation`, `add_note`, `set_doc`, `remove`, `clear`, `undo`) или живой патчинг в VP (`set_style`, `set_diagram_style`, `set_property`, `add_stereotype`, `set_tagged_value`, `add_element`, `delete_element`). |
| `vp_catalog` | Поиск по живому каталогу OpenAPI Visual Paradigm (93 типа диаграмм, 1 318 типов моделей, 544 типа фигур) и просмотр сеттеров любого класса VP. |
| `scan_codebase` | Локальный парсинг Python, C#, TypeScript/JS, Prisma и SQL в диаграммы `class`, `erd` или `component`. |
| `project_memory` | Работа с графом проекта (`summary`, `query`, `impact`, `remember`, `tasks`, `timeline`, `sync_vp`, `clear`) и профилем стиля (`set_style`, `learn_style`). |
| `inspect_project` | Инспекция модели в памяти и/или открытых диаграмм VP (`detailed=True`, `include_styles=True` возвращают колонки, методы, связи, стили и аудит геометрии). |
| `layout_diagram` | Перезапуск раскладки VP (`auto`, `hierarchical`, `orthogonal`, `tree`, `organic`, `route_only`) и стиля стрелок (`rectilinear`, `straight`, `curved`). |
| `export_diagram` | Отправка в VP (`live`), экспорт в OMG XMI 2.1 (`xmi`) или экспорт картинки (`png`, с опцией `return_image` или тумблером AI Vision). |
| `read_requirements` | Чтение файлов ТЗ (`.docx`, `.md`, `.txt`, `.json`) в чистый Markdown. |
| `get_blueprint` | Эталонная спецификация для любого типа диаграммы System Design или Business Design. |

### Ресурсы и промпты MCP

- **Ресурсы**: `vp://dsl-guide` (шпаргалка по однострочному DSL), `vp://styling-guide` (1-в-1 стили и сырые элементы VP), `vp://style-profile` (профиль стиля), `vp://architecture-graph` (граф проекта), `vp://work-log` (задачи и таймлайн).
- **Промпты**: `spec_to_architecture`, `code_to_diagrams`, `vp_to_code`, `audit_diagram`.

<details>
<summary>Примеры компактного однострочного DSL</summary>

**BPMN 2.0**
```json
{
  "pools": [
    "Customer [blackbox]",
    {"name": "Company", "lanes": ["Sales", "Warehouse"]}
  ],
  "nodes": [
    "Order Received [start:message] @Sales",
    "Validate Order [service] @Sales",
    "In Stock? [xor] @Sales",
    "Pack & Ship [user] @Warehouse",
    "Notify Backorder [send] @Sales",
    "Order Shipped [end:message] @Warehouse"
  ],
  "flows": [
    "Customer ==> Order Received : Order Request",
    "Order Received -> Validate Order -> In Stock?",
    "In Stock? -> Pack & Ship [yes]",
    "In Stock? -> Notify Backorder [no / default]",
    "Pack & Ship -> Order Shipped ==> Customer : Tracking"
  ]
}
```

**ArchiMate 3.x**
```json
{
  "elements": [
    "Fast Fulfillment [Goal]",
    "Order Capability [Capability]",
    "Customer [BusinessActor]",
    "Fulfill Order [BusinessProcess]",
    "Order API [ApplicationService]",
    "Order Service [ApplicationComponent]",
    "PostgreSQL 16 [SystemSoftware]"
  ],
  "relations": [
    "Order Capability --|> Fast Fulfillment [Realization]",
    "Fulfill Order --|> Order Capability [Realization]",
    "Order API -> Fulfill Order [Serving]",
    "Order Service --|> Order API [Realization]",
    "PostgreSQL 16 -> Order Service [Serving]"
  ]
}
```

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
      "columns": ["id: int4 PK", "user_id: int4 FK NOT NULL", "total_amount: numeric(12, 2) NOT NULL"]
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

</details>

---

## Частые проблемы

- **Плагин не появился в Visual Paradigm**: обязательно полностью перезапусти Visual Paradigm после `install-plugin`. Проверь наличие `plugin.xml` и `lib/mcp-plugin.jar` в `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm` (Windows) или соответствующей папке на macOS/Linux.
- **Нет связи с мостом `127.0.0.1:19842`**: открой вкладку **MCP** в Visual Paradigm и нажми **Connect**. Можно проверить прямо в браузере по адресу `http://127.0.0.1:19842/health`. Если порт `19842` занят, задай переменную `VP_MCP_PORT` для Visual Paradigm и MCP-клиента.
- **Изменения после обновления плагина не применились**: Visual Paradigm держит JAR плагина в памяти JVM до закрытия. После обновления всегда перезапускай Visual Paradigm.
- **Новые стрелки вручную рисуются под 90°**: сгенерированные диаграммы выставляют стиль `Rectilinear` на уровне диаграммы (остальные диаграммы не затрагиваются). Вернуть прямые стрелки можно правой кнопкой по фону → `Connectors -> Style -> Oblique`.
- **Работа без запущенного Visual Paradigm**: просто оставь VP закрытым — `build_diagram` сам сохранит `.xmi` файл для последующего импорта через `Project -> Import -> XMI...`.

---

## Лицензия

MIT — см. [LICENSE](LICENSE).

<!-- mcp-name: io.github.Larom4ik/mcp-visual-paradigm -->
