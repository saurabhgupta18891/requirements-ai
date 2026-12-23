import type { ReactNode } from 'react'
import { SignIn, SignedIn, SignedOut, useAuth } from '@clerk/clerk-react'
import { authEnabled, setTokenGetter } from '../utils/auth'

/** Registers the Clerk session token with the API client for everything rendered below it. */
function TokenBridge({ children }: { children: ReactNode }) {
  const { getToken } = useAuth()
  // Set while rendering (not in an effect): child queries fire in their own effects, which run
  // before this component's effects, and they must already find the token getter.
  setTokenGetter(() => getToken())
  return <>{children}</>
}

/** Shows the Clerk sign-in screen to signed-out visitors; in local mode (no Clerk key) it renders its children. */
export default function AuthGate({ children }: { children: ReactNode }) {
  if (!authEnabled) return <>{children}</>
  return (
    <>
      <SignedOut>
        <div className="min-h-screen bg-base flex flex-col items-center justify-center gap-6 p-6">
          <h1 className="font-display font-semibold text-2xl text-cobalt tracking-tight">RequirementsAI</h1>
          <SignIn routing="hash" />
        </div>
      </SignedOut>
      <SignedIn>
        <TokenBridge>{children}</TokenBridge>
      </SignedIn>
    </>
  )
}
