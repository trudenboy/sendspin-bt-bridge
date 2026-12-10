let bodyScrollLocks = 0

/** Lock body scroll with reference counting so nested overlays keep scroll locked. */
export function lockBodyScroll(): void {
  if (typeof document === 'undefined') return
  // Recover gracefully if an external caller or test stripped overflow-hidden manually.
  if (bodyScrollLocks > 0 && !document.body.classList.contains('overflow-hidden')) {
    bodyScrollLocks = 0
  }
  bodyScrollLocks += 1
  document.body.classList.add('overflow-hidden')
}

/** Release one body scroll lock, removing overflow-hidden only when none remain. */
export function unlockBodyScroll(): void {
  if (typeof document === 'undefined') return
  bodyScrollLocks = Math.max(0, bodyScrollLocks - 1)
  if (bodyScrollLocks === 0) {
    document.body.classList.remove('overflow-hidden')
  }
}

/** Reset the lock counter (primarily for unit tests). */
export function resetBodyScrollLocks(): void {
  bodyScrollLocks = 0
  if (typeof document !== 'undefined') {
    document.body.classList.remove('overflow-hidden')
  }
}

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function isElementVisible(el: HTMLElement, boundary?: HTMLElement | null): boolean {
  let cur: HTMLElement | null = el
  while (cur) {
    if (
      cur.hasAttribute('hidden') ||
      cur.getAttribute('aria-hidden') === 'true' ||
      cur.style.display === 'none' ||
      cur.style.visibility === 'hidden' ||
      cur.classList.contains('hidden')
    ) {
      return false
    }
    if (typeof window !== 'undefined' && typeof window.getComputedStyle === 'function') {
      const style = window.getComputedStyle(cur)
      if (style.display === 'none' || style.visibility === 'hidden') {
        return false
      }
    }
    if (cur === boundary) break
    cur = cur.parentElement
  }
  return true
}

/** Return visible, non-disabled focusable elements inside a container. */
export function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter((el) =>
    isElementVisible(el, container),
  )
}
