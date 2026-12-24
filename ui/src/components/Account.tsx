import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api } from '../services/api'
import type { AccountOverview, MailSenderStatus, User } from '../types'
import { Alert, Badge, Card, Field, Spinner } from './ui'
import { IconSettings } from './icons'
import MailSenderForm from './MailSenderForm'

function formatDate(iso: string): string {
  if (!iso) return '—'
  const date = new Date(iso)
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString('tr-TR', { dateStyle: 'medium', timeStyle: 'short' })
}

const PROVIDER_LABELS: Record<string, string> = { google: 'Google', linkedin: 'LinkedIn' }

export const ROLE_LABELS: Record<User['role'], string> = { admin: 'Yönetici', user: 'Kullanıcı' }

export default function Account({
  user,
  onUserChange,
  onLogout,
  onNavigate,
}: {
  user: User
  onUserChange: (user: User) => void
  onLogout: () => void
  onNavigate: (section: 'basecv' | 'cvs' | 'approval' | 'automation') => void
}) {
  const [overview, setOverview] = useState<AccountOverview | null>(null)
  const [name, setName] = useState(user.display_name)
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [next2, setNext2] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setOverview(await api.account())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Hesap bilgileri yüklenemedi.')
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const run = async (key: string, action: () => Promise<string>) => {
    setBusy(key)
    setNotice(null)
    setError(null)
    try {
      setNotice(await action())
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(null)
    }
  }

  const saveProfile = (event: FormEvent) => {
    event.preventDefault()
    void run('profile', async () => {
      const updated = await api.updateProfile(name)
      onUserChange(updated)
      return 'Profil güncellendi.'
    })
  }

  const savePassword = (event: FormEvent) => {
    event.preventDefault()
    if (next !== next2) {
      setError('Yeni parolalar eşleşmiyor.')
      return
    }
    void run('password', async () => {
      const result = await api.changePassword(user.has_password ? current : '', next)
      setCurrent('')
      setNext('')
      setNext2('')
      if (!user.has_password) onUserChange({ ...user, has_password: true })
      return user.has_password ? result.message : 'Parola belirlendi. Artık e-posta ve parolayla da giriş yapabilirsiniz.'
    })
  }

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1 className="page-title">Hesabım</h1>
          <p className="page-desc">
            Profil bilgileriniz, parolanız ve oturumlarınız. Ana CV’niz, başvurularınız ve üretilen CV’leriniz
            yalnızca size görünür.
          </p>
        </div>
        <div className="row-tight">
          <button className="btn btn-sm" type="button" onClick={() => onNavigate('automation')}>
            <IconSettings className="btn-icon" /> Ayarlar
          </button>
          <button className="btn btn-sm btn-danger" type="button" onClick={onLogout}>
            Çıkış yap
          </button>
        </div>
      </div>

      {notice && <Alert kind="success">{notice}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

      <div className="grid grid-2" style={{ alignItems: 'start' }}>
        <Card title="Profil" subtitle="Ad bilginiz CV’nizden bağımsızdır; yalnızca uygulamada görünür.">
          <form className="stack" onSubmit={saveProfile}>
            <dl className="kv">
              <dt>E-posta</dt>
              <dd>{user.email}</dd>
              <dt>Rol</dt>
              <dd>
                <Badge tone={user.role === 'admin' ? 'accent' : 'default'}>{ROLE_LABELS[user.role]}</Badge>
                {user.is_owner && (
                  <>
                    {' '}
                    <Badge tone="warning">Uygulama sahibi</Badge>
                  </>
                )}
              </dd>
              <dt>Giriş yöntemi</dt>
              <dd>
                {user.has_password && 'E-posta ve parola'}
                {(overview?.linked_providers ?? []).map((id) => (
                  <span key={id}>
                    {' '}
                    <Badge tone="accent">{PROVIDER_LABELS[id] ?? id}</Badge>
                  </span>
                ))}
              </dd>
              <dt>Kayıt tarihi</dt>
              <dd>{formatDate(user.created_at)}</dd>
              <dt>Son giriş</dt>
              <dd>{formatDate(user.last_login_at)}</dd>
            </dl>
            <Field label="Ad Soyad">
              <input className="input" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
            </Field>
            <div>
              <button
                className="btn btn-sm btn-primary"
                type="submit"
                disabled={busy !== null || name.trim() === user.display_name}
              >
                {busy === 'profile' && <Spinner />} Kaydet
              </button>
            </div>
          </form>
        </Card>

        <Card
          title={user.has_password ? 'Parola değiştir' : 'Parola belirle'}
          subtitle={
            user.has_password
              ? 'Değiştirince diğer cihazlardaki oturumlarınız kapanır.'
              : 'Hesabınız Google/LinkedIn ile açıldı. Yönetici başvurusu ve yönetici girişi için bir parola belirleyin.'
          }
        >
          <form className="stack" onSubmit={savePassword}>
            {user.has_password && (
              <Field label="Mevcut parola">
                <input
                  className="input"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={current}
                  onChange={(e) => setCurrent(e.target.value)}
                />
              </Field>
            )}
            <Field label="Yeni parola" hint="En az 8 karakter.">
              <input
                className="input"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={next}
                onChange={(e) => setNext(e.target.value)}
              />
            </Field>
            <Field label="Yeni parola (tekrar)">
              <input
                className="input"
                type="password"
                required
                autoComplete="new-password"
                value={next2}
                onChange={(e) => setNext2(e.target.value)}
              />
            </Field>
            <div>
              <button className="btn btn-sm btn-primary" type="submit" disabled={busy !== null}>
                {busy === 'password' && <Spinner />} {user.has_password ? 'Parolayı değiştir' : 'Parolayı belirle'}
              </button>
            </div>
          </form>
        </Card>
      </div>

      <MailSenderCard />

      <div className="grid grid-2" style={{ alignItems: 'start' }}>
        <Card title="Verilerim" subtitle="Hesabınıza ait kayıtlar">
          {overview ? (
            <table className="table">
              <tbody>
                <tr>
                  <td>Referans Ana CV</td>
                  <td>
                    <Badge tone={overview.has_base_cv ? 'success' : 'warning'}>
                      {overview.has_base_cv ? 'yüklü' : 'henüz yok'}
                    </Badge>
                  </td>
                  <td style={{ textAlign: 'right' }}>
                    <button className="link-btn" type="button" onClick={() => onNavigate('basecv')}>
                      Aç
                    </button>
                  </td>
                </tr>
                <tr>
                  <td>Hazırlanan başvurular</td>
                  <td>{overview.applications}</td>
                  <td style={{ textAlign: 'right' }}>
                    <button className="link-btn" type="button" onClick={() => onNavigate('approval')}>
                      Aç
                    </button>
                  </td>
                </tr>
                <tr>
                  <td>Üretilen CV PDF’leri</td>
                  <td>{overview.generated_cvs}</td>
                  <td style={{ textAlign: 'right' }}>
                    <button className="link-btn" type="button" onClick={() => onNavigate('cvs')}>
                      Aç
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          ) : (
            <Spinner />
          )}
        </Card>

        <Card title="Oturumlar" subtitle="Oturumlar 7 gün sonra kendiliğinden sona erer.">
          <div className="stack">
            <p className="small" style={{ margin: 0 }}>
              Açık oturum sayısı: <strong>{overview?.active_sessions ?? '—'}</strong> (bu cihaz dahil)
            </p>
            <div className="row">
              <button
                className="btn btn-sm"
                type="button"
                disabled={busy !== null || (overview?.active_sessions ?? 0) <= 1}
                onClick={() => void run('others', async () => (await api.logoutOthers()).message)}
              >
                {busy === 'others' && <Spinner />} Diğer cihazlardan çıkış yap
              </button>
              <button className="btn btn-sm btn-danger" type="button" onClick={onLogout}>
                Bu cihazdan çıkış yap
              </button>
            </div>
          </div>
        </Card>
      </div>

      {user.role !== 'admin' && <AdminRequestCard user={user} onUserChange={onUserChange} />}
    </div>
  )
}

