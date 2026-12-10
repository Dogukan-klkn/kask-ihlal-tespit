// PROJE.md 18.5. Read once; a missing value is reported on screen instead of failing silently.
export interface AppConfig {
  apiUrl: string;
  wsUrl: string;
}

export function readConfig(env: Record<string, string | undefined> = import.meta.env): AppConfig {
  const missing = ['VITE_API_URL', 'VITE_WS_URL'].filter((k) => !env[k]?.trim());
  if (missing.length) throw new Error(`missing frontend setting(s): ${missing.join(', ')} (copy frontend/.env.example to frontend/.env)`);
  return { apiUrl: env.VITE_API_URL!.trim().replace(/\/+$/, ''), wsUrl: env.VITE_WS_URL!.trim().replace(/\/+$/, '') };
}
