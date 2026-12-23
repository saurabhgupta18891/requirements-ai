/**
 * Authentication wiring. With VITE_CLERK_PUBLISHABLE_KEY set the app requires a Clerk login;
 * without it the app runs in local mode (no login), matching a backend with AUTH_ENABLED=false.
 */
export const CLERK_PUBLISHABLE_KEY = (import.meta.env.VITE_CLERK_PUBLISHABLE_KEY as string | undefined) || undefined
export const authEnabled = Boolean(CLERK_PUBLISHABLE_KEY)

type TokenGetter = () => Promise<string | null>

let getter: TokenGetter | null = null

/** Called by the signed-in shell so API calls can attach the current Clerk session token. */
export function setTokenGetter(fn: TokenGetter | null): void {
  getter = fn
}

/** The current session token, or null when signed out / in local mode. */
export async function getAuthToken(): Promise<string | null> {
  return getter ? getter() : null
}
