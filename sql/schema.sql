-- Tables for the answer key and every saved run. Safe to run again.

CREATE TABLE IF NOT EXISTS labels (
    document text  NOT NULL,
    field    text  NOT NULL CHECK (field IN ('borrower_name', 'lender', 'loan_amount',
                                             'interest_rate', 'start_date', 'term')),
    value    jsonb,                       -- NULL: the document does not give it
    PRIMARY KEY (document, field)
);

CREATE TABLE IF NOT EXISTS runs (
    run_id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started       timestamptz NOT NULL,
    model         text NOT NULL,
    effort        text NOT NULL,
    prompt        text NOT NULL,
    prompt_sha256 text NOT NULL,
    UNIQUE (started, model)               -- the same run cannot be stored twice
);

CREATE TABLE IF NOT EXISTS replies (
    run_id        integer NOT NULL REFERENCES runs ON DELETE CASCADE,
    document      text    NOT NULL,
    status        text    NOT NULL CHECK (status IN ('ok', 'malformed', 'refused', 'api_error')),
    problem       text,
    seconds       numeric,
    input_tokens  integer,
    output_tokens integer,
    served_by     text,
    PRIMARY KEY (run_id, document)
);

CREATE TABLE IF NOT EXISTS answers (
    run_id   integer NOT NULL,
    document text    NOT NULL,
    field    text    NOT NULL,
    value    jsonb,                       -- NULL: the model gave no value
    PRIMARY KEY (run_id, document, field),
    FOREIGN KEY (run_id, document) REFERENCES replies ON DELETE CASCADE,
    FOREIGN KEY (document, field) REFERENCES labels
);

-- Text in a form that can be compared: ignores capitals, spacing and a final full stop.
CREATE OR REPLACE FUNCTION tidy(field text, value jsonb) RETURNS text LANGUAGE sql IMMUTABLE AS $$
    SELECT rtrim(lower(btrim(regexp_replace(
        CASE WHEN field = 'interest_rate'
             THEN replace(replace(value #>> '{}', ' plus ', '+'), ' ', '')
             ELSE value #>> '{}' END,
        '\s+', ' ', 'g'))), '.')
$$;

-- One row per value, judged with the same rules as src/score.py but written separately,
-- so that a mistake in one of them shows up as a disagreement.
CREATE OR REPLACE VIEW verdicts AS
SELECT r.run_id, r.document, l.field, a.value AS given, l.value AS expected,
       CASE
           WHEN l.value IS NULL AND a.value IS NULL THEN 'empty'
           WHEN l.value IS NULL THEN 'made_up'
           WHEN a.value IS NULL THEN 'missed'
           WHEN jsonb_typeof(a.value) <> jsonb_typeof(l.value) THEN 'wrong'
           WHEN jsonb_typeof(l.value) = 'number' THEN
               CASE WHEN abs((a.value #>> '{}')::numeric - (l.value #>> '{}')::numeric) <= 0.000001
                    THEN 'right' ELSE 'wrong' END
           WHEN tidy(l.field, a.value) = tidy(l.field, l.value) THEN 'right'
           ELSE 'wrong'
       END AS verdict
FROM replies r
JOIN labels l USING (document)
LEFT JOIN answers a USING (run_id, document, field)
WHERE r.status <> 'api_error';

CREATE OR REPLACE VIEW scores AS
SELECT run_id, field, "right", wrong, missed, made_up, empty,
       round("right"::numeric / NULLIF("right" + wrong + made_up, 0), 4) AS precision,
       round("right"::numeric / NULLIF("right" + wrong + missed, 0), 4) AS recall
FROM (
    SELECT run_id, field,
           count(*) FILTER (WHERE verdict = 'right')   AS "right",
           count(*) FILTER (WHERE verdict = 'wrong')   AS wrong,
           count(*) FILTER (WHERE verdict = 'missed')  AS missed,
           count(*) FILTER (WHERE verdict = 'made_up') AS made_up,
           count(*) FILTER (WHERE verdict = 'empty')   AS empty
    FROM verdicts
    GROUP BY run_id, field
) AS counts;
