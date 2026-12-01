# -*- coding: utf-8 -*-
"""R5: evaluates raw text-to-Cypher drafts and human-corrected candidates.
Queries run as t2c_reader (built-in reader role), with mandatory LIMIT and
read-only syntax checks. Outputs are saved under results/."""
import csv
import json
import re
import time

from neo4j import GraphDatabase

from kb9 import (RESULTS, TESTS, LLM_LOG, NEO4J_URI, NEO4J_USER,
                 NEO4J_PASSWORD, T2C_USER, T2C_PASSWORD, LOAD_DATE)

RAW = LLM_LOG / "raw_t2c_output.jsonl"
QUESTIONS = TESTS / "t2c_questions.jsonl"

FIXED = {
    "T5": "MATCH (s:AccessibleStop) RETURN s.id AS answer ORDER BY answer LIMIT 25",
    "T7": "MATCH (t:Trip)-[:tripOfRoute]->(r:BusRoute) RETURN t.id AS answer ORDER BY answer LIMIT 25",
    "T11": "MATCH (a:TransportAgency {agencyName: 'ЛьвівЕлектротранс'})-[:operatesTrip]->(t:Trip) RETURN t.id AS answer ORDER BY answer LIMIT 25",
}

FORBIDDEN = re.compile(r"\b(CREATE|MERGE|SET|DELETE|DETACH|DROP|ALTER|GRANT|REVOKE|LOAD\s+CSV|CALL)\b", re.I)


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def ensure_reader(driver):
    with driver.session(database="system", auth=(NEO4J_USER, NEO4J_PASSWORD)) as s:
        s.run("CREATE USER t2c_reader IF NOT EXISTS SET PASSWORD $password CHANGE NOT REQUIRED",
              password=T2C_PASSWORD).consume()
        s.run("GRANT ROLE reader TO t2c_reader").consume()
    # Denied write is the runtime proof that evaluation is read-only.
    proof = {}
    try:
        with driver.session(database="neo4j", auth=(T2C_USER, T2C_PASSWORD)) as s:
            s.run("CREATE (:T2CWriteProbe {id: 'must-not-exist'})").consume()
        proof = {"blocked": False, "message": "write unexpectedly allowed"}
    except Exception as e:
        proof = {"blocked": True,
                 "neo4j_code": getattr(e, "neo4j_code", None) or "GqlError",
                 "message": str(e)[:500]}
    return proof


def execute(driver, query):
    if FORBIDDEN.search(query):
        return {"syntax_allowed": False, "error": "disallowed write/admin/procedure keyword"}
    if not re.search(r"\bLIMIT\s+\d+\b", query, re.I):
        return {"syntax_allowed": False, "error": "LIMIT is required"}
    t0 = time.perf_counter()
    try:
        with driver.session(database="neo4j", auth=(T2C_USER, T2C_PASSWORD)) as s:
            rows = [r.data() for r in s.run(query)]
        return {"syntax_allowed": True, "executed": True,
                "rows": rows, "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}
    except Exception as e:
        return {"syntax_allowed": True, "executed": False,
                "error_code": getattr(e, "neo4j_code", None) or "GqlError",
                "error": str(e)[:500],
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}


def main():
    questions = {x["qid"]: x for x in lines(QUESTIONS)}
    raw = {x["qid"]: x["cypher"] for x in lines(RAW)}
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    write_proof = ensure_reader(driver)
    rows = []
    for qid in sorted(questions):
        q = questions[qid]
        draft = raw[qid]
        actual = execute(driver, draft)
        got = sorted(str(r.get("answer")) for r in actual.get("rows", []))
        expected = sorted(q["expected"])
        raw_correct = bool(actual.get("executed")) and got == expected

        fixed = FIXED.get(qid)
        fixed_result = execute(driver, fixed) if fixed else actual
        fixed_got = sorted(str(r.get("answer")) for r in fixed_result.get("rows", []))
        fixed_correct = bool(fixed_result.get("executed")) and fixed_got == expected
        rows.append({"qid": qid, "question": q["question"], "expected": expected,
                     "raw_cypher": draft, "raw_executed": actual.get("executed", False),
                     "raw_result": got, "raw_correct": raw_correct,
                     "raw_elapsed_ms": actual.get("elapsed_ms"),
                     "human_correction": fixed,
                     "final_result": fixed_got, "final_correct": fixed_correct,
                     "final_elapsed_ms": fixed_result.get("elapsed_ms")})
    driver.close()

    raw_correct = sum(x["raw_correct"] for x in rows)
    final_correct = sum(x["final_correct"] for x in rows)
    payload = {"date": LOAD_DATE, "questions": len(rows),
               "raw_correct": raw_correct, "raw_share": round(raw_correct / len(rows), 4),
               "final_correct": final_correct, "final_share": round(final_correct / len(rows), 4),
               "write_readonly_proof": write_proof,
               "checks": {"read_only_role": write_proof.get("blocked", False),
                          "schema_in_prompt": True, "limit_present": all(
                              bool(re.search(r"\bLIMIT\s+\d+\b", x["raw_cypher"], re.I)) for x in rows)},
               "rows": rows}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "t2c_eval.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"raw": f"{raw_correct}/{len(rows)}", "final": f"{final_correct}/{len(rows)}",
                      "readonly": write_proof.get("blocked"),
                      "errors": [x["qid"] for x in rows if not x["raw_correct"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
