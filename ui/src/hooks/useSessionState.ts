import { useEffect, useState } from 'react'

/**
 * Sekme açık kaldığı sürece korunan durum (sessionStorage).
 * Sayfalar arasında gidip Geri ile dönüldüğünde filtreler, sıralama ve son işlem
 * sonucu kaybolmaz; sekme kapanınca temizlenir.
 */
export function useSessionState<T>(key: string, initial: T): [T, (value: T | ((prev: T) => T)) => void] {
  const storageKey = `kariyerizi:${key}`
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = sessionStorage.getItem(storageKey)
      return raw === null ? initial : (JSON.parse(raw) as T)
    } catch {
      return initial
    }
  })
  useEffect(() => {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(value))
    } catch {
      /* depolama doluysa durum yalnızca bellekte kalır */
    }
  }, [storageKey, value])
  return [value, setValue]
}
