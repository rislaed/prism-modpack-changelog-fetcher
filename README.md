# Prism Modpack Changelog Fetcher

Утилита для поиска обновлений модов сборки Minecraft на Modrinth, скачивания актуальных файлов модов и зависимостей, а также генерации отчета с промежуточными ченджлогами.

## Структура вывода

Для каждого запуска создается отдельная подпапка с именем модпака и временем запуска:

```txt
prism-modpack-updater/
├── Create- Aeronautics S2 (2026-11-15 01-11)/
│   ├── README.md           # Полные ченджлоги всех промежуточных версий
│   ├── OVERVIEW.md         # Сжатый дайджест по физике Sable/Aeronautics и геймплею
│   ├── *.jar               # Загруженные файлы обновлений (72 шт.)
│   └── *.jar               # Загруженные файлы новых зависимостей (5 шт.)
├── OVERVIEW_RULES.md       # Закрепленные правила формирования OVERVIEW.md
├── generate_overview.py    # Скрипт генерации дайджеста
├── updater.py              # Основной модуль поиска, загрузки и отчетов
├── run.ps1                 # Скрипт запуска для PowerShell
└── README.md
```

## Возможности

- **Полная совместимость с экосистемой Prism / Pinecone**: работает через Modrinth API v2 по SHA-512 хэшам (`/version_files` и `/version_files/update`).
- **Сквозные ченджлоги**: собирает все версии от актуальной до текущей (не включая установленную).
- **Скачивание файлов**: загружает актуальные `.jar` файлы и проверяет их SHA-512 контрольные суммы.
- **Разрешение зависимостей**: автоматически анализирует `dependencies` каждой обновленной версии, находит новые `required` зависимости, отсутствующие в модпаке, и скачивает их.
- **Работа без API-ключа**: Modrinth API предоставляет доступ к публичным эндпоинтам без обязательной авторизации.

## Формат ченджлогов в README.md

```markdown
## [Furniture] Create/Sable Compat (4.8.42 -> 5.0)

[ссылка на версию на модристе](https://modrinth.com/mod/createfurnitureseats/version/5.0)

### 5.0

#### new compats

- cozy home
- redecorate
- charta
- create: additional logistics
- unusual furniture
- mr crayfish electricity system now works in sub-levels

### 4.8.43

...
```

## Использование

### Запуск через PowerShell

```powershell
.\run.ps1
```

Либо с параметрами:

```powershell
.\run.ps1 -Instance "C:\Users\RislaeD\AppData\Roaming\ElyPrismLauncher\instances\Create- Aeronautics S2" -Channel "release"
```

### Запуск напрямую через Python

```powershell
python updater.py
```

Ключи запуска:

- `-i, --instance`: путь к папке экземпляра (по умолчанию инстанс `Create- Aeronautics S2`).
- `-o, --output-dir`: корневая папка, в которой создается подпапка с отчетом и модами.
- `-c, --channel`: канал релизов (`release`, `beta`, `alpha`, `all`, по умолчанию: `release`).
- `--skip-download`: только сформировать `README.md` без скачивания `.jar` файлов.
- `--include-disabled`: проверять также отключенные моды (`.jar.disabled`).
- `--loader`: принудительно задать загрузчик (`neoforge`, `forge`, `fabric`, `quilt`).
- `--game-version`: принудительно задать версию Minecraft (например, `1.21.1`).