/** Yönetici olma başvurusu: ilk yönetici kurulum koduyla, sonrakiler sahibin onayıyla. */
/** Hesabım › E-posta gönderimi: kullanıcının kendi adresinden göndermesi (isteğe bağlı). */
function MailSenderCard() {
  const [status, setStatus] = useState<MailSenderStatus | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .mailSender()
      .then(setStatus)
      .catch((err) => setError(err instanceof Error ? err.message : 'E-posta ayarı alınamadı.'))
  }, [])

  const summary = !status
    ? null
    : status.active === 'own'
      ? { kind: 'success' as const, text: `E-postalarınız kendi adresinizden gidiyor: ${status.active_address}` }
      : status.active === 'app'
        ? {
            kind: 'info' as const,
            text: `E-postalarınız uygulamanın adresinden (${status.active_address}) gidiyor; işverenler “Yanıtla” dediğinde yanıt sizin adresinize gelir. İsterseniz aşağıdan kendi adresinizi bağlayın.`,
          }
        : {
            kind: 'warning' as const,
            text: 'Henüz bir gönderici yok: özet ve başvuru e-postaları gönderilmez, yalnızca kaydedilir. Aşağıdan e-posta adresinizi bağlayın.',
          }

  return (
    <Card
      title="E-posta gönderimi"
      subtitle="Günlük ilan özeti ve onayladığınız başvuru e-postaları bu hesaptan gönderilir. Parolanız şifreli saklanır, kimseye gösterilmez."
    >
      <div className="stack">
        {error && <Alert kind="error">{error}</Alert>}
        {summary && <Alert kind={summary.kind}>{summary.text}</Alert>}
        {status && (
          <MailSenderForm
            key={status.own.email || 'yeni'}
            current={status.own}
            onSave={async (payload) => {
              const next = await api.saveMailSender(payload)
              setStatus(next)
              return `Bağlandı. E-postalarınız artık ${next.active_address} adresinden gidecek.`
            }}
            onForget={async () => {
              const next = await api.forgetMailSender()
              setStatus(next)
              return next.active === 'app'
                ? 'Kendi adresinizin bağlantısı kaldırıldı; uygulamanın adresi kullanılacak.'
                : 'Bağlantı kaldırıldı.'
            }}
          />
        )}
      </div>
    </Card>
  )
}

