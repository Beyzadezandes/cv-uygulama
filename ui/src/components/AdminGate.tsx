import { useState, type FormEvent } from 'react'
import { api } from '../services/api'
import type { User } from '../types'
import { Alert, Spinner } from './ui'
import { IconShield } from './icons'

/** Yönetim alanının kapısı: oturum açık olsa da parola yeniden sorulur. */
export default function AdminGate({ user, onEntered }: { user: User; onEntered: (user: User) => void }) {
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const updated = await api.adminEnter(password)
      setPassword('')
      onEntered(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Yönetici girişi yapılamadı.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card admin-gate">
      <div className="card-body stack">
        <div className="row">
          <div className="stat-icon fuchsia">
            <IconShield />
          </div>
          <div>
            <h1 className="auth-title">Yönetici girişi</h1>
            <p className="small muted" style={{ margin: 0 }}>
              Yönetim alanı için yönetici hesabınızın parolasını girin.
            </p>
          </div>
        </div>
        <p className="small muted" style={{ margin: 0 }}>
          {user.email} hesabıyla oturum açıksınız. Parolayı bir kez girmeniz yeterli; yönetici modu çıkış yapana kadar açık kalır.
        </p>
        {error && <Alert kind="error">{error}</Alert>}
        <form className="stack" onSubmit={submit} style={{ gap: 12 }}>
          <label className="field">
            <span className="field-label">Parola</span>
            <input
              className="input"
              type="password"
              required
              autoFocus
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button className="btn btn-primary btn-block" type="submit" disabled={busy || !password}>
            {busy && <Spinner />} Yönetim alanına gir
          </button>
        </form>
      </div>
    </div>
  )
}
