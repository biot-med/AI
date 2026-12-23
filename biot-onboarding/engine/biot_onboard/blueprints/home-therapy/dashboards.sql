-- Starter queries for the Analytics DB. {table:x} is the table of entity x, and {column:x.y} is the
-- column of attribute y of entity x. The table names come from the deployment record.
-- Rows with "__validTo" IS NULL are the current ones.

-- 1. Share of the prescribed minutes that was done, per organization, last 30 days
SELECT "_ownerOrganization.id" AS organization,
       100.0 * sum("{column:treatment.actual_minutes}")
         / nullif(sum("{column:treatment.prescribed_minutes}"), 0) AS done_percent
FROM "AnalyticsDB"."{table:treatment}"
WHERE "__validTo" IS NULL AND "_startTime" > now() - interval '30 days'
GROUP BY 1
ORDER BY 2;

-- 2. Treatments that the patient ended early, by week
SELECT date_trunc('week', "_startTime") AS week, count(*) AS ended_early
FROM "AnalyticsDB"."{table:treatment}"
WHERE "__validTo" IS NULL AND "{column:treatment.ended_by}" = {option:treatment.ended_by.patient}
GROUP BY 1
ORDER BY 1;

-- 3. Devices with the most treatment hours
SELECT "_id" AS device, "{column:therapy_device.treatment_hours}" AS hours
FROM "AnalyticsDB"."{table:therapy_device}"
WHERE "__validTo" IS NULL
ORDER BY 2 DESC NULLS LAST
LIMIT 20;
