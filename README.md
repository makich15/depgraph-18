# DepGraph 18 — визуализатор зависимостей NuGet

Практическая работа № 2 по дисциплине «Конфигурационное управление».
Вариант 18. Реализация на Python, стандартная библиотека.

## Назначение

Проект предназначен для получения и анализа графа зависимостей
пакетов NuGet. Программа получает метаданные через NuGet V3, строит
граф зависимостей и поддерживает тестовый граф из текстового файла.
Текущая версия реализует все пять этапов.

## Этапы разработки

1. CLI-конфигурация и обработка ошибок.
2. Получение прямых зависимостей из NuGet V3.
3. Рекурсивный DFS, ограничение глубины, фильтр, циклы и тестовый граф.
4. Поиск обратных зависимостей в тестовом графе.
5. Генерация Mermaid-описания и демонстрационные примеры.

## Требования

* Python 3.10 или новее.
* Внешние Python-пакеты не требуются.
* Для реального режима нужен доступ к выбранному NuGet-источнику.

## Параметры командной строки

|Параметр|Назначение|
|-|-|
|`--package`|Имя анализируемого пакета.|
|`--repo`|URL NuGet V3 или путь к тестовому файлу.|
|`--test-mode`|`true` для тестового файла, иначе `false`.|
|`--version`|Версия пакета; обязательна в реальном режиме NuGet.|
|`--max-depth`|Максимальная глубина; `0` означает без ограничения.|
|`--filter`|Подстрока, по которой исключаются пакеты.|
|`--reverse`|Построить обратный граф (доступно в тестовом режиме).|
|`--mermaid-output`|Сохранить Mermaid-диаграмму в указанный `.mmd` файл.|

В тестовом режиме `--repo` должен указывать на существующий файл.
В реальном режиме параметр `--repo` должен быть HTTP(S)-URL.

## Запуск

Из корневой папки проекта:

```powershell
$env:PYTHONPATH = "src"
python -m depgraph --package Newtonsoft.Json --repo https://api.nuget.org/v3/index.json `
  --test-mode false --version 13.0.3 --max-depth 2
```

Тестовый режим с локальным графом:

```powershell
python -m depgraph --package A --repo examples/graph.txt --test-mode true
```

Ограничение глубины и фильтр в тестовом режиме:

```powershell
python -m depgraph --package A --repo examples/graph.txt --test-mode true --max-depth 2 --filter E
```

При запуске этапа 1 программа печатает все параметры в формате
`ключ=значение`. Некорректные значения приводят к понятному сообщению
об ошибке и ненулевому коду возврата.

## Запуск тестов

Windows PowerShell или CMD:

```powershell
.\run.bat
```

Linux и macOS:

```sh
./run.sh
```

Либо напрямую:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```


## Основные функции программы

- `depgraph.cli.build_parser()` создаёт CLI-парсер, а `depgraph.cli.main()`
  запускает обработку параметров и вывод результата.
- `depgraph.config.parse_bool()` и функции `validate_*()` проверяют
  настройки; `make_settings()` создаёт объект `Settings`,
  `format_settings()` печатает параметры в формате ключ-значение.
- `NuGetClient.get_direct_dependencies()` получает прямые зависимости
  выбранной версии; `get_available_versions()` и `resolve_version()`
  используются при обходе транзитивных зависимостей.
  `parse_manifest()` разбирает `.nuspec`, `select_version()` и
  `normalize_version()` обрабатывают версии и диапазоны.
- `parse_test_graph()` и `load_test_graph()` читают тестовый граф.
  `build_graph()` строит граф рекурсивным DFS; `build_test_graph()` и
  `build_nuget_graph()` задают источники зависимостей.
  `build_reverse_test_graph()` строит обратный граф.
  `format_graph()` и `format_reverse_graph()` готовят текстовый вывод.
- `format_mermaid()` создаёт диаграмму Mermaid, а `save_mermaid()`
  записывает её в UTF-8-файл.

## Структура

```text
.
├── README.md
├── .gitignore
├── run.bat
├── run.sh
├── src/depgraph/
├── tests/
├── examples/
└── comparison/
```

## Этап 2. Получение прямых зависимостей NuGet

На втором этапе приложение получает манифест `.nuspec` выбранной версии
пакета через NuGet V3. Используется только стандартная библиотека Python:
`urllib`, `json` и `xml.etree.ElementTree`. Менеджеры пакетов и сторонние
Python-библиотеки для извлечения зависимостей не используются.

В реальном режиме версия обязательна. Пример для Newtonsoft.Json:

```powershell
$env:PYTHONPATH = "src"
python -m depgraph --package Newtonsoft.Json `
  --repo https://api.nuget.org/v3/index.json --test-mode false `
  --version 13.0.3 --max-depth 3 --filter Test
