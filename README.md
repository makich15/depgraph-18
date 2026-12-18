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
|`--version`|Версия пакета; В реальном режиме NuGet параметр обязателен. В тестовом режиме может быть опущен.|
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
python -m depgraph --package Newtonsoft.Json --repo https://api.nuget.org/v3/index.json --test-mode false --version 13.0.3 --max-depth 2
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
python -m depgraph --package A --repo examples/graph.txt --test-mode true --max-depth 0 --filter ""
```

Пример обнаружения цикла:

```powershell
python -m depgraph --package A --repo examples/graph_cycle.txt --test-mode true
```

В реальном режиме укажите точную версию корневого пакета:

```powershell
python -m depgraph --package Newtonsoft.Json `
  --repo https://api.nuget.org/v3/index.json --test-mode false `
  --version 13.0.3 --max-depth 3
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

### Сравнение со штатным инструментом NuGet

В проект добавлен файл `comparison/NewtonsoftJsonComparison.csproj`.
Он задаёт контрольный проект .NET 8 с прямой ссылкой на
`Newtonsoft.Json` версии `13.0.3`. При установленном .NET SDK сравнение
выполняется штатной командой NuGet через .NET CLI:

```powershell
dotnet restore comparison/NewtonsoftJsonComparison.csproj
# .NET 9 SDK и старше:
dotnet list comparison/NewtonsoftJsonComparison.csproj package --include-transitive
# .NET 10 SDK и новее:
dotnet package list --project comparison/NewtonsoftJsonComparison.csproj `
  --include-transitive
```

Команда `dotnet list ... package --include-transitive` показывает прямые и
транзитивные пакеты, разрешённые NuGet для целевой платформы контрольного
проекта. Сопоставлять следует ID пакетов из этого списка с узлами нашего
графа. Наша программа показывает направленные связи из метаданных `.nuspec`,
тогда как штатный вывод CLI является списком уже разрешённых пакетов проекта.

Полного совпадения во всех случаях ожидать нельзя по следующим причинам:

1. Наша реализация объединяет группы зависимостей всех `targetFramework`,
поскольку параметры варианта 18 не содержат выбора платформы. Контрольный
проект .NET 8 разрешает зависимости только для совместимой платформы.
2. NuGet Restore применяет правила разрешения конфликтующих ограничений
версий и выдаёт одну разрешённую версию пакета для проекта. Наш учебный
обход выбирает версию при первом обнаружении пакета и не заменяет полный
механизм Restore.
3. NuGet CLI показывает плоский список пакетов проекта с выбранными версиями,
а DepGraph сохраняет структуру рёбер «пакет → зависимость». Поэтому список
может совпадать по пакетам, но сам по себе не передаёт все родительские
связи графа.

Сравнение зависит от установленного .NET SDK и доступности NuGet. Если SDK
не установлен, можно проверить Mermaid-генерацию на локальном тестовом графе;
для сравнения со штатным CLI потребуется установить .NET SDK и выполнить
две команды выше. Внешние Python-пакеты для визуализации или получения
зависимостей не используются.

Документация Microsoft:

* NuGet dependency resolution:
https://learn.microsoft.com/en-us/nuget/concepts/dependency-resolution
* `dotnet list package`:
https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-package-list
* NuGet dependency groups and target frameworks:
https://learn.microsoft.com/en-us/nuget/reference/nuspec



## Сравнение со штатными средствами NuGet



Для проверки корректности построения графа зависимостей

проведено сравнение с официальными инструментами .NET SDK.



Проверяемый пакет:

- Имя: Newtonsoft.Json

- Версия: 13.0.3

- Целевая платформа: .NETStandard 1.3



Использованные команды:



```powershell

dotnet restore comparison/NewtonsoftJsonComparison.csproj



dotnet package list --project comparison/NewtonsoftJsonComparison.csproj --include-transitive



dotnet nuget why comparison/NewtonsoftJsonComparison.csproj Microsoft.CSharp --framework netstandard1.3



dotnet nuget why comparison/NewtonsoftJsonComparison.csproj `
  System.Runtime.Serialization.Formatters --framework netstandard1.3

```



Результаты проверки подтвердили следующие зависимости:



- Newtonsoft.Json -> Microsoft.CSharp (4.3.0)

- Newtonsoft.Json -> System.Runtime.Serialization.Formatters (4.3.0)



### Объяснение возможных расхождений



Разработанный инструмент анализирует группы зависимостей
из NuGet-метаданных для разных целевых платформ.



Штатный NuGet выполняет восстановление зависимостей
для конкретной целевой платформы и разрешает версии
с учетом её совместимости.



Поэтому количество пакетов и связей в графах может
отличаться.



Кроме того, NuGet может автоматически добавлять
пакеты, необходимые целевой платформе.



Таким образом, различия в результатах связаны
с особенностями выбора целевой платформы и
разрешения зависимостей.

