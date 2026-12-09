import { useRef, useState, type ReactNode } from 'react'
import { api } from '../../services/api'
import type { BaseCV } from '../../types'
import { IconCheck } from '../icons'

const STEPS = [
  { title: 'Referans Ana CV Yükle', kicker: 'Temel' },
  { title: 'Otomatik İlan Toplama', kicker: 'Kaynaklar' },
  { title: 'CrowdAI Eşleştirme & Seçim', kicker: 'Puanlama' },
  { title: 'İnsan Onayı & ATS PDF', kicker: 'Başvuru' },
] as const

const ACCEPT = '.pdf,.docx,.odt,.rtf,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.oasis.opendocument.text,application/rtf,text/rtf,text/plain'

const SOURCES: { name: string; kind: string; text: string }[] = [
  { name: 'Jooble', kind: 'API', text: 'Türkiye dâhil geniş ilan arama.' },
  { name: 'Kariyer Kapısı', kind: 'Kamu API', text: 'Kamu ilanları ve resmî duyurular.' },
  { name: 'Remotive', kind: 'API', text: 'Uzaktan çalışma ilanları.' },
  { name: 'Arbeitnow', kind: 'API', text: 'Avrupa ve uzaktan ilanlar.' },
  { name: 'Kariyer.net', kind: 'HTML', text: 'robots.txt kurallarına uyularak.' },
  { name: 'İŞKUR', kind: 'HTML', text: 'Kamu istihdam ilanları.' },
  { name: 'IMAP gelen kutusu', kind: 'Salt okunur', text: 'İş alarmı e-postalarından ilan alma.' },
]

function hasOwnCv(cv: BaseCV): boolean {
  return !cv.is_demo && Boolean(cv.full_name || cv.experience.length || cv.raw_text)
}

