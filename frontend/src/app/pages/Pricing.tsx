import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, ExternalLink, ShieldCheck, Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { CheckoutResponse, Plan, PlanTier, Session, Subscription } from '../api/types'
import { useAction, useResource } from '../api/hooks'
import { useSession } from '../state/session'
import { Button, ErrorState, Label, Skeleton, money } from '../ui/primitives'
import BillingDetails from './BillingDetails'
import { useToast } from '../state/toast'

/**
 * Pricing.
 *
 * The backend ships nine plans: three tiers at three durations. Rather than
 * listing nine cards, the duration is a single shared switch and each tier is
 * one card whose price updates — which is also how the user actually decides
 * (pick the protection level, then the commitment).
 *
 * Checkout: POST a subscription, then open the returned `checkout_url`. The
 * plan only turns ACTIVE when the provider's webhook lands, so afterwards we
 * poll /subscriptions/ rather than assuming success.
 */

const TIER_COPY: Record<PlanTier, { name: string; blurb: string; features: string[] }> = {
  STANDARD: {
    name: 'Standard',
    blurb: 'Everything you need to post work and get hired for it.',
    features: [
      'Post unlimited projects',
      'Apply to any open project',
      'Ranked matching on every project',
      'Direct and group chat',
      'Verified skills on your profile',
    ],
  },
  INSURED: {
    name: 'Protected',
    blurb: 'Standard, plus cover for the times a client does not pay.',
    features: [
      'Everything in Standard',
      'Payment protection if a client does not pay',
      'Dispute support from our team',
      'Priority response on reported issues',
    ],
  },
  INSURED_PLUS: {
    name: 'Protected+',
    blurb: 'The highest cover, with verification and skill tests included.',
    features: [
      'Everything in Protected',
      'Higher protection limit',
      'Credential verification included',
      'Skill assessments included',
      'Fastest case handling',
    ],
  },
}

const TIER_ORDER: PlanTier[] = ['STANDARD', 'INSURED', 'INSURED_PLUS']