function AdminRequestCard({ user, onUserChange }: { user: User; onUserChange: (user: User) => void }) {
  const [setupRequired, setSetupRequired] = useState(false)
  const [password, setPassword] = useState('')
  const [note, setNote] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    api
      .authStatus()
      .then((status) => setSetupRequired(status.setup_required))
      .catch(() => undefined)
  }, [])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const result = await api.adminRequest({ password, note: note.trim(), setup_code: code.trim() })
      setPassword('')
      setNote('')
      setCode('')
      setNotice(result.message)
      onUserChange(result.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Başvuru gönderilemedi.')
    } finally {
      setBusy(false)
    }
  }

  const pending = user.admin_request === 'pending'
  return (
    <Card
      title="Yönetici yetkisi"
      subtitle={
        setupRequired
          ? 'Henüz uygulama sahibi yok: kurulum koduyla ilk yönetici siz olabilirsiniz.'
          : 'Yönetim Paneli’ne erişim için başvurun; onayı uygulama sahibi verir.'
      }
    >
      {notice && <Alert kind="success">{notice}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}
      {pending && !setupRequired ? (
        <p className="small" style={{ margin: 0 }}>
          <Badge tone="warning">Onay bekliyor</Badge> Başvurunuz {formatDate(user.admin_request_at)} tarihinde
          gönderildi. Uygulama sahibi onayladığında giriş ekranındaki Yönetici girişi ile Yönetim Paneli’ne girebilirsiniz.
        </p>
      ) : (
        <form className="stack" onSubmit={submit}>
          {user.admin_request === 'rejected' && (
            <Alert kind="warning">Önceki başvurunuz reddedildi. İsterseniz yeniden başvurabilirsiniz.</Alert>
          )}
          {setupRequired ? (
            <Field
              label="Kurulum kodu"
              hint="Uygulamayı başlattığınız terminalde “YÖNETİCİ KURULUM KODU” satırında yazar."
            >
              <input
                className="input mono"
                required
                maxLength={40}
                autoComplete="off"
                spellCheck={false}
                placeholder="XXXX-XXXX-XXXX"
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
              />
            </Field>
          ) : (
            <Field label="Not (isteğe bağlı)">
              <textarea
                className="input"
                rows={2}
                maxLength={300}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </Field>
          )}
          <Field label="Parolanız" hint="Başvuruyu sizin yaptığınızı doğrulamak için.">
            <input
              className="input"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          <div>
            <button className="btn btn-sm btn-primary" type="submit" disabled={busy}>
              {busy && <Spinner />} {setupRequired ? 'Kodu doğrula ve yönetici ol' : 'Yönetici olmak için başvur'}
            </button>
          </div>
        </form>
      )}
    </Card>
  )
}