function UploadStep({ baseCv, onBaseCvChange }: { baseCv: BaseCV; onBaseCvChange: (cv: BaseCV) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [draft, setDraft] = useState<{ cv: BaseCV; file: string } | null>(null)
  const own = hasOwnCv(baseCv)

  const read = async (file: File | undefined) => {
    if (!file || busy) return
    if (!/\.(pdf|docx|doc|odt|rtf|txt|md)$/i.test(file.name)) {
      setError('Desteklenmeyen dosya türü. PDF, Word (.docx), ODT, RTF veya .txt seçin.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      setDraft({ cv: await api.uploadBaseCV(file), file: file.name })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Dosya okunamadı.')
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  const save = async () => {
    if (!draft) return
    setBusy(true)
    setError(null)
    try {
      onBaseCvChange(await api.updateBaseCV({ ...draft.cv, is_reference: true }))
      setDraft(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kaydedilemedi.')
    } finally {
      setBusy(false)
    }
  }

  const useDemo = async () => {
    setBusy(true)
    setError(null)
    try {
      onBaseCvChange(await api.loadDemoBaseCV())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Örnek CV yüklenemedi.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <p className="wiz-lead">
        Tüm süreç tek bir <strong>değişmez referans</strong> özgeçmişe dayanır. İlana özel CV&apos;ler yalnızca
        buradaki gerçek bilgilerden üretilir; olmayan deneyim ya da yetkinlik <strong>uydurulmaz</strong>.
      </p>

      {own ? (
        <div className="wiz-done">
          <span className="wiz-done-icon">
            <IconCheck />
          </span>
          <div>
            <strong>Ana CV&apos;niz hazır{baseCv.full_name ? `: ${baseCv.full_name}` : ''}</strong>
            <div className="small muted">
              {baseCv.experience.length} deneyim · {baseCv.skills.length} yetkinlik. Rehber bu kaydı değiştirmez;
              düzenlemek için Ana CV sayfasını kullanın.
            </div>
          </div>
        </div>
      ) : draft ? (
        <div className="wiz-draft">
          <div className="wiz-draft-head">
            <strong>“{draft.file}” okundu</strong>
            <span className="small muted">Henüz kaydedilmedi</span>
          </div>
          <dl className="wiz-draft-grid">
            <div>
              <dt>Ad</dt>
              <dd>{draft.cv.full_name || '—'}</dd>
            </div>
            <div>
              <dt>Deneyim</dt>
              <dd>{draft.cv.experience.length}</dd>
            </div>
            <div>
              <dt>Eğitim</dt>
              <dd>{draft.cv.education.length}</dd>
            </div>
            <div>
              <dt>Yetkinlik</dt>
              <dd>{draft.cv.skills.length}</dd>
            </div>
          </dl>
          <div className="row">
            <button className="btn btn-primary" type="button" disabled={busy} onClick={() => void save()}>
              Referans Ana CV olarak kaydet
            </button>
            <button className="btn" type="button" disabled={busy} onClick={() => setDraft(null)}>
              Vazgeç
            </button>
          </div>
        </div>
      ) : (
        <>
          <label
            className={`wiz-drop ${drag ? 'is-drag' : ''} ${busy ? 'is-busy' : ''}`.trim()}
            onDragOver={(event) => {
              event.preventDefault()
              setDrag(true)
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={(event) => {
              event.preventDefault()
              setDrag(false)
              void read(event.dataTransfer.files[0])
            }}
          >
            <input ref={input} type="file" accept={ACCEPT} onChange={(event) => void read(event.target.files?.[0])} />
            <span className="wiz-drop-icon" aria-hidden="true">
              ⬆
            </span>
            <strong>{busy ? 'Okunuyor…' : 'CV dosyanızı sürükleyip bırakın ya da seçin'}</strong>
            <span className="small muted">.pdf · .docx · .odt · .rtf · .txt · Kariyer Kapısı TXT dökümü</span>
          </label>
          <div className="wiz-alt">
            {baseCv.is_demo ? (
              <span className="small muted">Örnek (demo) CV yüklü. Kendi CV&apos;nizi yükleyince yerini alır.</span>
            ) : (
              <button className="btn btn-sm btn-ghost" type="button" disabled={busy} onClick={() => void useDemo()}>
                Demo CV kullan
              </button>
            )}
          </div>
        </>
      )}
      {error && <div className="alert alert-error">{error}</div>}
    </>
  )
}

function SourcesStep() {
  return (
    <>
      <p className="wiz-lead">
        İlanlar seçtiğiniz kaynaklardan otomatik toplanır, tekrarlar ayıklanır. Ağ kurallarına (asgari istek
        aralığı, robots.txt) her zaman uyulur; e-posta kutunuz yalnızca <strong>okunur</strong>.
      </p>
      <div className="wiz-sources">
        {SOURCES.map((source) => (
          <div className="wiz-source" key={source.name}>
            <div className="wiz-source-head">
              <strong>{source.name}</strong>
              <span className="wiz-tag">{source.kind}</span>
            </div>
            <span className="small muted">{source.text}</span>
          </div>
        ))}
      </div>
    </>
  )
}

function MatchStep() {
  return (
    <>
      <p className="wiz-lead">
        Her ilan Ana CV&apos;nizle karşılaştırılır ve üç kararla puanlanır. Gerekçeler şeffaftır: hangi
        yetkinliğin doğrulandığını ve hangisinin eksik olduğunu görürsünüz.
      </p>
      <div className="wiz-preview" aria-label="Örnek eşleşme önizlemesi">
        <div className="wiz-preview-head">
          <div>
            <span className="wiz-kicker">Örnek önizleme</span>
            <strong>Frontend Geliştirici · Örnek Teknoloji A.Ş.</strong>
          </div>
          <span className="wiz-score">87</span>
        </div>
        <div className="wiz-verdicts">
          <span className="wiz-verdict is-selected">selected ≥ 60</span>
          <span className="wiz-verdict is-review">review 40–59</span>
          <span className="wiz-verdict is-rejected">rejected &lt; 40</span>
        </div>
        <div className="wiz-skill-row">
          <span className="small muted">Doğrulanan</span>
          {['React', 'TypeScript', 'REST API', 'Git'].map((skill) => (
            <span className="wiz-chip is-ok" key={skill}>
              ✓ {skill}
            </span>
          ))}
        </div>
        <div className="wiz-skill-row">
          <span className="small muted">gap_skills</span>
          {['GraphQL', 'Jest'].map((skill) => (
            <span className="wiz-chip is-gap" key={skill}>
              {skill}
            </span>
          ))}
        </div>
      </div>
    </>
  )
}

function ApproveStep() {
  return (
    <>
      <p className="wiz-lead">
        İlana özel CV, ATS&apos;lerin sorunsuz okuduğu <strong>tek sütunlu, Unicode</strong> PDF olarak üretilir.
        Hiçbir şey sizin onayınız olmadan gönderilmez.
      </p>
      <div className="wiz-approve">
        <div className="wiz-pdf" aria-hidden="true">
          <span className="wiz-pdf-name" />
          <span className="wiz-pdf-line w60" />
          <span className="wiz-pdf-rule" />
          <span className="wiz-pdf-line" />
          <span className="wiz-pdf-line w80" />
          <span className="wiz-pdf-line w70" />
          <span className="wiz-pdf-rule" />
          <span className="wiz-pdf-line" />
          <span className="wiz-pdf-line w60" />
          <span className="wiz-pdf-tag">ATS · tek sütun</span>
        </div>
        <ol className="wiz-flow">
          <li>
            <span>1</span>İlana özel CV üretilir
          </li>
          <li>
            <span>2</span>Siz inceleyip düzenlersiniz
          </li>
          <li className="is-gate">
            <span>3</span>
            <div>
              İnsan onayı <code>POST /approve-dispatch</code>
            </div>
          </li>
          <li>
            <span>4</span>İlan linkinden başvurulur
          </li>
        </ol>
      </div>
    </>
  )
}

export default function OnboardingWizard({
  baseCv,
  onBaseCvChange,
  onFinish,
}: {
  baseCv: BaseCV
  onBaseCvChange: (cv: BaseCV) => void
  onFinish: () => void
}) {
  const [index, setIndex] = useState(0)
  const last = index === STEPS.length - 1
  const bodies: ReactNode[] = [
    <UploadStep key="cv" baseCv={baseCv} onBaseCvChange={onBaseCvChange} />,
    <SourcesStep key="src" />,
    <MatchStep key="match" />,
    <ApproveStep key="ok" />,
  ]

  return (
    <section className="wiz-card" role="dialog" aria-modal="true" aria-labelledby="wiz-title">
      <header className="wiz-top">
        <span className="wiz-count">
          Adım {index + 1} / {STEPS.length}
        </span>
        <button className="wiz-skip" type="button" onClick={onFinish}>
          Rehberi Atla →
        </button>
      </header>
      <div className="wiz-progress" aria-hidden="true">
        {STEPS.map((step, i) => (
          <span key={step.title} className={i <= index ? 'is-on' : ''} />
        ))}
      </div>
      <div className="wiz-body" key={index}>
        <span className="wiz-kicker">
          {String(index + 1).padStart(2, '0')} // {STEPS[index].kicker}
        </span>
        <h2 id="wiz-title" className="wiz-title">
          {STEPS[index].title}
        </h2>
        {bodies[index]}
      </div>
      <footer className="wiz-foot">
        {index > 0 ? (
          <button className="btn" type="button" onClick={() => setIndex(index - 1)}>
            ← Geri
          </button>
        ) : (
          <span />
        )}
        {last ? (
          <button className="btn btn-primary" type="button" onClick={onFinish}>
            Ana Sayfaya Başla →
          </button>
        ) : (
          <button className="btn btn-primary" type="button" onClick={() => setIndex(index + 1)}>
            İleri →
          </button>
        )}
      </footer>
    </section>
  )
}
