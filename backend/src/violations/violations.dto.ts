import { Transform, Type } from 'class-transformer';
import { IsDate, IsIn, IsOptional, IsString, Matches, MaxLength, MinLength } from 'class-validator';
import { PageQuery } from '../common/pagination.js';
import { normalizePlate } from '../common/plate.js';

const trim = ({ value }: { value: unknown }) => (typeof value === 'string' ? value.trim() : value);
const plate = ({ value }: { value: unknown }) => (typeof value === 'string' ? normalizePlate(value) : value);

export const REVIEW_STATUSES = ['PENDING', 'CONFIRMED', 'REJECTED', 'PLATE_UNIDENTIFIED'] as const;
export const REVIEW_DECISIONS = ['CONFIRMED', 'REJECTED', 'PLATE_UNIDENTIFIED'] as const;
export type ReviewDecision = (typeof REVIEW_DECISIONS)[number];

export class ViolationQueryDto extends PageQuery {
  @IsOptional() @Type(() => Date) @IsDate() from?: Date;
  @IsOptional() @Type(() => Date) @IsDate() to?: Date;
  @IsOptional() @Matches(/^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*$/) cameraId?: string;
  @IsOptional() @IsIn(['READ', 'UNREADABLE', 'NO_PLATE']) plateStatus?: 'READ' | 'UNREADABLE' | 'NO_PLATE';
  @IsOptional() @IsIn(REVIEW_STATUSES) reviewStatus?: (typeof REVIEW_STATUSES)[number];
  /** Exact confirmed plate (normalised: spaces and case do not matter). Unconfirmed OCR suggestions are not searchable (decision 81). */
  @IsOptional() @Transform(plate) @IsString() @MinLength(1) @MaxLength(16) plate?: string;
  /** desc: newest first (default); asc: oldest first, the review queue order. */
  @IsOptional() @IsIn(['asc', 'desc']) order?: 'asc' | 'desc';
}

/**
 * Officer decision (decisions 74, 79). CONFIRMED needs the final plate: the OCR suggestion is
 * used when plateText is omitted; PLATE_UNIDENTIFIED = a violation whose plate nobody can read.
 */
export class ReviewDto {
  @IsIn(REVIEW_DECISIONS)
  decision: ReviewDecision;

  /** Final plate (FR-26); normalised and checked against the Turkish format. */
  @IsOptional() @Transform(plate) @IsString() @MaxLength(16)
  plateText?: string;

  @IsOptional() @Transform(trim) @IsString() @MaxLength(1000)
  note?: string;
}

export class DeleteViolationDto {
  /** Soft delete needs a reason (FR-23, 9.5). */
  @Transform(trim) @IsString() @MinLength(5) @MaxLength(1000)
  reason: string;
}
