-- Starter queries for the Analytics DB. {table:x} is the table of entity x, and {column:x.y} is the
-- column of attribute y of entity x. The table names come from the deployment record.
-- Rows with "__validTo" IS NULL are the current ones.

-- 1. Share of reviews that agree with the algorithm, per version
SELECT version."{column:algorithm_version.version_number}" AS version, count(*) AS reviews,
       100.0 * count(*) FILTER (WHERE review."{column:clinician_review.decision}"
         = {option:clinician_review.decision.agree}) / count(*) AS agree_percent
FROM "AnalyticsDB"."{table:clinician_review}" AS review
JOIN "AnalyticsDB"."{table:analysis_result}" AS result
  ON result."_id" = review."{column:clinician_review.reviewed_result}.id"
JOIN "AnalyticsDB"."{table:analysis}" AS analysis
  ON analysis."_id" = result."{column:analysis_result.source_analysis}.id"
JOIN "AnalyticsDB"."{table:algorithm_version}" AS version
  ON version."_id" = analysis."{column:analysis.used_version}.id"
WHERE review."__validTo" IS NULL AND result."__validTo" IS NULL
  AND analysis."__validTo" IS NULL AND version."__validTo" IS NULL
GROUP BY 1
ORDER BY 1;

-- 2. Analyses that failed or had a rejected input, last 30 days
SELECT "_ownerOrganization.id" AS organization, count(*) AS analyses,
       count(*) FILTER (WHERE "{column:analysis.analysis_state}"
         = {option:analysis.analysis_state.failed}) AS failed,
       count(*) FILTER (WHERE "{column:analysis.input_quality}"
         = {option:analysis.input_quality.rejected}) AS rejected_inputs
FROM "AnalyticsDB"."{table:analysis}"
WHERE "__validTo" IS NULL AND "{column:analysis.requested_at}" > now() - interval '30 days'
GROUP BY 1;

-- 3. Findings and confidence per version
SELECT version."{column:algorithm_version.version_number}" AS version,
       result."{column:analysis_result.finding}" AS finding, count(*) AS results,
       avg(result."{column:analysis_result.confidence}") AS average_confidence
FROM "AnalyticsDB"."{table:analysis_result}" AS result
JOIN "AnalyticsDB"."{table:analysis}" AS analysis
  ON analysis."_id" = result."{column:analysis_result.source_analysis}.id"
JOIN "AnalyticsDB"."{table:algorithm_version}" AS version
  ON version."_id" = analysis."{column:analysis.used_version}.id"
WHERE result."__validTo" IS NULL AND analysis."__validTo" IS NULL AND version."__validTo" IS NULL
GROUP BY 1, 2
ORDER BY 1, 2;
