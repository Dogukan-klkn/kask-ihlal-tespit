import { Transform } from 'class-transformer';
import { IsBoolean, IsObject, IsOptional, IsString, IsUrl, Matches, MaxLength, MinLength } from 'class-validator';

const trim = ({ value }: { value: unknown }) => (typeof value === 'string' ? value.trim() : value);

// Same identifiers the edge configs use (edge/config/camXX.yaml: camera.id), e.g. CAM-01.
export const CAMERA_ID = /^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*$/;

export class CreateCameraDto {
  @Transform(trim) @Matches(CAMERA_ID, { message: 'id must look like CAM-01 (upper case, digits, dashes)' }) @MaxLength(32)
  id: string;

  @Transform(trim) @IsString() @MinLength(1) @MaxLength(120)
  name: string;

  @IsOptional() @Transform(trim) @IsString() @MaxLength(200)
  location?: string;

  @IsOptional() @IsUrl({ require_tld: false, protocols: ['http', 'https'] }) @MaxLength(500)
  streamUrl?: string;

  @IsOptional() @IsObject()
  config?: Record<string, unknown>;
}

export class UpdateCameraDto {
  @IsOptional() @Transform(trim) @IsString() @MinLength(1) @MaxLength(120)
  name?: string;

  @IsOptional() @Transform(trim) @IsString() @MaxLength(200)
  location?: string;

  @IsOptional() @IsUrl({ require_tld: false, protocols: ['http', 'https'] }) @MaxLength(500)
  streamUrl?: string;

  @IsOptional() @IsObject()
  config?: Record<string, unknown>;

  /** Issue a new API key; the old one stops working immediately. */
  @IsOptional() @IsBoolean()
  rotateKey?: boolean;
}
