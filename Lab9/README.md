# ЛР9 — Графова база знань у Neo4j

ЛР9 продовжує предметну область міської мобільності з ЛР6–ЛР8. Граф LPG імпортує перевірені зв'язки карти v2, класи та індивіди ABox/GTFS, а далі виконує Cypher-запити, GDS PageRank/Louvain і зіставлення з SPARQL та text-to-Cypher.

## Структура

```text
data/       CSV вузлів і зв'язків для LOAD CSV
docs/       graph_schema.png, CQ mapping, звіти Cypher/GDS/SPARQL/text-to-Cypher
import/     Cypher для обмежень, індексів, LOAD CSV/MERGE та перевірки
queries/    15 запитів Cypher, включно з двома аналізами впливу та shortestPath
results/    машинні метрики, профілі, результати виконання
claims/     claims.csv і summary.md
llm_log/    prompt, сирий text-to-Cypher вихід, рішення та session log
tests/      12 питань text-to-Cypher з очікуваними відповідями
scripts/    відтворюваний експорт, імпорт, запити, GDS, вимірювання та звіт
```

## Залежності та запуск

- Neo4j Desktop 2; Neo4j 5.26.1 (у роботі — Enterprise evaluation instance `lab9`);
- APOC Core 5.26.1 для динамічних міток/типів під час `LOAD CSV`;
- Neo4j Graph Data Science 2.20.0 для PageRank і Louvain;
- Java 21 (Desktop runtime), Python 3.14; залежності Python — `requirements.txt`;
- Apache Jena Fuseki 4.10.0 для R5 SPARQL-порівняння (локальний endpoint 3030).

У Neo4j Desktop додати сумісні APOC Core та GDS-плагіни для DBMS 5.26.1. Для локального навчального DBMS дозволити процедури `gds.*` і `apoc.*` через `dbms.security.procedures.unrestricted`; перезапустити DBMS. Не переносити конфігурацію або пароль у git.

З кореня репозиторію:

```bash
cd Lab9
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# Локальне середовище: пароль не зберігається у файлах репозиторію.
export NEO4J_PASSWORD='<пароль локального DBMS>'
export T2C_PASSWORD='<пароль локального користувача t2c_reader>'
export NEO4J_IMPORT_DIR="$(neo4j-cli desktop dbms list --format json | \
  python3 -c 'import json,sys; d=json.load(sys.stdin); print(next(x["root_path"] for x in d if x["name"]=="lab9") + "/import")')"

# 1. Експорт із Lab6/Lab8 та схема LPG
python scripts/build_graph_csv.py
python scripts/make_schema.py

# 2. LOAD CSV/MERGE; скрипт копіює CSV до import-dir, імпортує, повторює
#    імпорт, перевіряє кількості, SHOW CONSTRAINTS/INDEXES і помилку дубліката
python scripts/run_import.py

# 3. Cypher, ручна звірка, GDS і PROFILE
python scripts/run_queries.py
python scripts/run_gds.py
python scripts/run_profile.py

# 4. Для R5 запустити локальний Fuseki 4.10.0 на 3030 та завантажити дані ЛР8:
"$FUSEKI_HOME/fuseki-server" --mem --update --port 3030 /ds
curl -X POST -H 'Content-Type: text/turtle' --data-binary @../Lab8/data/kb.ttl \
  'http://127.0.0.1:3030/ds/data?default'
curl -X POST -H 'Content-Type: text/turtle' --data-binary @../Lab8/data/links.ttl \
  'http://127.0.0.1:3030/ds/data?default'
python scripts/run_sparql_compare.py
python scripts/run_t2c.py

# 5. Людські звіти та фінальний документ
python scripts/build_docs.py
python scripts/make_report.py
```

Експорт і запити детерміновані; Louvain запускається з `concurrency=1`. Вхідні файли: `../Lab6/models/triples_final.csv` та `../Lab8/data/kb.ttl`; у `results/graph_counts.json` записано SHA-256 обох файлів. `run_import.py` повторно створює чистий імпорт для відтворюваного запуску. Для перевірки ідемпотентності він одразу запускає три import-файли вдруге й порівнює числа.

## Фактичні результати

Машинні джерела чисел розміщено в `results/`:

- LPG: `graph_counts.json`, `import_log.json`; 169 вузлів, 285 зв'язків; 3 унікальні обмеження, 3 користувацькі індекси; ідемпотентність підтверджена повторним імпортом;
- запити: `cypher_results.json`; 14 запитів Cypher і 3/3 ручні звірки з `Lab7/data/individuals.csv`;
- GDS: `gds_report.json`; PageRank топ-10, 12 спільнот Louvain, write-back у вузли `:Concept`;
- PROFILE: `profile_optimization.json`; плани Q02/Q06 до і після індексів;
- SPARQL/Cypher: `sparql_vs_cypher.json`; 5/5 пар збігаються;
- text-to-Cypher: `t2c_eval.json`; сирі чернетки — 9/12, після виправлень — 12/12, read-only роль відхилила пробний `CREATE`.

Пояснення та інтерпретація: `docs/cq_mapping.md`, `docs/cypher_results.md`, `docs/gds_report.md`, `docs/sparql_vs_cypher.md`. Звіт і матеріали до захисту генеруються з `results/`; локальне середовище або Desktop-паролі до репозиторію не включати.
