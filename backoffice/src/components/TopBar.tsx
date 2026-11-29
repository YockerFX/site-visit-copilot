import { useState, useRef, useEffect } from 'react'
import {
  ChevronLeft,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  Download,
  FileText,
  MoreHorizontal,
  RefreshCw,
  RotateCcw,
  Send,
  BarChart3,
  Check,
  Pencil,
  LogOut,
} from 'lucide-react'
import type { VisitRecord } from '@/types/visit'
import { roleLabel } from '@/lib/api'
import type { SessionUser } from '@/lib/api'

interface TopBarProps {
  visit: VisitRecord
  visitIndex: number
  totalVisits: number
  editMode: boolean
  onToggleEditMode: () => void
  onOpenVisitList: () => void
  onNavigateVisit: (direction: 'prev' | 'next') => void
  onOpenFollowUpModal: () => void
  onExportJson: () => void
  onRerunPipeline: () => void
  onOpenEvalModal: () => void
  onCreateOfferDraft: () => void
  onResetDemo: () => void
  user?: SessionUser | null
  canEdit: boolean
  onSignOut: () => void
}

export function TopBar({
  visit,
  visitIndex,
  totalVisits,
  editMode,
  onToggleEditMode,
  onOpenVisitList,
  onNavigateVisit,
  onOpenFollowUpModal,
  onExportJson,
  onRerunPipeline,
  onOpenEvalModal,
  onCreateOfferDraft,
  onResetDemo,
  user,
  canEdit,
  onSignOut,
}: TopBarProps) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function handleOutsideClick(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [])

  return (
    <header className="sticky top-0 z-30 border-b border-[#E4E4E7] bg-[#FDFDFB]">
      <div className="mx-auto flex h-15 max-w-[1260px] items-center justify-between px-4 sm:px-6">
        {/* Left breadcrumb mirroring Shopify "Bestellungen / S-1390" with Reonic brand mark */}
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={onOpenVisitList}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#3F3F46] transition-colors hover:bg-[#E4E4E7] cursor-pointer"
            title="Zur Besuchsübersicht"
            aria-label="Zur Besuchsübersicht"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onOpenVisitList}
            className="inline-flex items-center gap-2 rounded-full px-2.5 py-1 text-[13px] font-medium text-[#3F3F46] transition-colors hover:bg-[#E4E4E7] cursor-pointer"
          >
            <span className="flex h-5 w-5 items-center justify-center rounded-md bg-[#1B1D20] text-[#FDFDFB]">
              <ClipboardList className="h-3 w-3" />
            </span>
            <span>Vor-Ort-Besuche</span>
          </button>

          <span className="text-[#A1A1AA] select-none">/</span>

          <span className="truncate text-[13px] font-semibold text-[#1B1D20] tabular-nums">
            {visit.orderNumber}
          </span>

          <span className="hidden md:inline text-[12px] text-[#6B6B73]">Copilot</span>
        </div>

        {/* Right action pills mirroring "Rückerstattung | Bearbeiten | Weitere Aktionen | ^ v" */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenFollowUpModal}
            className="shopify-pill-btn hidden sm:inline-flex"
          >
            <Send className="h-3.5 w-3.5 text-[#3F3F46]" />
            <span>Nachforderung</span>
          </button>

          <button
            type="button"
            onClick={onToggleEditMode}
            disabled={!canEdit}
            title={canEdit ? undefined : 'Nur Planer dürfen Felder bearbeiten.'}
            className={
              editMode
                ? 'shopify-primary-pill'
                : 'shopify-pill-btn'
            }
          >
            {editMode ? (
              <>
                <Check className="h-3.5 w-3.5" />
                <span>Fertig</span>
              </>
            ) : (
              <>
                <Pencil className="h-3.5 w-3.5 text-[#3F3F46]" />
                <span>Bearbeiten</span>
              </>
            )}
          </button>

          <div className="relative" ref={menuRef}>
            <button
              type="button"
              onClick={() => setMenuOpen((prev) => !prev)}
              className="shopify-pill-btn"
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              <span className="hidden sm:inline">Weitere Aktionen</span>
              <MoreHorizontal className="h-4 w-4 sm:hidden" />
              <ChevronDown className="h-3.5 w-3.5 text-[#6B6B73]" />
            </button>

            {menuOpen && (
              <div
                role="menu"
                className="absolute right-0 mt-2 w-64 origin-top-right rounded-[10px] border border-[#E4E4E7] bg-white p-1.5"
              >
                <div className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6B6B73]">
                  Backoffice & Reonic
                </div>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onCreateOfferDraft()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-[10px] px-2.5 py-2 text-left text-[13px] text-[#1B1D20] hover:bg-[#F4F4F5] cursor-pointer"
                >
                  <FileText className="h-4 w-4 text-[#3F3F46]" />
                  <span>Angebots-Entwurf in Reonic</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onExportJson()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-[10px] px-2.5 py-2 text-left text-[13px] text-[#1B1D20] hover:bg-[#F4F4F5] cursor-pointer"
                >
                  <Download className="h-4 w-4 text-[#3F3F46]" />
                  <span>Checkliste als JSON exportieren</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onRerunPipeline()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-[10px] px-2.5 py-2 text-left text-[13px] text-[#1B1D20] hover:bg-[#F4F4F5] cursor-pointer"
                >
                  <RefreshCw className="h-4 w-4 text-[#3F3F46]" />
                  <span>KI-Pipeline neu ausführen</span>
                </button>
                <div className="my-1 border-t border-[#E4E4E7]" />
                <div className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6B6B73]">
                  Qualität & Demo
                </div>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onOpenEvalModal()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-[10px] px-2.5 py-2 text-left text-[13px] text-[#1B1D20] hover:bg-[#F4F4F5] cursor-pointer"
                >
                  <BarChart3 className="h-4 w-4 text-[#3F3F46]" />
                  <span>Eval-Scorecard (ClickHouse)</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onResetDemo()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-[10px] px-2.5 py-2 text-left text-[13px] text-[#6B6B73] hover:bg-[#F4F4F5] cursor-pointer"
                >
                  <RotateCcw className="h-4 w-4 text-[#6B6B73]" />
                  <span>Demo-Stand zurücksetzen</span>
                </button>
              </div>
            )}
          </div>

          {user && (
            <div className="flex items-center gap-2 border-l border-[#E4E4E7] pl-3">
              <span className="hidden text-[13px] leading-tight text-[#3F3F46] md:block">
                <span className="font-semibold text-[#1B1D20]">{user.display_name}</span>
                <span className="text-[#6B6B73]"> · {roleLabel(user.role)}</span>
              </span>
              <button type="button" onClick={onSignOut} className="shopify-pill-btn">
                <LogOut className="h-3.5 w-3.5 text-[#3F3F46]" />
                <span>Abmelden</span>
              </button>
            </div>
          )}

          {/* Prev/Next visit chevrons matching Shopify top right */}
          <div className="hidden sm:inline-flex items-center rounded-full border border-[#E4E4E7] bg-white">
            <button
              type="button"
              onClick={() => onNavigateVisit('prev')}
              disabled={totalVisits <= 1}
              className="flex h-8 w-8 items-center justify-center rounded-l-full text-[#3F3F46] transition-colors hover:bg-[#F4F4F5] disabled:opacity-40 cursor-pointer"
              title={`Vorheriger Besuch (${visitIndex + 1}/${totalVisits})`}
              aria-label="Vorheriger Besuch"
            >
              <ChevronUp className="h-3.5 w-3.5" />
            </button>
            <div className="h-4 w-px bg-[#E4E4E7]" />
            <button
              type="button"
              onClick={() => onNavigateVisit('next')}
              disabled={totalVisits <= 1}
              className="flex h-8 w-8 items-center justify-center rounded-r-full text-[#3F3F46] transition-colors hover:bg-[#F4F4F5] disabled:opacity-40 cursor-pointer"
              title={`Nächster Besuch (${visitIndex + 1}/${totalVisits})`}
              aria-label="Nächster Besuch"
            >
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </header>
  )
}
