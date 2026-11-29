import type { ReactNode } from 'react'
import { useAuth } from '@/lib/auth'
import { PLANNER_ONLY_HINT } from '@/lib/session'

// Natively disables every button/input inside for consultants (fieldset[disabled]) and explains why.
// Renders with display: contents so layout is unchanged; see the fieldset:disabled rule in index.css.
export function PlannerOnly({ children, block, className }: { children: ReactNode; block?: boolean; className?: string }) {
  const { canPlan } = useAuth()
  return (
    <fieldset
      disabled={!canPlan}
      title={canPlan ? undefined : PLANNER_ONLY_HINT}
      className={['planner-only', block ? 'planner-only-block' : '', className ?? ''].join(' ').trim()}
    >
      {children}
    </fieldset>
  )
}
