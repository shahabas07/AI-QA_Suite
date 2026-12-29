-- Which field does each model get wrong most often?
SELECT model, field,
       count(*) FILTER (WHERE verdict IN ('wrong', 'missed', 'made_up')) AS mistakes,
       count(*) AS checked
FROM verdicts JOIN runs USING (run_id)
GROUP BY model, field
HAVING count(*) FILTER (WHERE verdict IN ('wrong', 'missed', 'made_up')) > 0
ORDER BY mistakes DESC, model, field;
