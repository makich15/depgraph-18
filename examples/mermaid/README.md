# Демонстрация Mermaid для трёх пакетов

Тестовый репозиторий: `examples/visualization_graph.txt`.

## Пакет A

```mermaid
flowchart TD
    node_0["A"]
    node_1["B"]
    node_2["D"]
    node_3["G"]
    node_4["E"]
    node_5["C"]
    node_6["F"]
    node_0 --> node_1
    node_0 --> node_5
    node_1 --> node_2
    node_1 --> node_4
    node_2 --> node_3
    node_4 --> node_3
    node_5 --> node_4
    node_5 --> node_6
    node_6 --> node_3
```

## Пакет B

```mermaid
flowchart TD
    node_0["B"]
    node_1["D"]
    node_2["G"]
    node_3["E"]
    node_0 --> node_1
    node_0 --> node_3
    node_1 --> node_2
    node_3 --> node_2
```

## Пакет C

```mermaid
flowchart TD
    node_0["C"]
    node_1["E"]
    node_2["G"]
    node_3["F"]
    node_0 --> node_1
    node_0 --> node_3
    node_1 --> node_2
    node_3 --> node_2
```
