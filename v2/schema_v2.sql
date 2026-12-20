-- Ground truth for simulated motors: which fault was injected, and when.
-- This is NOT derived from the rules, so it can be used later to check
-- (and train) models. Healthy simulated motors have no row here.
-- repair_time is empty when the fault was never repaired.
CREATE TABLE IF NOT EXISTS "simulation_truth" (
    "id" INTEGER,
    "motor_id" TEXT NOT NULL UNIQUE,
    "fault_id" INTEGER NOT NULL,
    "start_time" TEXT NOT NULL,
    "full_fault_time" TEXT NOT NULL,
    "repair_time" TEXT,
    PRIMARY KEY("id"),
    FOREIGN KEY("motor_id") REFERENCES "motors"("id"),
    FOREIGN KEY("fault_id") REFERENCES "faults"("id")
);
