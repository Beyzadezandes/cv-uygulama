import { useState, type FormEvent } from 'react'
import type { MailSenderUpdate, MailSenderView } from '../types'
import { Alert, Field, Spinner } from './ui'

/** Sunucusu kendiliğinden bulunan alan adları (backend PROVIDERS ile aynı). */
const KNOWN_DOMAINS = [
  'gmail.com',
  'googlemail.com',
  'outlook.com',
  'hotmail.com',
  'live.com',
  'msn.com',
  'yandex.com',
  'yandex.com.tr',
  'yandex.ru',
  'icloud.com',
  'me.com',
  'yahoo.com',
]

function domainOf(email: string): string {
  return email.split('@')[1]?.trim().toLowerCase() ?? ''
}

/**
 * E-posta gönderici hesabı formu: adres + uygulama parolası yeterli.
 * Kaydet'e basılınca önce giriş denenir; başarısızsa hiçbir şey kaydedilmez.
 */
export default function MailSenderForm({
  current,
  onSave,
  onForget,
  forgetLabel = 'Bağlantıyı kaldır',
  disabled,
}: {
  current: MailSenderView | null
  onSave: (payload: MailSenderUpdate) => Promise<string>
  onForget?: () => Promise<string>
  forgetLabel?: string
  disabled?: boolean
}) {
  const [email, setEmail] = useState(current?.email ?? '')
  const [password, setPassword] = useState('')
  const [fromName, setFromName] = useState(current?.from_name && current.from_name !== '.env' ? current.from_name : '')
  const [host, setHost] = useState('')
  const [port, setPort] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const [busy, setBusy] = useState<'save' | 'forget' | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const domain = domainOf(email)
  const known = KNOWN_DOMAINS.includes(domain)
  const isGmail = domain === 'gmail.com' || domain === 'googlemail.com'
  const sameAccount = !!current?.has_password && email.trim().toLowerCase() === current.email.toLowerCase()
  const needsServer = !!domain && !known && !(sameAccount && current?.host)
  const showServer = advanced || needsServer

  const run = async (key: 'save' | 'forget', action: () => Promise<string>) => {
    setBusy(key)
    setNotice(null)
    setError(null)
    try {
      setNotice(await action())
      setPassword('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(null)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run('save', () =>
      onSave({
        email: email.trim(),
        password,
        from_name: fromName.trim(),
        host: showServer ? host.trim() : '',
        port: showServer ? Number(port) || 0 : 0,
      }),
    )
  }

  return (
    <form className="stack" onSubmit={submit}>
      {notice && <Alert kind="success">{notice}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

      <div className="grid grid-2">
        <Field label="E-posta adresi">
          <input
            className="input"
            type="email"
            required
            autoComplete="email"
            placeholder="ornek@gmail.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field
          label="Uygulama parolası"
          hint={sameAccount ? 'Kayıtlı parola korunur; değiştirmek için yenisini yazın.' : 'Normal e-posta şifreniz değil.'}
        >
          <input
            className="input"
            type="password"
            required={!sameAccount}
            autoComplete="new-password"
            placeholder={sameAccount ? '••••••••••••••••' : 'abcd efgh ijkl mnop'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <Field label="Gönderen adı (isteğe bağlı)" hint="Alıcının gördüğü ad, ör. Ad Soyad.">
          <input className="input" maxLength={120} value={fromName} onChange={(e) => setFromName(e.target.value)} />
        </Field>
      </div>

      {isGmail && (
        <p className="small muted" style={{ margin: 0 }}>
          Gmail uygulama parolası almak için: Google Hesabınızda <strong>2 Adımlı Doğrulama</strong>’yı açın, ardından{' '}
          <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">
            Uygulama şifreleri
          </a>{' '}
          sayfasında “Kariyerizin” adıyla bir şifre oluşturup buraya yapıştırın.
        </p>
      )}

      {showServer ? (
        <div className="grid grid-2">
          <Field label="SMTP sunucusu" hint={needsServer ? 'Bu adresin sunucusu otomatik bulunamadı.' : undefined}>
            <input
              className="input"
              placeholder={current?.host || 'smtp.alanadiniz.com'}
              required={needsServer}
              value={host}
              onChange={(e) => setHost(e.target.value)}
            />
          </Field>
          <Field label="Bağlantı noktası" hint="587 (STARTTLS) veya 465 (SSL)">
            <select className="input" value={port} onChange={(e) => setPort(e.target.value)}>
              <option value="">Otomatik</option>
              <option value="587">587</option>
              <option value="465">465</option>
            </select>
          </Field>
        </div>
      ) : (
        <button className="link-btn small" type="button" style={{ alignSelf: 'flex-start' }} onClick={() => setAdvanced(true)}>
          Gelişmiş ayarlar
        </button>
      )}

      <div className="row-tight">
        <button className="btn btn-sm btn-primary" type="submit" disabled={disabled || busy !== null}>
          {busy === 'save' && <Spinner />} Kaydet ve dene
        </button>
        {onForget && current?.configured && current.from_name !== '.env' && (
          <button
            className="btn btn-sm btn-danger"
            type="button"
            disabled={disabled || busy !== null}
            onClick={() => void run('forget', onForget)}
          >
            {busy === 'forget' && <Spinner />} {forgetLabel}
          </button>
        )}
      </div>
    </form>
  )
}
