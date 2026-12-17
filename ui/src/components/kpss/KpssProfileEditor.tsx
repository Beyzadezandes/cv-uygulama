import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import type {
  EducationLevel,
  KpssEvaluation,
  KpssGender,
  KpssProfile,
  KpssProfileView,
  KpssScore,
  MilitaryStatus,
} from '../../types'
import { IconCheck, IconX } from '../icons'
import { Alert, Card, Field, Spinner } from '../ui'
import { EDUCATION_LABELS, EvaluationPanel } from './shared'

/** Sık kullanılan puan türleri (serbest yazım da kabul edilir). */
const PUAN_TURLERI = [
  { code: 'P3', hint: 'Lisans (GY-GK)' },
  { code: 'P93', hint: 'Önlisans' },
  { code: 'P94', hint: 'Ortaöğretim' },
  { code: 'P1', hint: 'Lisans' },
  { code: 'P2', hint: 'Lisans' },
  { code: 'P10', hint: 'Eğitim bilimleri' },
  { code: 'P121', hint: 'Öğretmenlik (ÖABT)' },
  { code: 'EKPSS', hint: 'Engelli adaylar' },
]

const LICENSES = ['A', 'B', 'BE', 'C', 'CE', 'D', 'D1', 'G']

const PROVINCES = [
  'Adana', 'Adıyaman', 'Afyonkarahisar', 'Ağrı', 'Aksaray', 'Amasya', 'Ankara', 'Antalya', 'Ardahan', 'Artvin',
  'Aydın', 'Balıkesir', 'Bartın', 'Batman', 'Bayburt', 'Bilecik', 'Bingöl', 'Bitlis', 'Bolu', 'Burdur', 'Bursa',
  'Çanakkale', 'Çankırı', 'Çorum', 'Denizli', 'Diyarbakır', 'Düzce', 'Edirne', 'Elazığ', 'Erzincan', 'Erzurum',
  'Eskişehir', 'Gaziantep', 'Giresun', 'Gümüşhane', 'Hakkari', 'Hatay', 'Iğdır', 'Isparta', 'İstanbul', 'İzmir',
  'Kahramanmaraş', 'Karabük', 'Karaman', 'Kars', 'Kastamonu', 'Kayseri', 'Kilis', 'Kırıkkale', 'Kırklareli',
  'Kırşehir', 'Kocaeli', 'Konya', 'Kütahya', 'Malatya', 'Manisa', 'Mardin', 'Mersin', 'Muğla', 'Muş', 'Nevşehir',
  'Niğde', 'Ordu', 'Osmaniye', 'Rize', 'Sakarya', 'Samsun', 'Şanlıurfa', 'Siirt', 'Sinop', 'Şırnak', 'Sivas',
  'Tekirdağ', 'Tokat', 'Trabzon', 'Tunceli', 'Uşak', 'Van', 'Yalova', 'Yozgat', 'Zonguldak',
]

type ScoreDraft = { puan_turu: string; puan: string; yil: string }

const EMPTY: Omit<KpssProfile, 'updated_at'> = {
  scores: [],
  gender: '',
  birth_date: '',
  education_level: '',
  graduation_field: '',
  military_status: '',
  driving_licenses: [],
  height_cm: null,
  residence_city: '',
  yds_score: null,
}

function toNumber(value: string): number | null {
  const text = value.trim().replace(',', '.')
  if (!text) return null
  const number = Number(text)
  return Number.isFinite(number) ? number : null
}

function scoreDrafts(scores: KpssScore[]): ScoreDraft[] {
  return scores.map((s) => ({ puan_turu: s.puan_turu, puan: String(s.puan).replace('.', ','), yil: s.yil ? String(s.yil) : '' }))
}

interface Props {
  offline: boolean
  onGoJobs: () => void
}

