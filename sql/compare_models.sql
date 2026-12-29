-- How do the models compare on accuracy, speed and tokens?
-- The two halves are totalled separately: joining them first would count each reply six times.
WITH accuracy AS (
    SELECT model,
           round(100.0 * count(*) FILTER (WHERE verdict IN ('right', 'empty')) / count(*), 1) AS percent_correct
    FROM verdicts JOIN runs USING (run_id)
    GROUP BY model
), effort AS (
    SELECT model, count(*) AS replies,
           round(percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds)::numeric, 1) AS typical_seconds,
           max(seconds) AS slowest_seconds,
           round(avg(output_tokens)) AS output_tokens_each
    FROM replies JOIN runs USING (run_id)
    WHERE status <> 'api_error'
    GROUP BY model
)
SELECT * FROM accuracy JOIN effort USING (model) ORDER BY percent_correct DESC;
