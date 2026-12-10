import { Transform, Type } from 'class-transformer';
import { IsDate, IsIn, IsOptional, IsString, Matches, MaxLength, MinLength } from 'class-validator';
import { PageQuery } from '../common/pagination.js';
import { normalizePlate } from '../common/plate.js';

const trim = ({ value }: { value: unknown }) => (typeof value === 'string' ? value.trim() : value);
const plate = ({ value }: { value: unknown }) => (typeof value === 'string' ? normalizePlate(value) : value);

export class ViolationQueryDto extends PageQuery {
  @IsOptional() @Type(() => Date) @IsDate() from?: Date;
  @IsOptional() @Type(() => Date) @IsDate() to?: Date;
  @IsOptional() @Matches(/^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*$/) cameraId?: string;
  @IsOptional() @IsIn(['READ', 'UNREADABLE', 'NO_PLATE']) plateStatus?: 'READ' | 'UNREADABLE' | 'NO_PLATE';
  @IsOptional() @IsIn(['NONE', 'PENDING', 'CONFIRMED', 'REJECTED']) reviewStatus?: 'NONE' | 'PENDING' | 'CONFIRMED' | 'REJECTED';
  /** Exact plate (normalised: spaces and case do not matter). */
  @IsOptional() @Transform(plate) @IsString() @MinLength(1) @MaxLength(16) plate?: string;
}

export class ReviewDto {
  @IsIn(['CONFIRMED', 'REJECTED'])
  decision: 'CONFIRMED' | 'REJECTED';

  /** Corrected plate (FR-26); normalised and checked against the Turkish format. */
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
