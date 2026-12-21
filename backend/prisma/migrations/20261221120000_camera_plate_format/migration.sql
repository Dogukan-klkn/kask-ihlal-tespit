-- Plate rules per camera (decision 96): which country's plates the edge reads and officers may enter.
-- CreateEnum
CREATE TYPE "PlateFormat" AS ENUM ('TR', 'IN');

-- AlterTable
ALTER TABLE "cameras" ADD COLUMN     "plate_format" "PlateFormat" NOT NULL DEFAULT 'TR';