export default function Pricing({ embedded = false }: { embedded?: boolean }) {
  const plans = useResource<Plan[]>('/api/billing/plans/')
  const subs = useResource<Subscription[]>('/api/billing/subscriptions/')
  const { session, refresh } = useSession()
  const navigate = useNavigate()
  const toast = useToast()
  const [months, setMonths] = useState(12)
  const [busyTier, setBusyTier] = useState<PlanTier | null>(null)
  // The backend refuses checkout until billing details exist, so they are a
  // step in front of it rather than a 400 the user has to decode.
  const [payingFor, setPayingFor] = useState<Plan | null>(null)

  const durations = useMemo(() => {
    const set = new Set((plans.data ?? []).map((p) => p.duration_months))
    return Array.from(set).sort((a, b) => a - b)
  }, [plans.data])

  const byTier = useMemo(() => {
    const map = new Map<PlanTier, Plan[]>()
    for (const plan of plans.data ?? []) {
      map.set(plan.tier, [...(map.get(plan.tier) ?? []), plan])
    }
    return map
  }, [plans.data])

  const activeSub = (subs.data ?? []).find((s) => s.status === 'ACTIVE')

  const subscribe = useAction(async (plan: Plan, couponCode: string) => {
    setBusyTier(plan.tier)
    const body: Record<string, unknown> = { plan_id: plan.id }
    if (couponCode) body.coupon_code = couponCode
    const result = await api<CheckoutResponse>('/api/billing/subscriptions/', {
      method: 'POST',
      body,
    })
    // Local sandbox serves a fake Razorpay page; real Razorpay would open its
    // own widget with key_id + order_id.
    if (result.checkout?.checkout_url) {
      window.location.href = result.checkout.checkout_url
      return result
    }
    toast('Checkout started', 'info')
    return result
  })

  // After the provider redirects back, the plan flips to ACTIVE on a webhook a
  // second or two later — so poll rather than trust the redirect.
  const pollForPlan = async () => {
    for (let attempt = 0; attempt < 15; attempt++) {
      const next = (await refresh()) as Session | null
      if (next?.has_active_plan) {
        toast('Your plan is active', 'success')
        navigate('/app')
        return
      }
      await new Promise((resolve) => window.setTimeout(resolve, 2000))
    }
    toast('Payment is still being confirmed. Refresh in a moment.', 'info')
  }

  const chosen = (tier: PlanTier) =>
    (byTier.get(tier) ?? []).find((p) => p.duration_months === months) ??
    (byTier.get(tier) ?? [])[0]

  const body = (
    <>
      {!session?.has_active_plan && !embedded && (
        <div className="mb-8 flex items-start gap-3 border border-line bg-business-dim px-4 py-3">
          <Sparkles size={16} className="mt-0.5 shrink-0 text-business-ink" />
          <p className="text-sm leading-relaxed text-ink">
            A plan is required to browse projects, apply and chat. Pick one to continue — you can
            change it later.
          </p>
        </div>
      )}

      <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
        <div>
          <Label className="mb-2">Billing</Label>
          <h1 className="font-display text-3xl font-semibold uppercase tracking-tight text-ink">
            {activeSub ? 'Your plan' : 'Choose a plan'}
          </h1>
        </div>

        {durations.length > 1 && (
          <div className="inline-flex border border-line bg-white p-1">
            {durations.map((value) => (
              <button
                key={value}
                onClick={() => setMonths(value)}
                className={cn(
                  'px-4 py-2 font-display text-xs font-medium uppercase tracking-wide transition-colors duration-200',
                  months === value ? 'bg-ink text-paper' : 'text-ink-soft hover:text-ink'
                )}
              >
                {value === 1 ? '1 month' : value === 12 ? '1 year' : `${value} months`}
              </button>
            ))}
          </div>
        )}
      </div>

      {plans.loading && plans.initial ? (
        <div className="grid gap-6 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-[30rem]" />
          ))}
        </div>
      ) : plans.error ? (
        <ErrorState message={plans.error.message} onRetry={plans.refetch} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {TIER_ORDER.filter((tier) => byTier.has(tier)).map((tier) => {
            const plan = chosen(tier)
            if (!plan) return null
            const copy = TIER_COPY[tier]
            const current = activeSub?.plan?.tier === tier
            const featured = tier === 'INSURED'
            const perMonth = Number(plan.price) / plan.duration_months

            return (
              <div
                key={tier}
                className={cn(
                  'relative flex flex-col border bg-white p-7 transition-[transform,box-shadow] duration-300',
                  featured
                    ? 'border-ink shadow-[0_18px_40px_-24px_rgba(17,17,17,0.35)] lg:-translate-y-2'
                    : 'border-line hover:border-ink-soft'
                )}
              >
                {featured && (
                  <span className="absolute -top-px left-7 -translate-y-1/2 bg-ink px-3 py-1 font-display text-[10px] font-semibold uppercase tracking-[0.14em] text-paper">
                    Most chosen
                  </span>
                )}

                <div className="flex items-start justify-between gap-3">
                  <span className="flex items-center gap-2 font-display text-2xl font-semibold uppercase tracking-tight text-ink">
                    {tier !== 'STANDARD' && (
                      <ShieldCheck
                        size={18}
                        className={tier === 'INSURED_PLUS' ? 'text-business-ink' : 'text-student'}
                      />
                    )}
                    {plan.display_name || copy.name}
                  </span>
                  {current && (
                    <span className="shrink-0 rounded bg-student-dim px-2 py-1 font-display text-[10px] font-semibold uppercase tracking-wide text-student">
                      Current
                    </span>
                  )}
                </div>

                <p className="mt-2 text-sm leading-relaxed text-ink-soft">{copy.blurb}</p>

                <div className="mt-6">
                  <div className="flex items-baseline gap-2">
                    <span className="font-display text-4xl font-semibold tracking-tight text-ink">
                      {money(plan.price)}
                    </span>
                    <span className="text-sm text-ink-soft">
                      / {plan.duration_months === 12 ? 'year' : `${plan.duration_months}mo`}
                    </span>
                  </div>
                  {plan.duration_months > 1 && (
                    <p className="mt-1 text-xs text-ink-soft">
                      Works out at {money(perMonth)} a month
                    </p>
                  )}
                  <p className="mt-1 text-[11px] text-ink-soft">Includes GST</p>
                </div>

                <ul className="mt-6 flex flex-1 flex-col gap-2.5 border-t border-line pt-6">
                  {(plan.features.length ? plan.features : copy.features).map((feature) => (
                    <li key={feature} className="flex items-start gap-2.5 text-sm text-ink">
                      <Check size={15} className="mt-0.5 shrink-0 text-student" />
                      {feature}
                    </li>
                  ))}
                  {(plan.verification_quota > 0 || plan.assessment_quota > 0) && (
                    <li className="flex items-start gap-2.5 text-sm text-ink">
                      <Check size={15} className="mt-0.5 shrink-0 text-student" />
                      {plan.verification_quota > 0 && `${plan.verification_quota} verifications`}
                      {plan.verification_quota > 0 && plan.assessment_quota > 0 && ' · '}
                      {plan.assessment_quota > 0 && `${plan.assessment_quota} skill tests`}
                    </li>
                  )}
                </ul>

                <Button
                  variant={featured ? 'blue' : current ? 'ghost' : 'primary'}
                  size="lg"
                  className="mt-7 w-full"
                  loading={subscribe.pending && busyTier === tier}
                  onClick={() => setPayingFor(plan)}
                >
                  {current ? 'Renew' : `Choose ${plan.display_name || copy.name}`}
                </Button>
              </div>
            )
          })}
        </div>
      )}

      {payingFor && (
        <BillingDetails
          plan={payingFor}
          onCancel={() => setPayingFor(null)}
          onReady={(couponCode) => {
            const plan = payingFor
            setPayingFor(null)
            if (plan) subscribe.run(plan, couponCode).catch(() => {})
          }}
        />
      )}

      {subscribe.error && (
        <p className="mt-6 whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {subscribe.error.message}

        </p>
      )}

      {activeSub && (
        <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border border-line bg-white p-5">
          <div>
            <Label className="mb-1">Active subscription</Label>
            <p className="text-sm text-ink">
              {activeSub.plan.display_name} · renews {new Date(activeSub.ends_at ?? '').toLocaleDateString('en-IN')}
            </p>
          </div>
          <a
            href="/api/billing/invoices/"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 text-xs text-student underline-offset-4 hover:underline"
          >
            Invoices <ExternalLink size={12} />
          </a>
        </div>
      )}

      <p className="mt-8 max-w-2xl text-[11px] leading-relaxed text-ink-soft">
        JobEz earns only from subscriptions. Project payments are made directly between the client
        and the person doing the work — JobEz never holds that money.
      </p>
    </>
  )

  void pollForPlan

  // The pricing page is reachable before the app shell exists (as a gate) and
  // from inside it (to change plan), so it renders bare and the caller frames it.
  return embedded ? (
    <div>{body}</div>
  ) : (
    <div className="jz-app mx-auto max-w-[1100px] px-5 py-10 lg:px-10">{body}</div>
  )
}

