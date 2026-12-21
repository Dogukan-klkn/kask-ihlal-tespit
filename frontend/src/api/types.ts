import type { Role } from '../lib/access';
import type { ViolationSummary } from '../lib/format';
import type { PlateFormat } from '../lib/plate';

export interface User {
  id: string;
  email: string;
  fullName: string;
  role: Role;
  isActive?: boolean;
  createdAt?: string;
}

export interface Page<T> {
  total: number;
  page: number;
  pageSize: number;
  items: T[];
}

export interface LiveCamera {
  id: string;
  name: string;
  location: string | null;
  streamUrl: string | null;
  status: string;
  lastSeenAt: string | null;
}

export interface Camera extends LiveCamera {
  config: Record<string, unknown>;
  plateFormat: PlateFormat;
}

export interface ViolationListItem extends ViolationSummary {
  violationType: string;
  trackId: number;
  decisionConf: number;
  plateConf: number | null;
  createdAt: string;
  confirmedPlate: string | null;
  plateSource: PlateSource | null;
  needsManualReview: boolean;
}

export type PlateSource = 'OCR_ACCEPTED' | 'OFFICER_CORRECTED' | 'OFFICER_ENTERED';
export type ReviewDecision = 'CONFIRMED' | 'REJECTED' | 'PLATE_UNIDENTIFIED';

export interface EvidenceFile {
  id: string;
  kind: 'ORIGINAL' | 'ANNOTATED' | 'PLATE' | 'CLIP' | 'MANIFEST';
  mimeType: string;
  sizeBytes: number;
  sha256: string;
  createdAt: string;
  purgedAt: string | null;
  url: string | null;
}

export interface ViolationDetail extends Omit<ViolationListItem, 'thumbnailUrl'> {
  speedKmhEstimate: number | null;
  details: Record<string, unknown>;
  reviewedAt: string | null;
  reviewNote: string | null;
  reviewedBy: { id: string; fullName: string } | null;
  camera: { id: string; name: string; location: string | null; plateFormat: PlateFormat };
  riders: { label: 'helmet' | 'no_helmet'; conf: number; bbox: number[]; position: string | null }[];
  ocrReads: { frameIndex: number | null; rawText: string; correctedText: string | null; conf: number }[];
  files: EvidenceFile[];
}

export interface VerifyResult {
  fileId: string;
  kind: string;
  expected: string;
  actual: string | null;
  match: boolean | null;
  purged: boolean;
  error?: string;
  checkedAt: string;
}

export interface AuditEntry {
  id: string;
  at: string;
  userId: string | null;
  actorType: string;
  action: string;
  entityType: string | null;
  entityId: string | null;
  ip: string | null;
  details: Record<string, unknown> | null;
}

export interface StatsSummary {
  from: string;
  to: string;
  timezone: string;
  /** Officer-confirmed violations (CONFIRMED + PLATE_UNIDENTIFIED), the official count. */
  totalViolations: number;
  detectedViolations: number;
  pendingReview: number;
  rejectedViolations: number;
  plateUnidentified: number;
  motorcycleCount: number;
  bicycleCount: number;
  violationRate: number | null;
  ocrReadRate: number | null;
  ocrAcceptedRate: number | null;
}
