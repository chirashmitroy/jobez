import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { BadgeCheck, MessageSquare, Pencil, Star } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { PublicProfile, Review, Session, Subscription, WorkMode } from '../api/types'
import { useAction, useResource } from '../api/hooks'
import { useSession } from '../state/session'
import {
  Avatar,
  Button,
  Card,
  ErrorState,
  Field,
  Label,
  PageTitle,
  SkillChip,
  Skeleton,
  formatDate,
  inputClass,
} from '../ui/primitives'
import { SkillPicker } from './Onboarding'
import WorkAreas from './WorkAreas'
import { useToast } from '../state/toast'

/**
 * Profile — mine when there's no :userId, someone else's when there is.
 *
 * Mine is editable and shows the plan; theirs is read-only with a Message
 * button. The public shape is a different endpoint from /auth/me/, so the two
 * are fetched separately rather than pretending one covers both.
 */
export default function Profile() {
  const { userId } = useParams()
  const { session, setSession } = useSession()
  const navigate = useNavigate()
  const toast = useToast()

  const isMe = !userId || Number(userId) === session?.profile.id
  const theirs = useResource<PublicProfile>(isMe ? null : `/api/profiles/${userId}/`)
  const reviews = useResource<{ results?: Review[] } | Review[]>(
    `/api/profiles/${isMe ? session?.profile.id : userId}/reviews/`
  )
  const subs = useResource<Subscription[]>(isMe ? '/api/billing/subscriptions/' : null)

  const me = session?.profile
  const [editing, setEditing] = useState(false)
  const [bio, setBio] = useState(me?.bio ?? '')
  const [company, setCompany] = useState(me?.company_name ?? '')
  const [mode, setMode] = useState<WorkMode>(me?.work_mode ?? 'BOTH')

  const save = useAction(async () => {
    await api('/api/auth/me/', {
      method: 'PATCH',
      body: { bio: bio.trim(), company_name: company.trim(), work_mode: mode },
    })
    const next = await api<Session>('/api/auth/me/')
    setSession(next)
    setEditing(false)
    toast('Profile updated', 'success')
    return next
  })

  const startChat = useAction(async () => {
    toast('Open a chat from an application you both share.', 'info')
  })

  const name = isMe
    ? [me?.first_name, me?.last_name].filter(Boolean).join(' ') || 'You'
    : (theirs.data?.name ?? '')

  const activeSub = (subs.data ?? []).find((s) => s.status === 'ACTIVE')
  const reviewList = Array.isArray(reviews.data) ? reviews.data : (reviews.data?.results ?? [])

  if (!isMe && theirs.error) {
    return <ErrorState message={theirs.error.message} onRetry={theirs.refetch} />
  }

  return (
    <>
      <PageTitle
        eyebrow={isMe ? 'Your profile' : 'Profile'}
        title={name || 'Loading'}
        actions={
          isMe ? (
            <Button variant="ghost" onClick={() => setEditing((open) => !open)}>
              <Pencil size={15} /> {editing ? 'Cancel' : 'Edit'}
            </Button>
          ) : (
            <Button variant="blue" onClick={() => startChat.run().catch(() => {})}>
              <MessageSquare size={15} /> Message
            </Button>
          )
        }
      />

      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <div className="flex flex-col gap-6">
          <Card className="p-6">
            <div className="flex items-center gap-4">
              <Avatar name={name || '?'} url={isMe ? me?.avatar_url : theirs.data?.avatar_url} size={60} />
              <div className="min-w-0">
                <p className="font-display text-lg font-semibold tracking-tight text-ink">{name}</p>
                {isMe ? (
                  <p className="truncate text-xs text-ink-soft">{me?.email}</p>
                ) : (
                  <p className="text-xs text-ink-soft">
                    Member since {formatDate(theirs.data?.member_since ?? null)}
                  </p>
                )}
              </div>
            </div>

            {isMe && me?.kyc_status === 'VERIFIED' && (
              <p className="mt-4 inline-flex items-center gap-1.5 border border-student/40 px-2 py-1 text-[10px] uppercase tracking-wide text-student">
                <BadgeCheck size={12} /> Identity verified
              </p>
            )}

            {editing && isMe ? (
              <div className="mt-6 flex flex-col gap-4">
                <Field label="About" error={save.fieldErrors.bio}>
                  <textarea
                    value={bio}
                    onChange={(event) => setBio(event.target.value)}
                    rows={3}
                    className={cn(inputClass, 'resize-none')}
                  />
                </Field>
                <Field label="Company" error={save.fieldErrors.company_name}>
                  <input
                    value={company}
                    onChange={(event) => setCompany(event.target.value)}
                    className={inputClass}
                  />
                </Field>
                <Field label="Work mode">
                  <select
                    value={mode}
                    onChange={(event) => setMode(event.target.value as WorkMode)}
                    className={inputClass}
                  >
                    <option value="ONSITE">On site</option>
                    <option value="REMOTE">Remote</option>
                    <option value="BOTH">Both</option>
                  </select>
                </Field>
                {save.error && <p className="text-xs text-red-700">{save.error.message}</p>}
                <Button loading={save.pending} onClick={() => save.run().catch(() => {})}>
                  Save changes
                </Button>
              </div>
            ) : (
              <>
                <p className="mt-5 text-sm leading-relaxed text-ink-soft">
                  {(isMe ? me?.bio : theirs.data?.bio) || 'No description yet.'}
                </p>
                {(isMe ? me?.company_name : theirs.data?.company_name) && (
                  <p className="mt-2 text-xs text-ink-soft">
                    {isMe ? me?.company_name : theirs.data?.company_name}
                  </p>
                )}

                {!isMe && theirs.data && (
                  <div className="mt-6 grid grid-cols-3 gap-3 border-t border-line pt-5 text-center">
                    <Stat
                      value={theirs.data.rating ? theirs.data.rating.toFixed(1) : '—'}
                      label="Rating"
                      icon={<Star size={11} className="fill-business text-business" />}
                    />
                    <Stat value={String(theirs.data.completed_projects)} label="Done" />
                    <Stat value={String(theirs.data.review_count)} label="Reviews" />
                  </div>
                )}
              </>
            )}

            {isMe && (
              <div className="mt-6 border-t border-line pt-5">
                <Label className="mb-2">Subscription</Label>
                {subs.loading && subs.initial ? (
                  <Skeleton className="h-10" />
                ) : activeSub ? (
                  <>
                    <p className="font-display text-base font-semibold text-ink">
                      {activeSub.plan.display_name}
                    </p>
                    <p className="mt-0.5 text-xs text-ink-soft">
                      Renews {formatDate(activeSub.ends_at)}
                    </p>
                  </>
                ) : (
                  <p className="text-sm text-ink-soft">No active plan.</p>
                )}
                <Button variant="ghost" className="mt-4 w-full" onClick={() => navigate('/app/pricing')}>
                  Manage plan
                </Button>
              </div>
            )}
          </Card>

          {isMe && (
            <Card className="p-6">
              <SkillPicker />
            </Card>
          )}

          {isMe && (
            <Card className="p-6">
              <WorkAreas />
            </Card>
          )}
        </div>

        <div className="flex flex-col gap-6">
          {!isMe && (
            <Card className="p-6">
              <Label className="mb-3">Skills</Label>
              {theirs.loading && theirs.initial ? (
                <Skeleton className="h-16" />
              ) : theirs.data?.skills.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {theirs.data.skills.map((skill) => (
                    <SkillChip
                      key={skill.skill_id}
                      name={skill.name}
                      level={skill.level}
                      years={skill.years_experience}
                    />
                  ))}
                </div>
              ) : (
                <p className="text-sm text-ink-soft">No skills listed.</p>
              )}

              {theirs.data?.badges?.length ? (
                <div className="mt-5 border-t border-line pt-5">
                  <Label className="mb-2">Badges</Label>
                  <div className="flex flex-wrap gap-1.5">
                    {theirs.data.badges.map((badge) => (
                      <span
                        key={badge}
                        className="inline-flex items-center gap-1.5 border border-student/40 px-2 py-1 text-[10px] uppercase tracking-wide text-student"
                      >
                        <BadgeCheck size={11} /> {badge}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}

              {theirs.data?.fmc_statement && (
                <p className="mt-5 border-t border-line pt-4 text-[11px] leading-relaxed text-ink-soft">
                  {theirs.data.fmc_statement}
                </p>
              )}
            </Card>
          )}

          <Card className="p-6">
            <Label className="mb-3">Reviews {reviewList.length ? `(${reviewList.length})` : ''}</Label>
            {reviews.loading && reviews.initial ? (
              <Skeleton className="h-24" />
            ) : reviewList.length === 0 ? (
              <p className="text-sm text-ink-soft">No reviews yet.</p>
            ) : (
              <div className="flex flex-col gap-4">
                {reviewList.slice(0, 8).map((review) => (
                  <div key={review.id} className="border-b border-line pb-4 last:border-0 last:pb-0">
                    <div className="flex items-center gap-2">
                      <div className="flex gap-0.5">
                        {Array.from({ length: 5 }).map((_, i) => (
                          <Star
                            key={i}
                            size={12}
                            className={
                              i < Math.round(review.rating)
                                ? 'fill-business text-business'
                                : 'text-line'
                            }
                          />
                        ))}
                      </div>
                      {review.project_title && (
                        <span className="truncate text-[11px] text-ink-soft">
                          {review.project_title}
                        </span>
                      )}
                    </div>
                    {review.comment && (
                      <p className="mt-1.5 text-sm leading-relaxed text-ink-soft">{review.comment}</p>
                    )}
                    <p className="mt-1 text-[10px] text-ink-soft">
                      {review.reviewer_name} · {formatDate(review.created_at)}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </>
  )
}

function Stat({ value, label, icon }: { value: string; label: string; icon?: React.ReactNode }) {
  return (
    <div>
      <p className="flex items-center justify-center gap-1 font-display text-lg font-semibold text-ink">
        {icon}
        {value}
      </p>
      <p className="font-display text-[9px] uppercase tracking-[0.12em] text-ink-soft">{label}</p>
    </div>
  )
}
