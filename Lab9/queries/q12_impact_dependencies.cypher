// Q12 — аналіз впливу 2: непрямі залежності понять глибиною >= 3.
// Змішані типи таксономії карти v2: HAS_PART (ціле-частина), IS_A (різновид),
// DEPENDS_ON (залежністьKnowledge). Показує, на які поняття спирається рішення.
// Конструкція: шлях змінної довжини *3..6 + WHERE length >= 3 (без повторів вузлів).
MATCH path = (a:Concept)-[:HAS_PART|IS_A|DEPENDS_ON*3..6]->(b:Concept)
WHERE all(i IN range(0, size(nodes(path))-2)
          WHERE nodes(path)[i] <> nodes(path)[i+1])
RETURN [n IN nodes(path) | n.name] AS chain, length(path) AS depth
ORDER BY depth DESC, chain
LIMIT 10;
