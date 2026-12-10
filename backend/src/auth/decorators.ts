import { createParamDecorator, ExecutionContext, SetMetadata } from '@nestjs/common';
import type { Role } from '../generated/prisma/enums.js';

export const IS_PUBLIC = 'isPublic';
export const ROLES = 'roles';

/** Skip the global JWT check (login; camera-key routes add CameraKeyGuard instead). */
export const Public = () => SetMetadata(IS_PUBLIC, true);

/** Allowed roles (PROJE.md 9.2). Without @Roles any signed-in user may call the route. */
export const Roles = (...roles: Role[]) => SetMetadata(ROLES, roles);

export interface AuthUser {
  id: string;
  email: string;
  fullName: string;
  role: Role;
}

export const CurrentUser = createParamDecorator(
  (_: unknown, ctx: ExecutionContext): AuthUser => ctx.switchToHttp().getRequest().user,
);
