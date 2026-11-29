import { useState, useRef, useEffect } from 'react'
import {
  ChevronLeft,
  ChevronDown,
  ChevronUp,
  Download,
  FileText,
  MoreHorizontal,
  RefreshCw,
  RotateCcw,
  Send,
  BarChart3,
  Check,
  Pencil,
  Sparkles,
  Plus,
  HardDriveDownload,
} from 'lucide-react'
import type { VisitRecord } from '@/types/visit'
import { useAuth } from '@/lib/auth'
import { PLANNER_ONLY_HINT, roleLabel } from '@/lib/session'

interface TopBarProps {
  visit: VisitRecord
  visitIndex: number
  totalVisits: number
  editMode: boolean
  onToggleEditMode: () => void
  onOpenVisitList: () => void
  onOpenNewVisitModal: () => void
  onNavigateVisit: (direction: 'prev' | 'next') => void
  onOpenFollowUpModal: () => void
  onExportJson: () => void
  onDownloadSyncPack: () => void
  onRerunPipeline: () => void
  onOpenEvalModal: () => void
  onCreateOfferDraft: () => void
  onResetDemo: () => void
}

export function TopBar({
  visit,
  visitIndex,
  totalVisits,
  editMode,
  onToggleEditMode,
  onOpenVisitList,
  onOpenNewVisitModal,
  onNavigateVisit,
  onOpenFollowUpModal,
  onExportJson,
  onDownloadSyncPack,
  onRerunPipeline,
  onOpenEvalModal,
  onCreateOfferDraft,
  onResetDemo,
}: TopBarProps) {
  const [menuOpen, setMenuOpen] = useState(false)
  const { user, canPlan, logout } = useAuth()
  const [loggingOut, setLoggingOut] = useState(false)
  const gate = canPlan ? {} : { disabled: true, title: PLANNER_ONLY_HINT }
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
    <header className="sticky top-0 z-30 border-b border-[#E6E3DC] bg-[#FBFAF7]/92 backdrop-blur-md">
      <div className="mx-auto flex h-15 max-w-[1260px] items-center justify-between px-4 sm:px-6">
        {/* Left breadcrumb mirroring Shopify "Bestellungen / S-1390" with Reonic brand mark */}
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={onOpenVisitList}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#52525B] transition-colors hover:bg-[#ECE9E1] cursor-pointer"
            title="Zur Besuchsübersicht"
            aria-label="Zur Besuchsübersicht"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onOpenVisitList}
            className="inline-flex items-center gap-2 whitespace-nowrap rounded-full px-2.5 py-1 text-[13px] font-medium text-[#3F3F46] transition-colors hover:bg-[#ECE9E1] cursor-pointer"
          >
            <img
              src="/favicon.svg"
              alt="Reonic Copilot"
              className="h-6 w-6 rounded-md"
            />
            <span>Vor-Ort-Besuche</span>
          </button>

          <span className="text-[#C8C4BC] select-none">/</span>

          <span className="truncate text-[13px] font-semibold text-[#1B1D20] tabular-nums">
            {visit.orderNumber}
          </span>

          <span className="hidden md:inline-flex items-center gap-1.5 rounded-full bg-[#EEF5FF] px-2.5 py-0.5 text-[11px] font-semibold text-[#1C71EF]">
            <Sparkles className="h-3 w-3 text-[#1C71EF]" />
            reonic · v1.0.0
          </span>
        </div>

        {/* Right action pills */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenNewVisitModal}
            className="shopify-pill-btn hidden whitespace-nowrap md:inline-flex border-[#BFDBFE] bg-[#EEF5FF]/70 text-[#1C71EF] hover:bg-[#EEF5FF] disabled:cursor-not-allowed disabled:opacity-45"
            {...gate}
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Neuer Besuch (D1)</span>
          </button>

          <button
            type="button"
            onClick={onOpenFollowUpModal}
            className="shopify-pill-btn hidden sm:inline-flex disabled:cursor-not-allowed disabled:opacity-45"
            {...gate}
          >
            <Send className="h-3.5 w-3.5 text-[#555555]" />
            <span>Nachforderung</span>
          </button>

          <button
            type="button"
            onClick={onToggleEditMode}
            className={`${editMode ? 'shopify-primary-pill' : 'shopify-pill-btn'} disabled:cursor-not-allowed disabled:opacity-45`}
            {...gate}
          >
            {editMode ? (
              <>
                <Check className="h-3.5 w-3.5" />
                <span>Fertig</span>
              </>
            ) : (
              <>
                <Pencil className="h-3.5 w-3.5 text-[#555555]" />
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
              <ChevronDown className="h-3.5 w-3.5 text-[#616161]" />
            </button>

            {menuOpen && (
              <div
                role="menu"
                className="absolute right-0 mt-2 w-68 origin-top-right rounded-2xl border border-[#E5E5E5] bg-white p-1.5 shadow-lg shadow-black/8"
              >
                <div className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#8A8A8A]">
                  Backoffice & Reonic
                </div>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onOpenNewVisitModal()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-[13px] font-medium text-[#1C71EF] hover:bg-[#EEF5FF] cursor-pointer disabled:cursor-not-allowed disabled:opacity-45"
                  {...gate}
                >
                  <Plus className="h-4 w-4" />
                  <span>Neuer Besuch (D1 Intake)</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onCreateOfferDraft()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer disabled:cursor-not-allowed disabled:opacity-45"
                  {...gate}
                >
                  <FileText className="h-4 w-4 text-[#555555]" />
                  <span>Angebots-Entwurf in Reonic</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onExportJson()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer disabled:cursor-not-allowed disabled:opacity-45"
                  {...gate}
                >
                  <Download className="h-4 w-4 text-[#555555]" />
                  <span>Strict Reonic UUID Export (JSON)</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onDownloadSyncPack()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer"
                >
                  <HardDriveDownload className="h-4 w-4 text-[#555555]" />
                  <span>Offline Sync-Pack (&lt; 150 KB)</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onRerunPipeline()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer disabled:cursor-not-allowed disabled:opacity-45"
                  {...gate}
                >
                  <RefreshCw className="h-4 w-4 text-[#555555]" />
                  <span>KI-Pipeline neu ausführen</span>
                </button>
                <div className="my-1 border-t border-[#EFEFEF]" />
                <div className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#8A8A8A]">
                  Qualität & Demo
                </div>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onOpenEvalModal()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer disabled:cursor-not-allowed disabled:opacity-45"
                  {...gate}
                >
                  <BarChart3 className="h-4 w-4 text-[#555555]" />
                  <span>Eval-Scorecard & 10-Bin ECE</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false)
                    onResetDemo()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#616161] hover:bg-[#F5F5F5] cursor-pointer"
                >
                  <RotateCcw className="h-4 w-4 text-[#616161]" />
                  <span>Demo-Stand zurücksetzen</span>
                </button>
              </div>
            )}
          </div>

          {user && (
            <div className="flex items-center gap-2 border-l border-[#E6E3DC] pl-3 text-[12.5px]">
              <span className="hidden whitespace-nowrap font-medium text-[#3F3F46] md:inline">
                {user.display_name} · {roleLabel(user.role)}
              </span>
              <button
                type="button"
                onClick={() => {
                  setLoggingOut(true)
                  void logout()
                }}
                disabled={loggingOut}
                className="shopify-pill-btn disabled:opacity-45"
              >
                Abmelden
              </button>
            </div>
          )}

          {/* Prev/Next visit chevrons matching Shopify top right */}
          <div className="hidden sm:inline-flex items-center rounded-full border border-[#E2E2E2] bg-white shadow-xs">
            <button
              type="button"
              onClick={() => onNavigateVisit('prev')}
              disabled={totalVisits <= 1}
              className="flex h-8 w-8 items-center justify-center rounded-l-full text-[#4A4A4A] transition-colors hover:bg-[#F5F5F5] disabled:opacity-40 cursor-pointer"
              title={`Vorheriger Besuch (${visitIndex + 1}/${totalVisits})`}
              aria-label="Vorheriger Besuch"
            >
              <ChevronUp className="h-3.5 w-3.5" />
            </button>
            <div className="h-4 w-px bg-[#E5E5E5]" />
            <button
              type="button"
              onClick={() => onNavigateVisit('next')}
              disabled={totalVisits <= 1}
              className="flex h-8 w-8 items-center justify-center rounded-r-full text-[#4A4A4A] transition-colors hover:bg-[#F5F5F5] disabled:opacity-40 cursor-pointer"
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
