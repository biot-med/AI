-- Starter queries for the Analytics DB. {table:x} is the table of entity x, and {column:x.y} is the
-- column of attribute y of entity x. The table names come from the deployment record.
-- Rows with "__validTo" IS NULL are the current ones.

-- 1. Sensors with a battery level below 20%, per organization
SELECT "_ownerOrganization.id" AS organization, count(*) AS sensors
FROM "AnalyticsDB"."{table:sensor}"
WHERE "__validTo" IS NULL AND "{column:sensor.battery_level}" < 20
GROUP BY 1
ORDER BY 2 DESC;

-- 2. Average valid data per monitoring session, by day, last 30 days
SELECT date_trunc('day', "_startTime") AS day, avg("{column:monitoring.valid_data}") AS valid_data
FROM "AnalyticsDB"."{table:monitoring}"
WHERE "__validTo" IS NULL AND "_startTime" > now() - interval '30 days'
GROUP BY 1
ORDER BY 1;

-- 3. Firmware versions in use
SELECT "{column:sensor.firmware_version}" AS firmware, count(*) AS sensors
FROM "AnalyticsDB"."{table:sensor}"
WHERE "__validTo" IS NULL
GROUP BY 1
ORDER BY 2 DESC;
