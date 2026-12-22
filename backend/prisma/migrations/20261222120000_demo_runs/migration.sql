-- Live demo runs (decision 100). Only used with DEMO_MODE=true; violations without a run
-- (demo_run_id NULL: real or prepared data) are never touched by a demo reset.
-- CreateTable
CREATE TABLE "demo_runs" (
    "id" SERIAL NOT NULL,
    "started_at" TIMESTAMPTZ NOT NULL,
    "planned_end" TIMESTAMPTZ NOT NULL,
    "ended_at" TIMESTAMPTZ,
    "end_reason" TEXT,
    "reset_at" TIMESTAMPTZ,
    "started_by" UUID NOT NULL,
    "cameras" TEXT[],

    CONSTRAINT "demo_runs_pkey" PRIMARY KEY ("id")
);

-- AlterTable
ALTER TABLE "violations" ADD COLUMN     "demo_run_id" INTEGER;

-- CreateIndex
CREATE INDEX "violations_demo_run_id_idx" ON "violations"("demo_run_id");

-- AddForeignKey
ALTER TABLE "violations" ADD CONSTRAINT "violations_demo_run_id_fkey" FOREIGN KEY ("demo_run_id") REFERENCES "demo_runs"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "demo_runs" ADD CONSTRAINT "demo_runs_started_by_fkey" FOREIGN KEY ("started_by") REFERENCES "users"("id") ON DELETE RESTRICT ON UPDATE CASCADE;
