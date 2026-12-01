#!/usr/bin/env python3
"""Оновлює числові макроси у звіті з results/eval.json і kappa.json."""
from __future__ import annotations
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEX = ROOT / "СЗтУЗ_Лаб13_Невмержицький_Максим-ФЕІ46.tex"
ev = json.loads((ROOT / "results" / "eval.json").read_text(encoding="utf-8"))
kap = json.loads((ROOT / "results" / "kappa.json").read_text(encoding="utf-8"))
A = ev["methods"]["A_rules_spacy"]; B = ev["methods"]["B_llm_schema"]
vals = {
    "AP": f"{A['overall']['precision']:.3f}",
    "AR": f"{A['overall']['recall']:.3f}",
    "AF": f"{A['overall']['f1']:.3f}",
    "BP": f"{B['overall']['precision']:.3f}",
    "BR": f"{B['overall']['recall']:.3f}",
    "BF": f"{B['overall']['f1']:.3f}",
    "Bpred": str(B.get("predictions", 0)),
    "Btime": f"{B.get('latency_s_total', 0):.0f}",
    "Btok": str(int(B.get("tokens_in", 0)) + int(B.get("tokens_out", 0))),
    "Kappa": f"{kap['kappa']:.3f}",
    "Kagree": str(kap["agreement"]),
}
s = TEX.read_text(encoding="utf-8")
for k, v in vals.items():
    s = re.sub(rf"(\\newcommand{{\\{k}}}{{)[^}}]*(}})", rf"\g<1>{v}\g<2>", s)
TEX.write_text(s, encoding="utf-8")
print(json.dumps(vals, ensure_ascii=False, indent=2))
