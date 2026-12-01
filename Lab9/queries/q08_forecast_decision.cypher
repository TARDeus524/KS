// Q08 — CQ8: Яке рішення і рекомендація випливають з прогнозу?
// Конструкція: ланцюг 4 вузлів + OPTIONAL для рекомендованого маршруту.
// Очікується: Forecast_9_Peak -> Decision_D1 -> Recommendation_R1 -> Route_31.
MATCH (fc:Forecast)<-[:basedOnForecast]-(d:DecisionSupport)-[:hasRecommendation]->(rec:Recommendation)
OPTIONAL MATCH (rec)-[:recommends]->(r)
RETURN fc.id AS forecast, fc.confidence AS confidence,
       d.id AS decision, rec.id AS recommendation, r.id AS recommendedRoute;
