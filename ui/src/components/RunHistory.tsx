import { useCallback, useEffect, useState } from 'react'
import { api } from '../services/api'
import { Badge, Card, EmptyState } from './ui'
import type { ScrapeRunView } from '../types'

const TRIGGER_LABELS: Record<string, string> = {
  manual: 'Elle',
  auto: 'Zamanlanmış',
  selection: 'Seçim tetikli',
}

/** Canlı kayıt geçmişi: otomatik toplama turları. Yalnızca Yönetim Paneli'nde (sunucu da yönetici ister). */
export default function RunHistory() {
  const [runs, setRuns] = useState<ScrapeRunView[]>([])
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setRuns(await api.autoCollectRuns(30))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kayıt geçmişi alınamadı.')
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => {
      if (!document.hidden) void load()
    }, 20_000)
    return () => window.clearInterval(timer)
  }, [load])

  return (
    <>
      {error && <div className="small" style={{ color: 'var(--danger)' }}>{error}</div>}
      <Card
        title="Canlı kayıt geçmişi"
        subtitle={`Otomatik toplama turları · ${runs.length} kayıt`}
        actions={
          <button className="btn btn-sm btn-ghost" type="button" onClick={() => void load()}>
            Geçmişi Yenile
          </button>
        }
        bodyless
      >
        {runs.length === 0 ? (
          <EmptyState message="Henüz otomatik toplama çalışması kaydedilmedi." />
        ) : (
          <div className="card-body scroll-y">
            <table className="table">
              <thead>
                <tr>
                  <th>Başlangıç</th>
                  <th>Tetik</th>
                  <th>Mod</th>
                  <th>Kaynak</th>
                  <th>Çekilen</th>
                  <th>Eklenen</th>
                  <th>Güncellenen</th>
                  <th>Analiz</th>
                  <th>Seçilen</th>
                  <th>Durum</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td className="small">{new Date(run.started_at).toLocaleString('tr-TR')}</td>
                    <td className="small">{TRIGGER_LABELS[run.trigger] ?? run.trigger}</td>
                    <td className="small">{run.mode === 'live' ? 'canlı' : 'kayıtlı'}</td>
                    <td className="small">{run.sources.length ? run.sources.join(', ') : '—'}</td>
                    <td className="small">{run.fetched}</td>
                    <td className="small">{run.inserted}</td>
                    <td className="small">{run.updated ?? 0}</td>
                    <td className="small">{run.analyzed}</td>
                    <td className="small">{run.selected}</td>
                    <td>
                      <Badge
                        tone={
                          run.status === 'ok'
                            ? 'success'
                            : run.status === 'partial'
                              ? 'warning'
                              : 'danger'
                        }
                      >
                        {run.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {runs.some((run) => (run.notes ?? []).length > 0) && (
              <div className="stack" style={{ gap: 6, marginTop: 12 }}>
                {runs
                  .filter((run) => (run.notes ?? []).length > 0)
                  .slice(0, 5)
                  .map((run) => (
                    <div key={`note-${run.id}`} className="small muted">
                      {new Date(run.started_at).toLocaleString('tr-TR')} — {(run.notes ?? []).join(' · ')}
                    </div>
                  ))}
              </div>
            )}
            {runs.some((run) => run.errors.length > 0) && (
              <div className="stack" style={{ gap: 6, marginTop: 12 }}>
                {runs
                  .filter((run) => run.errors.length > 0)
                  .slice(0, 5)
                  .map((run) => (
                    <div key={`err-${run.id}`} className="small" style={{ color: 'var(--danger)' }}>
                      {new Date(run.started_at).toLocaleString('tr-TR')} — {run.errors.join(' · ')}
                    </div>
                  ))}
              </div>
            )}
          </div>
        )}
      </Card>
    </>
  )
}