```

Приложение загружает service index NuGet V3, находит ресурс
`PackageBaseAddress/3.0.0`, скачивает манифест выбранной версии и выводит
прямые зависимости. Для зависимостей, сгруппированных по целевым платформам,
выводится имя `targetFramework` каждой группы. Поэтому зависимости разных
групп могут присутствовать в общем выводе одновременно.

Сетевые запросы выполняются стандартным HTTP-клиентом Python с тайм-аутом
60 секунд. Временные сетевые ошибки и ответы HTTP 429/5xx повторяются
до трех попыток с короткой задержкой. Постоянные ошибки HTTP, недоступность
источника, неверный JSON и некорректный XML преобразуются в сообщения CLI.

Тесты этапа 2 не обращаются к сети: ответы NuGet эмулируются в модульных
тестах, поэтому набор тестов воспроизводим и не зависит от доступности
nuget.org.

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

## Этап 3. Построение транзитивного графа

На третьем этапе реализован рекурсивный обход DFS. В реальном режиме
программа загружает манифесты NuGet для транзитивных зависимостей. Версии
зависимых пакетов выбираются из списка NuGet Flat Container с учетом
распространенных форм диапазонов версий: минимальная версия, точная версия,
интервал и плавающий префикс.

Параметр `--max-depth` ограничивает глубину: значение `0` означает обход
без ограничения, `1` включает только непосредственные зависимости.
Параметр `--filter` исключает из графа пакеты, имя которых содержит заданную
подстроку без учета регистра. Повторные узлы не обходятся бесконечно, а
обратные ребра активного пути регистрируются как циклы.

В тестовом режиме `--repo` указывает на UTF-8-файл списка смежности.
Идентификаторы тестовых пакетов должны состоять из заглавных латинских
букв. Формат строки: `A: B C`; строка `D:` объявляет пакет без зависимостей.
Пустые строки и комментарии с `#` игнорируются. Примеры находятся в
`examples/graph.txt` и `examples/graph_cycle.txt`.

Пример тестового обхода:

```powershell
$env:PYTHONPATH = "src"
python -m depgraph --package A --repo examples/graph.txt `
  --test-mode true --max-depth 0 --filter ""
```

Пример обнаружения цикла:

```powershell
python -m depgraph --package A --repo examples/graph_cycle.txt --test-mode true
```

В реальном режиме укажите точную версию корневого пакета:

```powershell
python -m depgraph --package Newtonsoft.Json `
  --repo https://api.nuget.org/v3/index.json --test-mode false `
  --version 13.0.3 --max-depth 2
```

Зависимости разных `targetFramework` объединяются в один граф, поскольку
вариант 18 не задает отдельного параметра выбора платформы. Для одного
идентификатора пакета при повторных ссылках используется первая выбранная
версия в рамках текущего обхода. Для обычных диапазонов выбирается минимальная
подходящая стабильная версия; для плавающих диапазонов выбирается максимальная
подходящая стабильная версия. Это соответствует базовым правилам NuGet, но не
заменяет полный алгоритм restore с согласованием всех конфликтующих ограничений.

Все тесты запускаются командой `run.bat` в Windows или `run.sh` в Linux.
Тесты обхода используют локальные графы и не требуют сетевого доступа.



## Этап 4. Обратные зависимости

На четвертом этапе добавлен флаг `--reverse`. В тестовом режиме он
строит обратный граф: если `A: B`, то пакет `A` является обратной
зависимостью пакета `B`. Затем к обратному графу применяется тот же
рекурсивный DFS, который был реализован на этапе 3. Поддерживаются
ограничение глубины, фильтр и обнаружение циклов.

Пример тестового репозитория `examples/reverse_demo.txt`:

```text
A: B C
B: D
C: D E
D: F
E: F
F:
```

Показать прямых и транзитивных зависимых для пакета `D`:

```powershell
$env:PYTHONPATH = "src"
python -m depgraph --package D --repo examples/reverse_demo.txt --test-mode true --reverse
```

Ограничить поиск одним уровнем:

```powershell
python -m depgraph --package D --repo examples/reverse_demo.txt --test-mode true --reverse --max-depth 1
```

Исключить пакеты с буквой `A` в имени:

```powershell
python -m depgraph --package D --repo examples/reverse_demo.txt --test-mode true --reverse --filter A
```

**Ограничение NuGet:** флаг `--reverse` в этой версии доступен для
тестового графа. NuGet V3 Search API предназначен для поиска пакетов
по поисковому запросу и метаданным, а не для получения полного списка
пакетов, зависящих от указанного ID. Поэтому проект не выдаёт
неполный или предположительный список обратных зависимостей для
реального NuGet-источника.

Официальное описание NuGet Search API:   
https://learn.microsoft.com/en-us/nuget/api/search-query-service-resource

## Этап 5. Визуализация Mermaid

Пятый этап добавляет генерацию текстовой диаграммы Mermaid. После построения
обычного или обратного графа CLI печатает блок `Mermaid diagram` с описанием
`flowchart TD`. Узлам назначаются безопасные технические идентификаторы,
а в подписи сохраняются реальные ID NuGet-пакетов. Общие зависимости
объявляются один раз, а циклические связи выводятся как обычные рёбра.

Необязательный параметр `--mermaid-output` сохраняет то же описание
в UTF-8-файл `.mmd`:

```powershell
python -m depgraph --package A --repo examples/visualization_graph.txt `
  --test-mode true --mermaid-output build/package-a.mmd
```

