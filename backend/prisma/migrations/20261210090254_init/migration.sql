-- CreateEnum
CREATE TYPE "Role" AS ENUM ('ADMIN', 'OPERATOR', 'AUDITOR');

-- CreateEnum
CREATE TYPE "PlateStatus" AS ENUM ('READ', 'UNREADABLE', 'NO_PLATE');

-- CreateEnum
CREATE TYPE "ReviewStatus" AS ENUM ('NONE', 'PENDING', 'CONFIRMED', 'REJECTED');

-- CreateEnum
CREATE TYPE "EvidenceKind" AS ENUM ('ORIGINAL', 'ANNOTATED', 'PLATE', 'CLIP', 'MANIFEST');

-- CreateEnum
CREATE TYPE "HeadLabel" AS ENUM ('helmet', 'no_helmet');

-- CreateEnum
CREATE TYPE "ActorType" AS ENUM ('USER', 'CAMERA', 'SYSTEM');

-- CreateTable
CREATE TABLE "users" (
    "id" UUID NOT NULL,
    "email" TEXT NOT NULL,
    "password_hash" TEXT NOT NULL,
    "full_name" TEXT NOT NULL,
    "role" "Role" NOT NULL,
    "is_active" BOOLEAN NOT NULL DEFAULT true,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "users_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "cameras" (
    "id" TEXT NOT NULL,
    "name" TEXT NOT NULL,
    "location" TEXT,
    "stream_url" TEXT,
    "api_key_hash" TEXT NOT NULL,
    "config" JSONB NOT NULL DEFAULT '{}',
    "last_seen_at" TIMESTAMPTZ,
    "status" TEXT NOT NULL DEFAULT 'OFFLINE',

    CONSTRAINT "cameras_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "violations" (
    "id" UUID NOT NULL,
    "camera_id" TEXT NOT NULL,
    "violation_type" TEXT NOT NULL,
    "occurred_at" TIMESTAMPTZ NOT NULL,
    "track_id" INTEGER NOT NULL,
    "rider_count" SMALLINT NOT NULL,
    "violator_count" SMALLINT NOT NULL,
    "decision_conf" REAL,
    "plate_text" TEXT,
    "plate_status" "PlateStatus" NOT NULL,
    "plate_conf" REAL,
    "review_status" "ReviewStatus" NOT NULL DEFAULT 'NONE',
    "reviewed_by" UUID,
    "reviewed_at" TIMESTAMPTZ,
    "review_note" TEXT,
    "speed_kmh_estimate" REAL,
    "details" JSONB NOT NULL DEFAULT '{}',
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "deleted_at" TIMESTAMPTZ,
    "deleted_by" UUID,
    "delete_reason" TEXT,

    CONSTRAINT "violations_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "violation_riders" (
    "id" UUID NOT NULL,
    "violation_id" UUID NOT NULL,
    "label" "HeadLabel" NOT NULL,
    "conf" REAL NOT NULL,
    "bbox" INTEGER[],
    "position" TEXT,

    CONSTRAINT "violation_riders_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "ocr_reads" (
    "id" UUID NOT NULL,
    "violation_id" UUID NOT NULL,
    "frame_index" INTEGER,
    "raw_text" TEXT NOT NULL,
    "corrected_text" TEXT,
    "conf" REAL NOT NULL,

    CONSTRAINT "ocr_reads_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "evidence_files" (
    "id" UUID NOT NULL,
    "violation_id" UUID NOT NULL,
    "kind" "EvidenceKind" NOT NULL,
    "storage_path" TEXT NOT NULL,
    "mime_type" TEXT NOT NULL,
    "size_bytes" BIGINT NOT NULL,
    "sha256" CHAR(64) NOT NULL,
    "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "purged_at" TIMESTAMPTZ,

    CONSTRAINT "evidence_files_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "traffic_counts" (
    "camera_id" TEXT NOT NULL,
    "bucket_start" TIMESTAMPTZ NOT NULL,
    "motorcycle_count" INTEGER NOT NULL DEFAULT 0,
    "bicycle_count" INTEGER NOT NULL DEFAULT 0,

    CONSTRAINT "traffic_counts_pkey" PRIMARY KEY ("camera_id","bucket_start")
);

-- CreateTable
CREATE TABLE "audit_logs" (
    "id" BIGSERIAL NOT NULL,
    "at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "user_id" UUID,
    "actor_type" "ActorType" NOT NULL,
    "action" TEXT NOT NULL,
    "entity_type" TEXT,
    "entity_id" TEXT,
    "ip" TEXT,
    "details" JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT "audit_logs_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "users_email_key" ON "users"("email");

-- CreateIndex
CREATE UNIQUE INDEX "cameras_api_key_hash_key" ON "cameras"("api_key_hash");

-- CreateIndex
CREATE INDEX "violations_plate_text_idx" ON "violations"("plate_text");

-- CreateIndex
CREATE INDEX "violations_occurred_at_idx" ON "violations"("occurred_at");

-- CreateIndex
CREATE INDEX "violations_camera_id_occurred_at_idx" ON "violations"("camera_id", "occurred_at");

-- CreateIndex
CREATE INDEX "violation_riders_violation_id_idx" ON "violation_riders"("violation_id");

-- CreateIndex
CREATE INDEX "ocr_reads_violation_id_idx" ON "ocr_reads"("violation_id");

-- CreateIndex
CREATE INDEX "evidence_files_violation_id_idx" ON "evidence_files"("violation_id");

-- CreateIndex
CREATE INDEX "audit_logs_at_idx" ON "audit_logs"("at");

-- CreateIndex
CREATE INDEX "audit_logs_action_idx" ON "audit_logs"("action");

-- AddForeignKey
ALTER TABLE "violations" ADD CONSTRAINT "violations_camera_id_fkey" FOREIGN KEY ("camera_id") REFERENCES "cameras"("id") ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "violations" ADD CONSTRAINT "violations_reviewed_by_fkey" FOREIGN KEY ("reviewed_by") REFERENCES "users"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "violations" ADD CONSTRAINT "violations_deleted_by_fkey" FOREIGN KEY ("deleted_by") REFERENCES "users"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "violation_riders" ADD CONSTRAINT "violation_riders_violation_id_fkey" FOREIGN KEY ("violation_id") REFERENCES "violations"("id") ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "ocr_reads" ADD CONSTRAINT "ocr_reads_violation_id_fkey" FOREIGN KEY ("violation_id") REFERENCES "violations"("id") ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "evidence_files" ADD CONSTRAINT "evidence_files_violation_id_fkey" FOREIGN KEY ("violation_id") REFERENCES "violations"("id") ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "traffic_counts" ADD CONSTRAINT "traffic_counts_camera_id_fkey" FOREIGN KEY ("camera_id") REFERENCES "cameras"("id") ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "audit_logs" ADD CONSTRAINT "audit_logs_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "users"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- Audit log is append-only (PROJE.md 9.5, FR-24): reject UPDATE and DELETE at database level.
CREATE FUNCTION audit_logs_append_only() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only (% rejected)', TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_logs_no_update_delete
  BEFORE UPDATE OR DELETE ON "audit_logs"
  FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only();
