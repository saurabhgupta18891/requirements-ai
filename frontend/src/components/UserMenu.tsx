import { UserButton } from '@clerk/clerk-react'
import { authEnabled } from '../utils/auth'

/** Clerk's account menu (profile, sign out); nothing in local mode. */
export default function UserMenu() {
  if (!authEnabled) return null
  return <UserButton />
}