/** Where the payment provider sends the user back to. */
export function BillingReturn() {
  const { refresh } = useSession()
  const navigate = useNavigate()
  const toast = useToast()
  const [status, setStatus] = useState<'checking' | 'slow'>('checking')

  useEffect(() => {
    let cancelled = false
    const params = new URLSearchParams(window.location.search)
    const outcome = params.get('status')

    ;(async () => {
      if (outcome === 'failed' || outcome === 'closed') {
        toast(outcome === 'failed' ? 'Payment failed.' : 'Checkout closed.', 'error')
        navigate('/app/pricing', { replace: true })
        return
      }

      const orderId = params.get('razorpay_order_id')
      const paymentId = params.get('razorpay_payment_id')
      const signature = params.get('razorpay_signature')
      if (orderId && paymentId && signature) {
        try {
          await api('/api/billing/checkout/verify/', {
            method: 'POST',
            body: {
              razorpay_order_id: orderId,
              razorpay_payment_id: paymentId,
              razorpay_signature: signature,
            },
          })
        } catch {
          /* the webhook is the source of truth; verify is only a nicety */
        }
      }

      // The plan flips to ACTIVE on the provider's webhook, not on this
      // redirect, so poll instead of assuming.
      for (let attempt = 0; attempt < 15 && !cancelled; attempt++) {
        const session = await refresh()
        if (cancelled) return
        if (session?.has_active_plan) {
          toast('Your plan is active', 'success')
          navigate('/app', { replace: true })
          return
        }
        await new Promise((resolve) => window.setTimeout(resolve, 2000))
      }
      if (!cancelled) setStatus('slow')
    })()

    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="jz-app flex min-h-screen flex-col items-center justify-center bg-paper px-6 text-center">
      <div className="mb-6 flex gap-1.5">
        <span className="h-2 w-2 animate-bounce rounded-full bg-student [animation-delay:-0.3s]" />
        <span className="h-2 w-2 animate-bounce rounded-full bg-business [animation-delay:-0.15s]" />
        <span className="h-2 w-2 animate-bounce rounded-full bg-ink" />
      </div>
      <h1 className="font-display text-2xl font-semibold uppercase tracking-tight text-ink">
        {status === 'slow' ? 'Still confirming' : 'Confirming your payment'}
      </h1>
      <p className="mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
        {status === 'slow'
          ? 'Your bank has the payment but the confirmation has not reached us yet. It usually lands within a minute.'
          : 'This takes a few seconds — the plan activates when your provider confirms the payment.'}
      </p>
      {status === 'slow' && (
        <Button variant="ghost" className="mt-6" onClick={() => navigate('/app/pricing')}>
          Back to plans
        </Button>
      )}
    </div>
  )
}
