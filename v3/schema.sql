-- Motors: one row per motor, with its nominal (rated) operating values
CREATE TABLE "motors" (
    "id" TEXT,
    "name" TEXT NOT NULL,
    "nominal_current" REAL NOT NULL CHECK("nominal_current" > 0),
    "nominal_rpm" REAL NOT NULL CHECK("nominal_rpm" > 0),
    PRIMARY KEY("id")
);

-- Sensor readings: many readings per motor
CREATE TABLE "sensor_readings" (
    "id" INTEGER,
    "motor_id" TEXT NOT NULL,
    "timestamp" NUMERIC NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "temperature" REAL NOT NULL,
    "vibration" REAL NOT NULL CHECK("vibration" >= 0),
    "current" REAL NOT NULL CHECK("current" >= 0),
    "rpm" REAL NOT NULL CHECK("rpm" >= 0),
    "operating_hours" REAL NOT NULL CHECK("operating_hours" >= 0),
    PRIMARY KEY("id"),
    FOREIGN KEY("motor_id") REFERENCES "motors"("id"),
    UNIQUE("motor_id", "timestamp")
);

-- Maintenance history: many records per motor
CREATE TABLE "maintenance_logs" (
    "id" INTEGER,
    "motor_id" TEXT NOT NULL,
    "date" NUMERIC NOT NULL,
    "issue" TEXT NOT NULL,
    "action" TEXT NOT NULL,
    "status" TEXT NOT NULL CHECK("status" IN ('open', 'resolved')),
    PRIMARY KEY("id"),
    FOREIGN KEY("motor_id") REFERENCES "motors"("id")
);

-- Thresholds: warning/critical limits per parameter, instead of hardcoding them in Python
-- "basis" says whether the limit is an absolute value or a ratio of the motor's nominal value
-- "direction" says whether a value is abnormal when above or below the limit (e.g. low RPM)
CREATE TABLE "thresholds" (
    "id" INTEGER,
    "parameter" TEXT NOT NULL UNIQUE CHECK("parameter" IN ('temperature', 'vibration', 'current', 'rpm')),
    "warning" REAL NOT NULL,
    "critical" REAL NOT NULL,
    "basis" TEXT NOT NULL CHECK("basis" IN ('absolute', 'nominal_ratio')),
    "direction" TEXT NOT NULL CHECK("direction" IN ('above', 'below')),
    PRIMARY KEY("id")
);

-- Fault types, each tied to the parameter that triggers it, with a predefined recommendation
CREATE TABLE "faults" (
    "id" INTEGER,
    "name" TEXT NOT NULL UNIQUE,
    "parameter" TEXT NOT NULL CHECK("parameter" IN ('temperature', 'vibration', 'current', 'rpm')),
    "recommendation" TEXT NOT NULL,
    PRIMARY KEY("id"),
    FOREIGN KEY("parameter") REFERENCES "thresholds"("parameter")
);

-- Which faults were detected in which reading, and how severe
CREATE TABLE "detected_faults" (
    "reading_id" INTEGER,
    "fault_id" INTEGER,
    "severity" TEXT NOT NULL CHECK("severity" IN ('warning', 'critical')),
    PRIMARY KEY("reading_id", "fault_id"),
    FOREIGN KEY("reading_id") REFERENCES "sensor_readings"("id"),
    FOREIGN KEY("fault_id") REFERENCES "faults"("id")
);

-- Speeds up looking up a motor's maintenance history
CREATE INDEX "maintenance_logs_motor_index"
ON "maintenance_logs"("motor_id");

-- Speeds up "which readings had this fault"
CREATE INDEX "detected_faults_fault_index"
ON "detected_faults"("fault_id");

-- Latest reading per motor
CREATE VIEW "latest_readings" AS
SELECT "sensor_readings".*
FROM "motors"
JOIN "sensor_readings" ON "sensor_readings"."id" = (
    SELECT "id"
    FROM "sensor_readings"
    WHERE "motor_id" = "motors"."id"
    ORDER BY "timestamp" DESC
    LIMIT 1
);

-- Open maintenance issues
CREATE VIEW "open_issues" AS
SELECT "motor_id", "date", "issue", "action"
FROM "maintenance_logs"
WHERE "status" = 'open';
