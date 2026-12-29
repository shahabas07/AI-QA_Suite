-- Which documents cause mistakes, and in how many different models?
SELECT document, count(*) AS mistakes, count(DISTINCT model) AS models,
       string_agg(DISTINCT field, ', ' ORDER BY field) AS fields
FROM verdicts JOIN runs USING (run_id)
WHERE verdict IN ('wrong', 'missed', 'made_up')
GROUP BY document
ORDER BY mistakes DESC, document;