/** KPSS Atama · 2 / 2 — KPSS puanları, başvuru şartı bilgileri ve metinle kontrol. */
export default function KpssProfileEditor({ offline, onGoJobs }: Props) {
  const [view, setView] = useState<KpssProfileView | null>(null)
  const [form, setForm] = useState<Omit<KpssProfile, 'updated_at'>>(EMPTY)
  const [scores, setScores] = useState<ScoreDraft[]>([])
  const [height, setHeight] = useState('')
  const [yds, setYds] = useState('')
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [text, setText] = useState('')
  const [deadline, setDeadline] = useState('')
  const [checking, setChecking] = useState(false)
  const [result, setResult] = useState<KpssEvaluation | null>(null)
  const [checkError, setCheckError] = useState<string | null>(null)

  const apply = (loaded: KpssProfileView) => {
    setView(loaded)
    const { updated_at: _ignored, ...rest } = loaded.profile
    setForm(rest)
    setScores(scoreDrafts(loaded.profile.scores))
    setHeight(loaded.profile.height_cm ? String(loaded.profile.height_cm) : '')
    setYds(loaded.profile.yds_score !== null ? String(loaded.profile.yds_score).replace('.', ',') : '')
  }

  useEffect(() => {
    if (offline) return
    api
      .kpssProfile()
      .then(apply)
      .catch((err) => setError(err instanceof Error ? err.message : 'KPSS bilgileri yüklenemedi.'))
  }, [offline])

  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }))

  const toggleLicense = (code: string) =>
    setForm((prev) => {
      if (code === 'YOK') return { ...prev, driving_licenses: prev.driving_licenses.includes('YOK') ? [] : ['YOK'] }
      const current = prev.driving_licenses.filter((item) => item !== 'YOK')
      return {
        ...prev,
        driving_licenses: current.includes(code) ? current.filter((item) => item !== code) : [...current, code],
      }
    })

  const save = async () => {
    setSaving(true)
    setError(null)
    setMessage(null)
    try {
      const parsed: KpssScore[] = []
      for (const draft of scores) {
        if (!draft.puan_turu.trim() && !draft.puan.trim()) continue
        const puan = toNumber(draft.puan)
        if (!draft.puan_turu.trim() || puan === null) throw new Error('Her puan satırında puan türü ve puan olmalı.')
        parsed.push({ puan_turu: draft.puan_turu.trim(), puan, yil: draft.yil.trim() ? Number(draft.yil) : null })
      }
      const saved = await api.saveKpssProfile({
        ...form,
        scores: parsed,
        height_cm: height.trim() ? Number(height) : null,
        yds_score: toNumber(yds),
      })
      apply(saved)
      setMessage('KPSS bilgileriniz kaydedildi. KPSS ilanları bu bilgilere göre yeniden değerlendirilir.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kaydedilemedi.')
    } finally {
      setSaving(false)
    }
  }

  const check = async () => {
    setChecking(true)
    setCheckError(null)
    try {
      setResult(await api.checkKpssText({ text, deadline: deadline || undefined }))
    } catch (err) {
      setCheckError(err instanceof Error ? err.message : 'Metin değerlendirilemedi.')
    } finally {
      setChecking(false)
    }
  }

  const cv = view?.cv
  const cvLevel = cv?.education_level ? EDUCATION_LABELS[cv.education_level] : ''
  const showMilitary = form.gender !== 'kadin'

  return (
    <div className="page-narrow stack-lg">
      <div className="page-head">
        <div>
          <div className="page-kicker">KPSS Atama · 2 / 2</div>
          <h1 className="page-title">KPSS bilgilerim</h1>
          <p className="page-desc">
            Tüm alanlar isteğe bağlıdır. Girdiğiniz bilgiler kamu ilanlarındaki şartlarla (puan türü, asgari puan,
            cinsiyet, yaş, eğitim, askerlik…) karşılaştırılır; boş bıraktığınız alanla ilgili şart “bilgi eksik”
            olarak gösterilir.
          </p>
        </div>
        <button className="btn" type="button" onClick={onGoJobs}>
          KPSS ilanlarına git
        </button>
      </div>

      <Card title="KPSS puanlarım" subtitle="Birden çok puan türü ekleyebilirsiniz. Sınav yılı, ilanın istediği yılla karşılaştırılır.">
        <div className="stack">
          {scores.length === 0 && <p className="small muted" style={{ margin: 0 }}>Henüz puan eklemediniz.</p>}
          {scores.map((draft, index) => (
            <div className="kpss-score-row" key={index}>
              <Field label="Puan türü">
                <input
                  className="input"
                  list="kpss-puan-turleri"
                  value={draft.puan_turu}
                  placeholder="P3"
                  onChange={(e) =>
                    setScores((prev) => prev.map((item, i) => (i === index ? { ...item, puan_turu: e.target.value } : item)))
                  }
                />
              </Field>
              <Field label="Puan">
                <input
                  className="input"
                  inputMode="decimal"
                  value={draft.puan}
                  placeholder="75,432"
                  onChange={(e) =>
                    setScores((prev) => prev.map((item, i) => (i === index ? { ...item, puan: e.target.value } : item)))
                  }
                />
              </Field>
              <Field label="Sınav yılı">
                <input
                  className="input"
                  inputMode="numeric"
                  value={draft.yil}
                  placeholder="2024"
                  onChange={(e) =>
                    setScores((prev) => prev.map((item, i) => (i === index ? { ...item, yil: e.target.value } : item)))
                  }
                />
              </Field>
              <button
                className="icon-btn sm"
                type="button"
                title="Puanı kaldır"
                onClick={() => setScores((prev) => prev.filter((_item, i) => i !== index))}
              >
                <IconX />
              </button>
            </div>
          ))}
          <datalist id="kpss-puan-turleri">
            {PUAN_TURLERI.map((item) => (
              <option key={item.code} value={item.code}>
                {item.hint}
              </option>
            ))}
          </datalist>
          <div>
            <button
              className="btn btn-sm"
              type="button"
              onClick={() => setScores((prev) => [...prev, { puan_turu: '', puan: '', yil: '' }])}
            >
              + Puan ekle
            </button>
          </div>
        </div>
      </Card>

      <Card
        title="Başvuru şartı bilgileri"
        subtitle="Yalnızca hesabınızda saklanır, uygunluk kontrolü sunucuda kurallarla yapılır; dil modeline veya başka bir yere gönderilmez."
      >
        <div className="kpss-form-grid">
          <Field label="Cinsiyet" hint="“Yalnızca kadın / erkek adaylar” şartları için">
            <select className="select" value={form.gender} onChange={(e) => set('gender', e.target.value as KpssGender)}>
              <option value="">Belirtmek istemiyorum</option>
              <option value="kadin">Kadın</option>
              <option value="erkek">Erkek</option>
            </select>
          </Field>
          <Field label="Doğum tarihi" hint="Yaş şartı son başvuru tarihine göre hesaplanır">
            <input className="input" type="date" value={form.birth_date} onChange={(e) => set('birth_date', e.target.value)} />
          </Field>
          <Field label="Eğitim düzeyi (mezuniyet)" hint={cvLevel ? `Boş bırakılırsa Ana CV’den: ${cvLevel}` : 'Ana CV’de öğrenim bilgisi bulunamadı'}>
            <select
              className="select"
              value={form.education_level}
              onChange={(e) => set('education_level', e.target.value as EducationLevel)}
            >
              <option value="">{cvLevel ? `Ana CV’den (${cvLevel})` : 'Seçilmedi'}</option>
              {Object.entries(EDUCATION_LABELS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field
            label="Mezun olunan bölüm"
            hint={cv?.fields.length ? `Boş bırakılırsa Ana CV’den: ${cv.fields.join(', ')}` : 'Bölüm şartı olan ilanlar için'}
          >
            <input
              className="input"
              value={form.graduation_field}
              placeholder={cv?.fields[0] ?? 'Ör. Bilgisayar Mühendisliği'}
              onChange={(e) => set('graduation_field', e.target.value)}
            />
          </Field>
          {showMilitary && (
            <Field label="Askerlik durumu" hint="Erkek adaylar için">
              <select
                className="select"
                value={form.military_status}
                onChange={(e) => set('military_status', e.target.value as MilitaryStatus)}
              >
                <option value="">Seçilmedi</option>
                <option value="yapildi">Yapıldı</option>
                <option value="muaf">Muaf</option>
                <option value="tecilli">Tecilli</option>
                <option value="yapilmadi">Yapılmadı (tecil yok)</option>
              </select>
            </Field>
          )}
          <Field label="İkamet ili" hint="“… ilinde ikamet ediyor olmak” şartı için">
            <input
              className="input"
              list="kpss-iller"
              value={form.residence_city}
              placeholder="Ör. Konya"
              onChange={(e) => set('residence_city', e.target.value)}
            />
            <datalist id="kpss-iller">
              {PROVINCES.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
          </Field>
          <Field label="Boy (cm)" hint="Güvenlik, zabıta vb. kadrolarda">
            <input className="input" inputMode="numeric" value={height} placeholder="170" onChange={(e) => setHeight(e.target.value)} />
          </Field>
          <Field
            label="YDS / YÖKDİL puanı"
            hint={cv?.yds_score != null ? `Boş bırakılırsa Ana CV’den: ${cv.yds_score}` : 'Yabancı dil şartı olan ilanlar için'}
          >
            <input className="input" inputMode="decimal" value={yds} placeholder="65" onChange={(e) => setYds(e.target.value)} />
          </Field>
        </div>
        <div className="field" style={{ marginTop: 14 }}>
          <span className="field-label">Sürücü belgesi</span>
          <div className="row-tight">
            {LICENSES.map((code) => {
              const on = form.driving_licenses.includes(code)
              return (
                <button key={code} type="button" className={`chip-toggle ${on ? 'on' : ''}`} aria-pressed={on} onClick={() => toggleLicense(code)}>
                  {on && <IconCheck className="inline-icon" />} {code}
                </button>
              )
            })}
            <button
              type="button"
              className={`chip-toggle ${form.driving_licenses.includes('YOK') ? 'on' : ''}`}
              aria-pressed={form.driving_licenses.includes('YOK')}
              onClick={() => toggleLicense('YOK')}
            >
              Sürücü belgem yok
            </button>
          </div>
          {!form.driving_licenses.length && cv?.driving_licenses.length ? (
            <span className="small muted">Boş bırakılırsa Ana CV’den: {cv.driving_licenses.join(', ')}</span>
          ) : null}
        </div>
        {cv?.notes.map((note) => (
          <p key={note} className="small muted" style={{ margin: '10px 0 0' }}>
            {note}
          </p>
        ))}
      </Card>

      <div className="row">
        <button className="btn btn-primary btn-lg" type="button" disabled={offline || saving} onClick={() => void save()}>
          {saving && <Spinner />} Kaydet
        </button>
        {view?.missing.length ? (
          <span className="small muted">Henüz girilmeyenler: {view.missing.join(', ')}</span>
        ) : null}
      </div>
      {message && <Alert kind="success">{message}</Alert>}
      {error && <Alert kind="error">{error}</Alert>}

      <Card
        title="İlan veya kadro metniyle kontrol et"
        subtitle="ÖSYM merkezi atama tercih kılavuzundaki kadro niteliklerini ya da bir kurum duyurusunu yapıştırın; metin kaydedilmez."
      >
        <div className="stack">
          <textarea
            className="textarea"
            rows={7}
            value={text}
            placeholder="Ör. KPSSP3 puan türünden en az 70 puan almış olmak. Sadece kadın adaylar tercih edebilecektir. 35 yaşını doldurmamış olmak…"
            onChange={(e) => setText(e.target.value)}
          />
          <div className="row">
            <Field label="Son başvuru tarihi (isteğe bağlı)" hint="Yaş bu tarihe göre hesaplanır">
              <input className="input" type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </Field>
            <button
              className="btn btn-primary"
              type="button"
              disabled={offline || checking || text.trim().length < 10}
              onClick={() => void check()}
            >
              {checking && <Spinner />} Şartları kontrol et
            </button>
          </div>
          {checkError && <Alert kind="error">{checkError}</Alert>}
          {result && <EvaluationPanel evaluation={result} defaultOpen />}
        </div>
      </Card>
    </div>
  )
}
