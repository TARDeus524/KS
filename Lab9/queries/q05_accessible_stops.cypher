// Q05 — CQ5: Які зупинки доступні для маломобільних пасажирів?
// Конструкція: порівняння двох шляхів відповіді — за міткою AccessibleStop
// (висновок HermiT) та за флагом wheelchairAccessible = true.
// Очікується: Stop_Politekhnika, Stop_Vokzal.
MATCH (a:AccessibleStop)
OPTIONAL MATCH (f:Stop {wheelchairAccessible: true})
RETURN collect(DISTINCT a.id) AS byInference,
       collect(DISTINCT f.id) AS byFlag;
