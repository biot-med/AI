-- Starter queries for the Analytics DB. {table:x} is the table of entity x, and {column:x.y} is the
-- column of attribute y of entity x. The table names come from the deployment record.
-- Rows with "__validTo" IS NULL are the current ones.

-- 1. Treatments per organization, last 30 days
SELECT "_ownerOrganization.id" AS organization, count(*) AS treatments
FROM "AnalyticsDB"."{table:procedure}"
WHERE "__validTo" IS NULL AND "_startTime" > now() - interval '30 days'
GROUP BY 1
ORDER BY 2 DESC;

-- 2. Systems that need service
SELECT "_id" AS system, "_ownerOrganization.id" AS organization,
       "{column:system.last_error}" AS last_error
FROM "AnalyticsDB"."{table:system}"
WHERE "__validTo" IS NULL AND "{column:system.system_state}" = {option:system.system_state.service_needed};

-- 3. Consumables with fewer than 50 uses left
SELECT "{column:consumable.used_in}.id" AS system, "{column:consumable.part_type}" AS part,
       "{column:consumable.uses_left}" AS uses_left
FROM "AnalyticsDB"."{table:consumable}"
WHERE "__validTo" IS NULL AND "{column:consumable.uses_left}" < 50
ORDER BY 3;
