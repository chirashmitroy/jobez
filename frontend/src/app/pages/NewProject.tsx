import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, Info, MapPin } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { Lookup, Project, Skill, WorkMode } from '../api/types'
import { useAction, useResource } from '../api/hooks'
import { Button, Field, Label, PageTitle, inputClass } from '../ui/primitives'
import { useToast } from '../state/toast'

/**
 * Post a project.
 *
 * Validation is the server's. This form only stops you sending something it
 * will certainly refuse (no title, no amount) and otherwise renders whatever
 * the API says went wrong under the right input — inventing client-side rules
 * is how a form starts disagreeing with the thing it posts to.
 *
 * Two bits of real logic here: ONSITE/HYBRID need coordinates, and mandatory
 * skills are a different list from nice-to-have ones.
 */

const WORK_MODES: { value: WorkMode; label: string; help: string }[] = [
  { value: 'ONSITE', label: 'On site', help: 'Someone comes to you' },
  { value: 'REMOTE', label: 'Remote', help: 'Done from anywhere' },
  { value: 'HYBRID', label: 'Hybrid', help: 'Some of both' },
]

// Ahmedabad, so the map-less demo still produces a valid on-site project.
const DEFAULT_POINT = { lat: '23.0225', lng: '72.5714' }

export default function NewProject() {
  const navigate = useNavigate()
  const toast = useToast()

  const types = useResource<Lookup[]>('/api/project-types/')
  const industries = useResource<Lookup[]>('/api/industries/')
  const skills = useResource<Skill[]>('/api/skills/')

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [otherInfo, setOtherInfo] = useState('')
  const [typeId, setTypeId] = useState('')
  const [industryId, setIndustryId] = useState('')
  const [deadline, setDeadline] = useState('')
  const [workMode, setWorkMode] = useState<WorkMode>('ONSITE')
  const [locationName, setLocationName] = useState('')
  const [lat, setLat] = useState(DEFAULT_POINT.lat)
  const [lng, setLng] = useState(DEFAULT_POINT.lng)
  const [distanceRule, setDistanceRule] = useState<'STRICT' | 'FLEXIBLE'>('FLEXIBLE')
  const [maxDistance, setMaxDistance] = useState('25')
  const [amount, setAmount] = useState('')
  const [paymentTerms, setPaymentTerms] = useState('')
  const [terms, setTerms] = useState('')
  const [mandatory, setMandatory] = useState<number[]>([])
  const [optional, setOptional] = useState<number[]>([])
  const [minYears, setMinYears] = useState<Record<number, string>>({})

  const needsPoint = workMode === 'ONSITE' || workMode === 'HYBRID'

  const post = useAction(async (status: 'ACTIVE' | 'DRAFT') => {
    const body: Record<string, unknown> = {
      title: title.trim(),
      description: description.trim(),
      other_info: otherInfo.trim(),
      project_type: Number(typeId),
      industry: Number(industryId),
      work_mode: workMode,
      payment_amount: amount.trim(),
      payment_terms: paymentTerms.trim(),
      terms_and_conditions: terms.trim(),
      status,
      distance_rule: distanceRule,
      max_distance_km: maxDistance,
      skill_ids: optional,
      mandatory_skill_ids: mandatory,
      min_years: Object.fromEntries(
        Object.entries(minYears).filter(([, value]) => value !== '' && value !== undefined)
      ),
    }
    if (deadline) body.deadline = deadline
    if (needsPoint) {
      body.location_name = locationName.trim()
      body.latitude = lat
      body.longitude = lng
    }

    const created = await api<Project>('/api/projects/', { method: 'POST', body })
    toast(status === 'ACTIVE' ? 'Project posted' : 'Saved as draft', 'success')
    navigate(`/app/posted/${created.id}`)
    return created
  })

  const toggleSkill = (id: number, list: 'mandatory' | 'optional') => {
    const [value, setValue] = list === 'mandatory' ? [mandatory, setMandatory] : [optional, setOptional]
    const other = list === 'mandatory' ? optional : mandatory
    const setOther = list === 'mandatory' ? setOptional : setMandatory
    if (value.includes(id)) {
      setValue(value.filter((x) => x !== id))
    } else {
      setValue([...value, id])
      // A skill is required or nice-to-have, never both.
      if (other.includes(id)) setOther(other.filter((x) => x !== id))
    }
  }

  const canPost = title.trim() && description.trim() && typeId && industryId && amount.trim()

  return (
    <>
      <Link
        to="/app/posted"
        className="mb-6 inline-flex items-center gap-2 text-[13px] text-ink-soft transition-colors hover:text-ink"
      >
        <ArrowLeft size={15} /> Your projects
      </Link>

      <PageTitle
        eyebrow="New project"
        title="Post what you need"
        sub="The clearer the requirements, the better the ranking works — required skills are what it matches on first."
      />

      <div className="max-w-3xl">
        <div className="border border-line bg-white p-7">
          <div className="flex flex-col gap-6">
            <Field label="Title" required error={post.fieldErrors.title}>
              <input
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="Showroom interior fit-out"
                className={inputClass}
              />
            </Field>

            <div className="grid gap-6 sm:grid-cols-2">
              <Field label="Type" required error={post.fieldErrors.project_type}>
                <select value={typeId} onChange={(e) => setTypeId(e.target.value)} className={inputClass}>
                  <option value="">Select…</option>
                  {(types.data ?? []).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Industry" required error={post.fieldErrors.industry}>
                <select
                  value={industryId}
                  onChange={(e) => setIndustryId(e.target.value)}
                  className={inputClass}
                >
                  <option value="">Select…</option>
                  {(industries.data ?? []).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </Field>
            </div>

            <Field
              label="What needs doing"
              required
              hint="Scope, size, what finished looks like."
              error={post.fieldErrors.description}
            >
              <textarea
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                rows={5}
                placeholder="Fit out a 2,000 sq ft retail showroom in Satellite with custom carpentry."
                className={cn(inputClass, 'resize-none')}
              />
            </Field>

            <Field label="Other information" hint="Deadlines, assets you already have, access." error={post.fieldErrors.other_info}>
              <textarea
                value={otherInfo}
                onChange={(event) => setOtherInfo(event.target.value)}
                rows={3}
                className={cn(inputClass, 'resize-none')}
              />
            </Field>

            {/* Work mode */}
            <div>
              <Label className="mb-2">Where the work happens</Label>
              <div className="grid gap-2 sm:grid-cols-3">
                {WORK_MODES.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    onClick={() => setWorkMode(option.value)}
                    className={cn(
                      'border p-3 text-left transition-colors duration-200',
                      workMode === option.value
                        ? 'border-ink bg-paper-dim/60'
                        : 'border-line bg-white hover:border-ink-soft'
                    )}
                  >
                    <span className="block text-sm font-medium text-ink">{option.label}</span>
                    <span className="mt-0.5 block text-[11px] text-ink-soft">{option.help}</span>
                  </button>
                ))}
              </div>
            </div>

            {needsPoint && (
              <div className="border border-line bg-paper-dim/50 p-5">
                <p className="mb-4 flex items-start gap-2 text-[11px] leading-relaxed text-ink-soft">
                  <MapPin size={13} className="mt-0.5 shrink-0" />
                  On-site work needs a point on the map — distance is part of how applicants are
                  ranked. These default to central Ahmedabad.
                </p>
                <div className="flex flex-col gap-4">
                  <Field label="Area" error={post.fieldErrors.location_name}>
                    <input
                      value={locationName}
                      onChange={(event) => setLocationName(event.target.value)}
                      placeholder="Satellite, Ahmedabad"
                      className={inputClass}
                    />
                  </Field>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Latitude" error={post.fieldErrors.latitude}>
                      <input value={lat} onChange={(e) => setLat(e.target.value)} className={inputClass} />
                    </Field>
                    <Field label="Longitude" error={post.fieldErrors.longitude}>
                      <input value={lng} onChange={(e) => setLng(e.target.value)} className={inputClass} />
                    </Field>
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Distance rule" hint="Strict hides anyone outside the radius.">
                      <select
                        value={distanceRule}
                        onChange={(e) => setDistanceRule(e.target.value as 'STRICT' | 'FLEXIBLE')}
                        className={inputClass}
                      >
                        <option value="FLEXIBLE">Flexible — further people score lower</option>
                        <option value="STRICT">Strict — inside the radius only</option>
                      </select>
                    </Field>
                    <Field label="Maximum distance (km)" error={post.fieldErrors.max_distance_km}>
                      <input
                        value={maxDistance}
                        onChange={(e) => setMaxDistance(e.target.value.replace(/\D/g, ''))}
                        inputMode="numeric"
                        className={inputClass}
                      />
                    </Field>
                  </div>
                </div>
              </div>
            )}

            {/* Skills */}
            <div className="border-t border-line pt-6">
              <Label className="mb-1">Skills</Label>
              <p className="mb-3 text-[11px] leading-relaxed text-ink-soft">
                Click once for nice-to-have, twice for required. Required skills are a hard filter —
                anyone without one lands in "Not eligible".
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(skills.data ?? []).map((skill) => {
                  const isMandatory = mandatory.includes(skill.id)
                  const isOptional = optional.includes(skill.id)
                  return (
                    <button
                      key={skill.id}
                      type="button"
                      onClick={() =>
                        isOptional
                          ? toggleSkill(skill.id, 'mandatory')
                          : isMandatory
                            ? toggleSkill(skill.id, 'mandatory')
                            : toggleSkill(skill.id, 'optional')
                      }
                      className={cn(
                        'border px-2.5 py-1 text-[11px] uppercase tracking-wide transition-colors duration-200',
                        isMandatory
                          ? 'border-ink bg-ink text-paper'
                          : isOptional
                            ? 'border-ink bg-paper-dim text-ink'
                            : 'border-line bg-white text-ink-soft hover:border-ink-soft'
                      )}
                    >
                      {skill.name}
                      {isMandatory && <span className="ml-1 opacity-70">required</span>}
                    </button>
                  )
                })}
              </div>

              {mandatory.length > 0 && (
                <div className="mt-4 flex flex-col gap-2">
                  <Label>Minimum years for required skills</Label>
                  {mandatory.map((id) => {
                    const skill = (skills.data ?? []).find((s) => s.id === id)
                    return (
                      <div key={id} className="flex items-center gap-3">
                        <span className="min-w-32 text-sm text-ink">{skill?.name}</span>
                        <input
                          value={minYears[id] ?? ''}
                          onChange={(event) =>
                            setMinYears((previous) => ({ ...previous, [id]: event.target.value }))
                          }
                          placeholder="Any"
                          inputMode="decimal"
                          className={cn(inputClass, 'w-28')}
                        />
                        <span className="text-xs text-ink-soft">years</span>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>

            {/* Money */}
            <div className="grid gap-6 border-t border-line pt-6 sm:grid-cols-2">
              <Field label="Payment amount (₹)" required error={post.fieldErrors.payment_amount}>
                <input
                  value={amount}
                  onChange={(event) => setAmount(event.target.value.replace(/[^\d.]/g, ''))}
                  placeholder="90000"
                  inputMode="decimal"
                  className={inputClass}
                />
              </Field>
              <Field label="Deadline" hint="Optional." error={post.fieldErrors.deadline}>
                <input
                  type="date"
                  value={deadline}
                  onChange={(event) => setDeadline(event.target.value)}
                  className={inputClass}
                />
              </Field>
            </div>

            <Field
              label="Payment terms"
              hint="When and how you'll pay. Paid directly, not through JobEz."
              error={post.fieldErrors.payment_terms}
            >
              <input
                value={paymentTerms}
                onChange={(event) => setPaymentTerms(event.target.value)}
                placeholder="40% advance, 60% on completion."
                className={inputClass}
              />
            </Field>

            <Field label="Terms and conditions" hint="Revisions, ownership, confidentiality." error={post.fieldErrors.terms_and_conditions}>
              <textarea
                value={terms}
                onChange={(event) => setTerms(event.target.value)}
                rows={3}
                className={cn(inputClass, 'resize-none')}
              />
            </Field>
          </div>

          {post.error && Object.keys(post.fieldErrors).length === 0 && (
            <p className="mt-6 whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
              {post.error.message}
            </p>
          )}
          {post.error && Object.keys(post.fieldErrors).length > 0 && (
            <p className="mt-6 flex items-start gap-2 border border-business bg-business-dim px-4 py-3 text-xs text-ink">
              <Info size={14} className="mt-0.5 shrink-0" />
              Some fields need a change — see the messages above.
            </p>
          )}

          <div className="mt-7 flex flex-wrap justify-end gap-3 border-t border-line pt-6">
            <Button variant="ghost" onClick={() => navigate('/app/posted')}>
              Cancel
            </Button>
            <Button
              variant="ghost"
              disabled={!canPost}
              loading={post.pending}
              onClick={() => post.run('DRAFT').catch(() => {})}
            >
              Save draft
            </Button>
            <Button
              variant="yellow"
              disabled={!canPost}
              loading={post.pending}
              onClick={() => post.run('ACTIVE').catch(() => {})}
            >
              Post project
            </Button>
          </div>
        </div>
      </div>
    </>
  )
}
