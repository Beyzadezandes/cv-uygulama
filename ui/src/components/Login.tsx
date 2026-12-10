import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../services/api'
import type { AuthStatus, User } from '../types'
import { Brand } from './Brand'
import { Wordmark } from './brand/CrystalK'
import IntroCanvas from './intro/IntroCanvas'
import { markIntroOnSignIn } from './intro/Welcome'
import { Alert, Spinner } from './ui'
import { IconShield } from './icons'

/** Google ve LinkedIn her zaman gösterilir; sunucuda anahtarı olmayan sağlayıcı pasif görünür. */
const ALL_PROVIDERS = [
  { id: 'google', name: 'Google' },
  { id: 'linkedin', name: 'LinkedIn' },
] as const
/** Tanıtım (kristal K açılışı) bu sekmede bir kez oynatılır; sonra doğrudan giriş kartı açılır. */

type Mode = 'login' | 'register' | 'admin' | 'apply'

/** Google / LinkedIn dönüşünde sunucunun eklediği hata iletisini okur ve adresten siler. */
function takeOAuthError(): string | null {
  const params = new URLSearchParams(window.location.search)
  const message = params.get('giris_hatasi')
  if (!message) return null
  params.delete('giris_hatasi')
  const query = params.toString()
  window.history.replaceState(window.history.state, '', `${window.location.pathname}${query ? `?${query}` : ''}${window.location.hash}`)
  return message
}

function ProviderIcon({ id }: { id: string }) {
  if (id === 'google')
    return (
      <svg className="oauth-icon" viewBox="0 0 48 48" aria-hidden="true">
        <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
        <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
        <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z" />
        <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
      </svg>
    )
  return (
    <svg className="oauth-icon" viewBox="0 0 24 24" aria-hidden="true">
      <rect width="24" height="24" rx="4" fill="#0A66C2" />
      <path fill="#fff" d="M7.1 9.5h2.6V18H7.1zM8.4 5.4a1.5 1.5 0 110 3 1.5 1.5 0 010-3zM11.3 9.5h2.5v1.2h.1c.3-.7 1.2-1.4 2.5-1.4 2.7 0 3.2 1.8 3.2 4V18h-2.6v-4.2c0-1 0-2.3-1.4-2.3s-1.6 1.1-1.6 2.2V18h-2.6z" />
    </svg>
  )
}

const KNOWN_ACCOUNT = 'kariyerizi:known-account'

function rememberAccount() {
  try {
    localStorage.setItem(KNOWN_ACCOUNT, '1')
  } catch {
    /* yok say */
  }
}

/** Yönetici girişi ayrı ekrandır: …/#/yonetim. Kullanıcı ekranının altındaki ayrı düğmeyle açılır. */
export const ADMIN_LOGIN_HASH = '#/yonetim'
const atAdminAddress = () => window.location.hash.startsWith(ADMIN_LOGIN_HASH)

