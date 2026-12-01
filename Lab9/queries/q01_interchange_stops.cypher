// Q01 — CQ1: Які зупинки є пересадочними?
// Конструкція: мітка вузла = матеріалізований висновок HermiT (ЛР7-ЛР8).
// Очікується: Stop_Rynok, Stop_Vokzal.
MATCH (s:InterchangeStop)
RETURN s.id AS stop, s.stopName AS stopName
ORDER BY stop;
