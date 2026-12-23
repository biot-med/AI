-- Starter queries for the Analytics DB. {table:x} is the table of entity x, and {column:x.y} is the
-- column of attribute y of entity x. The table names come from the deployment record.
-- Rows with "__validTo" IS NULL are the current ones.

-- 1. Subjects per site and state
SELECT "_ownerOrganization.id" AS site, "{column:subject.subject_state}" AS state,
       count(*) AS subjects
FROM "AnalyticsDB"."{table:subject}"
WHERE "__validTo" IS NULL
GROUP BY 1, 2
ORDER BY 1, 2;

-- 2. Implants whose battery must be replaced soon
SELECT "_id" AS implant, "_ownerOrganization.id" AS site,
       "{column:implant.battery_voltage}" AS voltage
FROM "AnalyticsDB"."{table:implant}"
WHERE "__validTo" IS NULL AND "{column:implant.battery_state}" = {option:implant.battery_state.replace_soon}
ORDER BY 3;

-- 3. Adverse events related to the device, by severity
SELECT "{column:adverse_event.severity}" AS severity, count(*) AS events
FROM "AnalyticsDB"."{table:adverse_event}"
WHERE "__validTo" IS NULL AND "{column:adverse_event.device_related}"
      IN ({option:adverse_event.device_related.possible}, {option:adverse_event.device_related.yes})
GROUP BY 1
ORDER BY 2 DESC;
