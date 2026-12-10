import { Transform } from 'class-transformer';
import { IsBoolean, IsEmail, IsIn, IsOptional, IsString, MaxLength, MinLength } from 'class-validator';
import { MIN_PASSWORD_LENGTH } from '../auth/password.js';

export const ROLE_VALUES = ['ADMIN', 'OPERATOR', 'AUDITOR'] as const;
type RoleValue = (typeof ROLE_VALUES)[number];

const lower = ({ value }: { value: unknown }) => (typeof value === 'string' ? value.trim().toLowerCase() : value);
const trim = ({ value }: { value: unknown }) => (typeof value === 'string' ? value.trim() : value);

export class CreateUserDto {
  @Transform(lower) @IsEmail() @MaxLength(254)
  email: string;

  @IsString() @MinLength(MIN_PASSWORD_LENGTH) @MaxLength(200)
  password: string;

  @Transform(trim) @IsString() @MinLength(1) @MaxLength(120)
  fullName: string;

  @IsIn(ROLE_VALUES)
  role: RoleValue;
}

export class UpdateUserDto {
  @IsOptional() @Transform(trim) @IsString() @MinLength(1) @MaxLength(120)
  fullName?: string;

  @IsOptional() @IsIn(ROLE_VALUES)
  role?: RoleValue;

  @IsOptional() @IsBoolean()
  isActive?: boolean;

  @IsOptional() @IsString() @MinLength(MIN_PASSWORD_LENGTH) @MaxLength(200)
  password?: string;
}
