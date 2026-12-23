-- Starter queries for the Analytics DB. {table:x} is the table of entity x, and {column:x.y} is the
-- column of attribute y of entity x. The table names come from the deployment record.
-- Rows with "__validTo" IS NULL are the current ones.

-- 1. Failed samples per analyzer, last 30 days
SELECT "_device.id" AS analyzer, sum("{column:analysis_run.samples_failed}") AS failed,
       sum("{column:analysis_run.samples_tested}") AS tested
FROM "AnalyticsDB"."{table:analysis_run}"
WHERE "__validTo" IS NULL AND "_startTime" > now() - interval '30 days'
GROUP BY 1
ORDER BY 2 DESC NULLS LAST;

-- 2. Analyzers with a failed control in the last seven days
SELECT "{column:control_event.controlled_analyzer}.id" AS analyzer, count(*) AS failed_controls
FROM "AnalyticsDB"."{table:control_event}"
WHERE "__validTo" IS NULL AND NOT "{column:control_event.passed}"
  AND "{column:control_event.performed_at}" > now() - interval '7 days'
GROUP BY 1;

-- 3. Results per test and flag
SELECT definition."{column:test_definition.test_code}" AS test,
       result."{column:test_result.result_flag}" AS flag, count(*) AS results
FROM "AnalyticsDB"."{table:test_result}" AS result
JOIN "AnalyticsDB"."{table:test_definition}" AS definition
  ON definition."_id" = result."{column:test_result.test_kind}.id"
WHERE result."__validTo" IS NULL AND definition."__validTo" IS NULL
GROUP BY 1, 2
ORDER BY 1, 2;
