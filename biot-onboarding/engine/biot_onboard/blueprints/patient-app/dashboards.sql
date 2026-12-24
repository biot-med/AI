-- Starter queries for the Analytics DB. {table:x} is the table of entity x, and {column:x.y} is the
-- column of attribute y of entity x. The table names come from the deployment record.
-- Rows with "__validTo" IS NULL are the current ones.

-- 1. Finished sessions per week and organization
SELECT date_trunc('week', "_startTime") AS week, "_ownerOrganization.id" AS organization,
       count(*) FILTER (WHERE "{column:app_session.finished}") AS finished, count(*) AS sessions
FROM "AnalyticsDB"."{table:app_session}"
WHERE "__validTo" IS NULL
GROUP BY 1, 2
ORDER BY 1, 2;

-- 2. Average score per questionnaire and month
SELECT date_trunc('month', "{column:questionnaire_answer.answered_at}") AS month,
       "{column:questionnaire_answer.questionnaire}" AS questionnaire,
       avg("{column:questionnaire_answer.total_score}") AS average_score, count(*) AS answers
FROM "AnalyticsDB"."{table:questionnaire_answer}"
WHERE "__validTo" IS NULL
GROUP BY 1, 2
ORDER BY 1, 2;

-- 3. App versions per phone system
SELECT "{column:app_installation.phone_system}" AS phone_system,
       "{column:app_installation.app_version}" AS app_version, count(*) AS installations
FROM "AnalyticsDB"."{table:app_installation}"
WHERE "__validTo" IS NULL
GROUP BY 1, 2
ORDER BY 3 DESC;
