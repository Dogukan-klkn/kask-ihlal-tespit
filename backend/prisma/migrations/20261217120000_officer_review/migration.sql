-- Officer review of every violation (decisions 74, 79, 80): OCR suggestion and confirmed plate are
-- separate columns; every violation waits for review (PENDING).
-- CreateEnum
CREATE TYPE "PlateSource" AS ENUM ('OCR_ACCEPTED', 'OFFICER_CORRECTED', 'OFFICER_ENTERED');

-- AlterEnum
ALTER TYPE "ReviewStatus" ADD VALUE 'PLATE_UNIDENTIFIED';

-- AlterTable
ALTER TABLE "violations" ADD COLUMN     "confirmed_plate" TEXT,
ADD COLUMN     "plate_source" "PlateSource",
ALTER COLUMN "review_status" SET DEFAULT 'PENDING';

-- CreateIndex
CREATE INDEX "violations_confirmed_plate_idx" ON "violations"("confirmed_plate");

-- CreateIndex
CREATE INDEX "violations_review_status_occurred_at_idx" ON "violations"("review_status", "occurred_at");


-- Data: unreviewed violations wait for an officer; reviewed ones keep their decision, with the
-- confirmed plate moved to confirmed_plate and the OCR suggestion restored where a review had
-- overwritten it (details.plate_corrected.from).
UPDATE "violations" SET "review_status" = 'PENDING' WHERE "review_status" = 'NONE';

UPDATE "violations"
SET "confirmed_plate" = "plate_text",
    "plate_source" = (CASE
        WHEN "details" ? 'plate_corrected' AND "plate_status" = 'READ' THEN 'OFFICER_CORRECTED'
        WHEN "details" ? 'plate_corrected' THEN 'OFFICER_ENTERED'
        ELSE 'OCR_ACCEPTED' END)::"PlateSource",
    "plate_text" = CASE WHEN "details" ? 'plate_corrected' THEN "details" -> 'plate_corrected' ->> 'from' ELSE "plate_text" END
WHERE "review_status" = 'CONFIRMED' AND "plate_text" IS NOT NULL;
