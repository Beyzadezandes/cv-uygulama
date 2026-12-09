import { useEffect, useRef } from 'react'

/**
 * Tarayıcının / telefonun Geri tuşu açık katmanı (karşılama, önizleme, panel) kapatır;
 * uygulamadan çıkmaz. Katman açılınca geçmişe aynı adresle bir adım eklenir; Geri o adımı
 * tüketip katmanı kapatır. Katman düğmeyle kapatılırsa eklenen adım sessizce geri alınır.
 *
 * Uygulamanın kendi `popstate` işleyicisi önce `consumeBack()` çağırır: true dönerse olay
 * bir katmana aittir ve ekran değiştirilmez.
 */
type Entry = { id: number; close: () => void }
const stack: Entry[] = []
let silentPops = 0
let nextId = 1

export function consumeBack(): boolean {
  if (silentPops > 0) {
    silentPops--
    return true
  }
  const top = stack.pop()
  if (!top) return false
  top.close()
  return true
}

export function useBackClose(open: boolean, onClose: () => void) {
  const closeRef = useRef(onClose)
  useEffect(() => {
    closeRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!open) return
    const entry: Entry = { id: nextId++, close: () => closeRef.current() }
    stack.push(entry)
    window.history.pushState({ kz: 'overlay', id: entry.id }, '', window.location.href)
    return () => {
      // Düğmeyle/Escape ile kapandı: eklenen geçmiş adımını geri al (Geri ile kapandıysa zaten alındı).
      const index = stack.indexOf(entry)
      if (index >= 0) {
        stack.splice(index, 1)
        if ((window.history.state as { id?: number } | null)?.id === entry.id) {
          silentPops++
          window.history.back()
        }
      }
    }
  }, [open])
}