export default function Login({ onSignedIn, offline }: { onSignedIn: (user: User) => void; offline: boolean }) {
  // Yönetici girişi seçilince ekranın rengi değişir (yönetici alanı renkleri).
  // Bu tarayıcıda hiç giriş yapılmadıysa ilk ekran "Kayıt ol" sekmesidir.
  const [mode, setMode] = useState<Mode>(() => {
    if (atAdminAddress()) return 'admin'
    try {
      return localStorage.getItem(KNOWN_ACCOUNT) === '1' ? 'login' : 'register'
    } catch {
      return 'login'
    }
  })
  const [status, setStatus] = useState<AuthStatus | null>(null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [password2, setPassword2] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Yönetici başvurusu
  const [newAccount, setNewAccount] = useState(false)
  const [setupCode, setSetupCode] = useState('')
  const [note, setNote] = useState('')
  const [notice, setNotice] = useState<string | null>(null)
  const [reducedMotion] = useState(() => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
  // Önce giriş / kayıt ekranı gelir; kristal K açılışı giriş yaptıktan sonra oynar.
  // Arka planda açılışın son sahnesi (yaşayan K) durur.
  const noop = () => undefined

  useEffect(() => {
    api
      .authStatus()
      .then((st) => {
        setStatus(st)
        // Kayıt kapalıysa "Kayıt ol" sekmesiyle açılmaz.
        if (!st.registration_open) setMode((m) => (m === 'register' ? 'login' : m))
      })
      .catch(() => setStatus(null))
    const oauthError = takeOAuthError()
    if (oauthError) setError(oauthError)
  }, [])

  useEffect(() => {
    if (mode === 'admin' || mode === 'apply') document.documentElement.setAttribute('data-zone', 'admin')
    else document.documentElement.removeAttribute('data-zone')
  }, [mode])

  // Adres değişince (ör. elle #/yonetim yazılınca) doğru giriş ekranına geçilir.
  useEffect(() => {
    const onHash = () =>
      setMode((m) => {
        const admin = m === 'admin' || m === 'apply'
        if (atAdminAddress() && !admin) return 'admin'
        if (!atAdminAddress() && admin) return 'login'
        return m
      })
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const openAdminLogin = () => {
    window.location.hash = ADMIN_LOGIN_HASH
    switchMode('admin')
  }

  const leaveAdminAddress = () => {
    window.location.hash = '#/'
    switchMode('login')
  }

  const switchMode = (next: Mode) => {
    setMode(next)
    // Başvuru çoğunlukla hesabı olmayan biri tarafından yapılır: yeni hesap sekmesiyle açılır.
    if (next === 'apply') setNewAccount(registrationOpen || setupRequired)
    setError(null)
    setNotice(null)
    setPassword('')
    setPassword2('')
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    if ((mode === 'register' || (mode === 'apply' && newAccount)) && password !== password2) {
      setError('Parolalar eşleşmiyor.')
      return
    }
    setBusy(true)
    if (mode === 'apply') {
      try {
        const result = await api.adminApply({
          email: email.trim(),
          password,
          create_account: newAccount,
          display_name: name.trim(),
          note: note.trim(),
          setup_code: setupCode.trim(),
        })
        setPassword('')
        setPassword2('')
        if (result.status === 'approved') {
          rememberAccount()
          onSignedIn(result.user)
        }
        else {
          setNotice(result.message)
          setNote('')
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Başvuru gönderilemedi.')
      } finally {
        setBusy(false)
      }
      return
    }
    try {
      const user =
        mode !== 'register'
          ? await api.login(email.trim(), password, mode === 'admin')
          : await api.register({ email: email.trim(), password, display_name: name.trim() })
      setPassword('')
      setPassword2('')
      rememberAccount()
      onSignedIn(user)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(false)
    }
  }

  const registrationOpen = status?.registration_open ?? true
  const setupRequired = status?.setup_required ?? false
  const enabledProviders = new Set((status?.oauth_providers ?? []).map((p) => p.id))
  const isAdminZone = mode === 'admin' || mode === 'apply'
  const asksName = mode === 'register' || (mode === 'apply' && newAccount)
  const confirmsPassword = asksName
  const titles: Record<Mode, string> = {
    login: 'Hesabınıza giriş yapın',
    register: 'Yeni hesap oluşturun',
    admin: 'Yönetici girişi',
    apply: setupRequired ? 'İlk yöneticiyi belirleyin' : 'Yönetici başvurusu',
  }
  const subtitles: Record<Mode, string> = {
    login: 'Uygulamayı kullanmak için giriş yapmanız gerekir.',
    register: 'Ana CV’niz, başvurularınız ve CV PDF’leriniz yalnızca size görünür.',
    admin: 'Yönetici hesabınızla girin; doğrudan Yönetim Paneli açılır.',
    apply: setupRequired
      ? 'Henüz uygulama sahibi yok. Uygulamanın çalıştığı bilgisayarın terminalinde gösterilen kurulum kodunu girin; bu hesap uygulamanın sahibi olur.'
      : 'Başvurunuz uygulama sahibinin Yönetim Paneli’ne onay için düşer. Onaylandığında burada kullandığınız e-posta ve parolayla Yönetici girişinden girersiniz.',
  }
  const submitLabels: Record<Mode, string> = {
    login: 'Giriş yap',
    register: 'Hesap oluştur',
    admin: 'Yönetici olarak gir',
    apply: setupRequired ? 'Kodu doğrula ve yönetici ol' : 'Başvuruyu gönder',
  }

  return (
    <div className="welcome auth-landing phase-guide">
      <IntroCanvas onExploded={noop} reducedMotion={reducedMotion} skip />

      {(
        <aside className="auth-pitch" aria-label="Kariyerİzin">
          <Wordmark className="auth-pitch-wordmark" />
          <p>Tek bir Referans Ana CV’den, her ilana özel ATS uyumlu özgeçmiş.</p>
          <span className="auth-pitch-tags">Otomatik ilan · AI eşleştirme · İnsan onayı</span>
        </aside>
      )}

      {(
      <div className="welcome-stage">
      <div className="auth-card card">
        <Brand className="auth-brand" />

        {registrationOpen && !isAdminZone && (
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

        {isAdminZone && <div className="admin-banner">Yönetici alanı · onaylı yöneticiler</div>}
        {mode === 'apply' && (
          <div className="auth-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={newAccount}
              className={`auth-tab ${newAccount ? 'active' : ''}`}
              onClick={() => setNewAccount(true)}
              disabled={!registrationOpen && !setupRequired}
            >
              Yeni hesapla başvur
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={!newAccount}
              className={`auth-tab ${!newAccount ? 'active' : ''}`}
              onClick={() => setNewAccount(false)}
            >
              Hesabım var
            </button>
          </div>
        )}
        <h1 className="auth-title">{titles[mode]}</h1>
        <p className="muted small auth-sub">{subtitles[mode]}</p>

        {offline && <Alert kind="warning">Backend’e ulaşılamadı. Uygulamayı baslat.bat ile başlatın.</Alert>}
        {error && <Alert kind="error">{error}</Alert>}
        {notice && <Alert kind="success">{notice}</Alert>}

        {!isAdminZone && (
          <div className="oauth-block">
            {ALL_PROVIDERS.map((p) => {
              const ready = enabledProviders.has(p.id) && !offline
              return (
                <a
                  key={p.id}
                  className={`btn btn-block oauth-btn oauth-${p.id}${ready ? '' : ' disabled'}`}
                  href={ready ? `/auth/oauth/${p.id}/start` : undefined}
                  aria-disabled={!ready}
                  title={ready ? undefined : `${p.name} ile giriş bu sunucuda henüz ayarlanmadı`}
                  onClick={ready ? markIntroOnSignIn : undefined}
                >
                  <ProviderIcon id={p.id} /> {p.name} ile {mode === 'register' ? 'kaydol' : 'devam et'}
                </a>
              )
            })}
            {status && enabledProviders.size < ALL_PROVIDERS.length && (
              <p className="small muted oauth-note">
                Pasif görünen sağlayıcı için yöneticinin <span className="mono">.env</span> dosyasına istemci
                anahtarlarını eklemesi gerekir (docs/KILAVUZ.md › Google ve LinkedIn ile giriş).
              </p>
            )}
            <div className="oauth-divider">
              <span>veya e-posta ile</span>
            </div>
          </div>
        )}

        <form className="stack auth-form" onSubmit={submit}>
          {asksName && (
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
            <span className="field-label">
              {mode === 'apply' && newAccount ? 'Parola (kendiniz belirleyin)' : 'Parola'}
            </span>
            <input
              className="input"
              type="password"
              required
              minLength={confirmsPassword ? 8 : undefined}
              value={password}
              autoComplete={confirmsPassword ? 'new-password' : 'current-password'}
              onChange={(e) => setPassword(e.target.value)}
            />
            {confirmsPassword && (
              <span className="small muted">
                {mode === 'apply' && newAccount
                  ? 'En az 8 karakter. Onaydan sonra yönetici girişi bu parolayla yapılır.'
                  : 'En az 8 karakter.'}
              </span>
            )}
          </label>
          {confirmsPassword && (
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
          {mode === 'apply' && setupRequired && (
            <label className="field">
              <span className="field-label">Kurulum kodu</span>
              <input
                className="input mono"
                required
                value={setupCode}
                maxLength={40}
                autoComplete="off"
                spellCheck={false}
                placeholder="XXXX-XXXX-XXXX"
                onChange={(e) => setSetupCode(e.target.value.toUpperCase())}
              />
              <span className="small muted">
                Uygulamayı başlattığınız terminalde “YÖNETİCİ KURULUM KODU” satırında yazar. Göremiyorsanız{' '}
                <span className="mono">python -m jobmatch.manage kurulum-kodu</span> ile yenisini üretin.
              </span>
            </label>
          )}
          {mode === 'apply' && !setupRequired && (
            <label className="field">
              <span className="field-label">Not (isteğe bağlı)</span>
              <textarea
                className="input"
                rows={2}
                maxLength={300}
                value={note}
                placeholder="Neden yönetici olmak istediğinizi kısaca yazın"
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
          )}
          <button className="btn btn-primary btn-block" type="submit" disabled={busy || offline}>
            {busy && <Spinner />} {submitLabels[mode]}
          </button>
        </form>

        <div className="auth-switch">
          {mode === 'admin' && (
            <button className="link-btn small" type="button" onClick={() => switchMode('apply')}>
              {setupRequired ? 'İlk yöneticiyi kurulum koduyla belirle' : 'Yönetici değil misiniz? Başvuru yapın'}
            </button>
          )}
          {mode === 'apply' && (
            <button className="link-btn small" type="button" onClick={() => switchMode('admin')}>
              ← Yönetici girişine dön
            </button>
          )}
          {isAdminZone && (
            <button className="link-btn small" type="button" onClick={leaveAdminAddress}>
              ← Kullanıcı girişine dön
            </button>
          )}
        </div>

        {!isAdminZone && (
          <div className="auth-admin-entry">
            <span className="auth-admin-label">Yönetici misiniz?</span>
            <button className="btn btn-sm auth-admin-btn" type="button" onClick={openAdminLogin}>
              <IconShield /> Yönetici girişi
            </button>
          </div>
        )}

        {!registrationOpen && (
          <p className="small muted auth-foot">Yeni kayıtlar kapalı. Hesap için bir geliştiriciyle iletişime geçin.</p>
        )}
        {setupRequired && mode !== 'apply' && (
          <p className="small muted auth-foot">
            Henüz yönetici yok. İlk yönetici, <strong>Yönetici girişi</strong> ekranındaki “İlk
            yöneticiyi kurulum koduyla belirle” bölümüne
            sunucu terminalindeki kurulum kodunu girerek onaylanır.
          </p>
        )}
      </div>
      </div>
      )}
    </div>
  )
}