### Три демонстрационных пакета

Файл `examples/visualization_graph.txt` содержит общий тестовый репозиторий.
Для демонстрации визуализации используются три разных корневых пакета:

```powershell
python -m depgraph --package A --repo examples/visualization_graph.txt `
  --test-mode true --mermaid-output build/package-a.mmd
python -m depgraph --package B --repo examples/visualization_graph.txt `
  --test-mode true --mermaid-output build/package-b.mmd
python -m depgraph --package C --repo examples/visualization_graph.txt `
  --test-mode true --mermaid-output build/package-c.mmd
```

Сохранённые демонстрационные диаграммы находятся в каталоге
`examples/mermaid/`: `package-a.mmd`, `package-b.mmd` и `package-c.mmd`.
В `examples/mermaid/README.md` те же три диаграммы показаны в Mermaid-блоках,
которые GitHub отображает как схемы. Файлы `.mmd` можно открыть в редакторе Mermaid.

### Сравнение со штатными средствами NuGet

Для проверки добавлен контрольный проект
`comparison/NewtonsoftJsonComparison.csproj` с пакетом
`Newtonsoft.Json` версии `13.0.3`. Целевая платформа проекта —
`.NETStandard 1.3`: она позволяет увидеть группу зависимостей пакета,
характерную для этой платформы. SDK может предупредить, что старые версии
.NET Standard не рекомендуются для новых приложений; здесь платформа выбрана
именно для демонстрации соответствующей группы метаданных.

Команды для сравнения:

```powershell
dotnet restore comparison/NewtonsoftJsonComparison.csproj
dotnet package list --project comparison/NewtonsoftJsonComparison.csproj `
  --include-transitive
dotnet nuget why comparison/NewtonsoftJsonComparison.csproj Microsoft.CSharp `
  --framework netstandard1.3
dotnet nuget why comparison/NewtonsoftJsonComparison.csproj `
  System.Runtime.Serialization.Formatters --framework netstandard1.3
```

В контрольном запуске NuGet показал прямую ссылку на
`Newtonsoft.Json 13.0.3` и автоматически добавленную `NETStandard.Library`.
Команды `dotnet nuget why` подтвердили цепочки:

- `Newtonsoft.Json 13.0.3` → `Microsoft.CSharp 4.3.0`;
- `Newtonsoft.Json 13.0.3` → `System.Runtime.Serialization.Formatters 4.3.0`.

Полного совпадения со всем графом DepGraph ожидать нельзя:

1. DepGraph объединяет группы зависимостей разных `targetFramework`, потому
   что вариант 18 не предусматривает параметр выбора целевой платформы.
   NuGet Restore разрешает зависимости для конкретной платформы проекта.
2. NuGet Restore согласует ограничения версий и выбирает разрешённые версии.
   Учебный обход DepGraph использует собственное упрощённое разрешение версий
   и выбирает версию при первом обнаружении пакета.
3. `dotnet package list` показывает плоский список разрешённых пакетов,
   а DepGraph строит направленные рёбра «пакет → зависимость».
   Команда `dotnet nuget why` дополнительно показывает отдельные цепочки.

Сравнение выполняется при установленном .NET SDK и доступном NuGet.
Основная Python-программа не использует .NET SDK или сторонние Python-библиотеки
для получения метаданных: NuGet V3 запрашивается стандартной библиотекой
`urllib`, а манифест `.nuspec` разбирается через `xml.etree.ElementTree`.

Документация Microsoft:

- NuGet dependency resolution:
  https://learn.microsoft.com/en-us/nuget/concepts/dependency-resolution
- `dotnet package list`:
  https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-package-list
- NuGet dependency groups and target frameworks:
  https://learn.microsoft.com/en-us/nuget/reference/nuspec
