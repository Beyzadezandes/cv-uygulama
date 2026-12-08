import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../services/api'
import type { AuthStatus, User } from '../types'
import { Alert, Spinner } from './ui'

type Mode = 'login' | 'register'

export default function Login({ onSignedIn, offline }: { onSignedIn: (user: User) => void; offline: boolean }) {
  const [mode, setMode] = useState<Mode>('login')
  const [status, setStatus] = useState<AuthStatus | null>(null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [password2, setPassword2] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.authStatus().then(setStatus).catch(() => setStatus(null))
  }, [])

  const switchMode = (next: Mode) => {
    setMode(next)
    setError(null)
    setPassword('')
    setPassword2('')
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    if (mode === 'register' && password !== password2) {
      setError('Parolalar eşleşmiyor.')
      return
    }
    setBusy(true)
    try {
      const user =
        mode === 'login'
          ? await api.login(email.trim(), password)
          : await api.register({ email: email.trim(), password, display_name: name.trim() })
      setPassword('')
      setPassword2('')
      onSignedIn(user)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(false)
    }
  }

  const registrationOpen = status?.registration_open ?? true

  return (
    <div className="auth-screen">
      <div className="auth-card card">
        <div className="brand auth-brand">
          <div className="brand-mark">JM</div>
          <div>
            <div className="brand-title">JobMatch</div>
            <div className="brand-sub">Kariyer otomasyonu</div>
          </div>
        </div>

        {registrationOpen && (
          <div className="auth-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'login'}
              className={`auth-tab ${mode === 'login' ? 'active' : ''}`}
              onClick={() => switchMode('login')}
            >
              Giriş yap
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'register'}
              className={`auth-tab ${mode === 'register' ? 'active' : ''}`}
              onClick={() => switchMode('register')}
            >
              Kayıt ol
            </button>
          </div>
        )}

        <h1 className="auth-title">{mode === 'login' ? 'Hesabınıza giriş yapın' : 'Yeni hesap oluşturun'}</h1>
        <p className="muted small auth-sub">
          {mode === 'login'
            ? 'Uygulamayı kullanmak için giriş yapmanız gerekir.'
            : 'Ana CV’niz, başvurularınız ve CV PDF’leriniz yalnızca size görünür.'}
        </p>

        {offline && <Alert kind="warning">Backend’e ulaşılamadı. Uygulamayı baslat.bat ile başlatın.</Alert>}
        {error && <Alert kind="error">{error}</Alert>}

        <form className="stack auth-form" onSubmit={submit}>
          {mode === 'register' && (
            <label className="field">
              <span className="field-label">Ad Soyad</span>
              <input
                className="input"
                value={name}
                maxLength={80}
                autoComplete="name"
                onChange={(e) => setName(e.target.value)}
              />
            </label>
          )}
          <label className="field">
            <span className="field-label">E-posta</span>
            <input
              className="input"
              type="email"
              required
              value={email}
              autoComplete="email"
              autoFocus
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label className="field">
            <span className="field-label">Parola</span>
            <input
              className="input"
              type="password"
              required
              minLength={mode === 'register' ? 8 : undefined}
              value={password}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              onChange={(e) => setPassword(e.target.value)}
            />
            {mode === 'register' && <span className="small muted">En az 8 karakter.</span>}
          </label>
          {mode === 'register' && (
            <label className="field">
              <span className="field-label">Parola (tekrar)</span>
              <input
                className="input"
                type="password"
                required
                value={password2}
                autoComplete="new-password"
                onChange={(e) => setPassword2(e.target.value)}
              />
            </label>
          )}
          <button className="btn btn-primary btn-block" type="submit" disabled={busy || offline}>
            {busy && <Spinner />} {mode === 'login' ? 'Giriş yap' : 'Hesap oluştur'}
          </button>
        </form>

        {!registrationOpen && (
          <p className="small muted auth-foot">Yeni kayıtlar kapalı. Hesap için bir geliştiriciyle iletişime geçin.</p>
        )}
        {status && !status.has_admin && (
          <p className="small muted auth-foot">
            Henüz geliştirici hesabı yok. Geliştiriciler, uygulamanın kurulu olduğu bilgisayarda{' '}
            <span className="mono">python -m jobmatch.manage admin-olustur</span> komutuyla hesap oluşturur.
          </p>
        )}
      </div>
    </div>
  )
}
