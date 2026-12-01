# -*- coding: utf-8 -*-
"""Копіює CSV у каталог імпорту DBMS, виконує import/*.cypher,
перевіряє ідемпотентність та фіксує приклад порушення обмеження."""
import json
import shutil
import time
from pathlib import Path

from neo4j import GraphDatabase

from kb9 import (IMPORT, DATA, RESULTS, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD,
                 neo4j_import_dir)


def split_statements(path: Path) -> list[str]:
    """Розбивка по ';', яка ігнорує крапки з комою всередині рядкових літералів."""
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("//") or not stripped:
            continue
        lines.append(line)
    text = "\n".join(lines)
    stmts, buf, quote = [], [], None
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                buf.append(ch)
            elif ch == ";":
                stmts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return [s for s in stmts if s]


def run_files(driver, files) -> list[dict]:
    log = []
    for f in files:
        for st in split_statements(f):
            t0 = time.perf_counter()
            with driver.session() as s:
                res = s.run(st)
                summary = res.consume()
                c = summary.counters
                created = c.nodes_created + c.relationships_created
                log.append({"file": f.name,
                            "statement": " ".join(st.split())[:90],
                            "created": created})
    return log


def reset_db(driver) -> None:
    with driver.session() as s:
        s.run("MATCH (n) DETACH DELETE n").consume()
        for name in ("concept_id", "class_id", "entity_id",
                     "concept_name", "entity_stop_name", "entity_headway", "class_label"):
            s.run(f"DROP CONSTRAINT {name} IF EXISTS").consume()
            s.run(f"DROP INDEX {name} IF EXISTS").consume()


def counts(driver) -> dict:
    out = {}
    with driver.session() as s:
        out["nodes"] = s.run(
            "MATCH (n) WHERE n:Concept OR n:Class OR n:Entity RETURN count(n) AS n").single()["n"]
        out["rels"] = s.run("MATCH ()-[r]->() RETURN count(r) AS n").single()["n"]
        out["by_label"] = {r["l"] or "Entity": r["cnt"] for r in s.run(
            "MATCH (n) WHERE n:Concept OR n:Class OR n:Entity "
            "RETURN head(labels(n)) AS l, count(*) AS cnt ORDER BY l")}
        out["by_type"] = {r["t"]: r["cnt"] for r in s.run(
            "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS cnt ORDER BY t")}
    return out


def rolled_back_session(driver):
    """Сесія з транзакцією, яку відкат після помилці обмеження."""
    return driver.session()


def main() -> None:
    imp_dir = neo4j_import_dir()
    imp_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for csv_file in sorted(DATA.glob("*.csv")):
        shutil.copy2(csv_file, imp_dir / csv_file.name)
        copied.append(csv_file.name)

    driver = GraphDatabase.driver(
        NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD),
        notifications_disabled_classifications=["UNRECOGNIZED"])
    log = {"copied": copied}

    before = counts(driver)
    reset_db(driver)
    files = sorted(IMPORT.glob("00[123]*.cypher"))
    log["run_first"] = run_files(driver, files)
    log["constraints"] = sorted(
        ({k: str(v) for k, v in dict(r).items()}
         for r in driver.session().run("SHOW CONSTRAINTS")),
        key=lambda c: str(c.get("name")))
    log["indexes"] = sorted(
        ({k: str(v) for k, v in dict(r).items()}
         for r in driver.session().run("SHOW INDEXES")),
        key=lambda c: str(c.get("name")))
    after = counts(driver)
    log["counts_after_first"] = after
    log["counts_before"] = before

    # Повторний імпорт (ідемпотентність)
    run_files(driver, files)
    after2 = counts(driver)
    log["counts_after_second"] = after2
    log["idempotent"] = (after == after2)

    # Приклад порушення обмеження: дублікат наявного id поняття
    violation = {}
    with driver.session() as s:
        target = s.run(
            "MATCH (c:Concept) RETURN c.id AS id ORDER BY c.id LIMIT 1").single()["id"]
        try:
            s.run("CREATE (c:Concept {id: $id, name: 'dup-test'})", id=target).consume()
        except Exception as e:
            violation = {"target_id": target,
                         "neo4j_code": getattr(e, "neo4j_code", None) or "GqlError",
                         "message": str(e)[:600]}
        # прибирання дубліката, якщо all same create раптом пройшов
        s.run("MATCH (c:Concept {id: 'C01_MobilitySystem'}) WHERE c.name = 'dup-test' "
              "DETACH DELETE c").consume()
    log["constraint_violation"] = violation

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "import_log.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"nodes": after["nodes"], "rels": after["rels"],
                      "idempotent": log["idempotent"],
                      "violation": bool(violation),
                      "constraints": len(log["constraints"]),
                      "indexes": len(log["indexes"])}, ensure_ascii=False))
    driver.close()


if __name__ == "__main__":
    main()
