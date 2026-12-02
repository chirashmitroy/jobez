import { useEffect, useState } from 'react'
import { Receipt, Tag, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { ApiError, api } from '../api/client'
import type { Plan } from '../api/types'
import { useAction } from '../api/hooks'
import { Button, Field, Label, inputClass, money } from '../ui/primitives'

/**
 * Billing details, asked for once before the first checkout.
 *
 * The backend refuses `POST /billing/subscriptions/` with a 400 until this
 * exists, so rather than letting the user hit that wall this opens as a step
 * in front of checkout. GST state codes are a fixed list, so it is a dropdown
 * — typing "24" from memory is not something to ask of anyone.
 */

export type BillingProfile = {
  legal_name: string
  address_line: string
  city: string
  state_code: string
  pincode: string
  gstin: string
}

// GST state codes. The pair is (code, state) exactly as the tax system defines.
const STATE_CODES: [string, string][] = [
  ['01', 'Jammu & Kashmir'], ['02', 'Himachal Pradesh'], ['03', 'Punjab'],
  ['04', 'Chandigarh'], ['05', 'Uttarakhand'], ['06', 'Haryana'],
  ['07', 'Delhi'], ['08', 'Rajasthan'], ['09', 'Uttar Pradesh'],
  ['10', 'Bihar'], ['11', 'Sikkim'], ['12', 'Arunachal Pradesh'],
  ['13', 'Nagaland'], ['14', 'Manipur'], ['15', 'Mizoram'],
  ['16', 'Tripura'], ['17', 'Meghalaya'], ['18', 'Assam'],
  ['19', 'West Bengal'], ['20', 'Jharkhand'], ['21', 'Odisha'],
  ['22', 'Chhattisgarh'], ['23', 'Madhya Pradesh'], ['24', 'Gujarat'],
  ['27', 'Maharashtra'], ['29', 'Karnataka'], ['30', 'Goa'],
  ['32', 'Kerala'], ['33', 'Tamil Nadu'], ['34', 'Puducherry'],
  ['36', 'Telangana'], ['37', 'Andhra Pradesh'],
]

export default function BillingDetails({
  plan,
  onCancel,
  onReady,
}: {
  plan: Plan
  onCancel: () => void
  onReady: (couponCode: string) => void
}) {
  const [form, setForm] = useState<BillingProfile>({
    legal_name: '',
    address_line: '',
    city: '',
    state_code: '24',
    pincode: '',
    gstin: '',
  })
  const [coupon, setCoupon] = useState('')
  const [discount, setDiscount] = useState<{ discount: string; price: string } | null>(null)
  const [couponError, setCouponError] = useState('')

  // If details were saved before, prefill rather than asking twice.
  useEffect(() => {
    api<BillingProfile>('/api/billing/profile/')
      .then((saved) => saved && setForm((previous) => ({ ...previous, ...saved })))
      .catch(() => {
        /* first time through — the empty form is correct */
      })
  }, [])

  const save = useAction(async () => {
    await api('/api/billing/profile/', { method: 'PUT', body: form })
    onReady(discount ? coupon.trim() : '')
  })

  const checkCoupon = useAction(async () => {
    setCouponError('')
    setDiscount(null)
    try {
      const result = await api<{ discount: string; price: string }>('/api/billing/coupons/check/', {
        method: 'POST',
        body: { code: coupon.trim(), plan_id: plan.id },
      })
      setDiscount(result)
    } catch (error) {
      setCouponError((error as ApiError).message)
      throw error
    }
  })

  const set = (key: keyof BillingProfile) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((previous) => ({ ...previous, [key]: event.target.value }))

  return (
    <div className="fixed inset-0 z-[200] flex items-start justify-center overflow-y-auto bg-ink/45 backdrop-blur-sm md:p-8">
      <div className="absolute inset-0" onClick={onCancel} aria-hidden />
      <div
        role="dialog"
        aria-modal="true"
        className="relative z-10 w-full max-w-lg border-line bg-white md:border"
        style={{ animation: 'jz-modal 320ms cubic-bezier(0.22,1,0.36,1)' }}
      >
        <header className="flex items-start justify-between gap-4 border-b border-line px-6 py-5">
          <div>
            <Label className="mb-2 flex items-center gap-1.5">
              <Receipt size={12} /> Billing details
            </Label>
            <h2 className="font-display text-xl font-semibold tracking-tight text-ink">
              {plan.display_name} · {money(plan.price)}
            </h2>
            <p className="mt-1 text-xs text-ink-soft">
              Needed once, for your tax invoice. You won't be asked again.
            </p>
          </div>
          <button onClick={onCancel} aria-label="Close" className="text-ink-soft hover:text-ink">
            <X size={20} />
          </button>
        </header>

        <div className="max-h-[60vh] overflow-y-auto px-6 py-6">
          <div className="flex flex-col gap-5">
            <Field label="Legal name" required error={save.fieldErrors.legal_name}>
              <input
                value={form.legal_name}
                onChange={set('legal_name')}
                placeholder="Asha Verma"
                className={inputClass}
                autoFocus
              />
            </Field>

            <Field label="Address" required error={save.fieldErrors.address_line}>
              <input
                value={form.address_line}
                onChange={set('address_line')}
                placeholder="4 Law Garden"
                className={inputClass}
              />
            </Field>

            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="City" required error={save.fieldErrors.city}>
                <input
                  value={form.city}
                  onChange={set('city')}
                  placeholder="Ahmedabad"
                  className={inputClass}
                />
              </Field>
              <Field label="Pincode" required error={save.fieldErrors.pincode}>
                <input
                  value={form.pincode}
                  onChange={(event) =>
                    setForm((p) => ({ ...p, pincode: event.target.value.replace(/\D/g, '').slice(0, 6) }))
                  }
                  placeholder="380006"
                  inputMode="numeric"
                  className={inputClass}
                />
              </Field>
            </div>

            <Field label="State" required error={save.fieldErrors.state_code}>
              <select value={form.state_code} onChange={set('state_code')} className={inputClass}>
                {STATE_CODES.map(([code, name]) => (
                  <option key={code} value={code}>
                    {name} ({code})
                  </option>
                ))}
              </select>
            </Field>

            <Field
              label="GSTIN"
              hint="Optional — add it to claim input credit on the invoice."
              error={save.fieldErrors.gstin}
            >
              <input
                value={form.gstin}
                onChange={(event) => setForm((p) => ({ ...p, gstin: event.target.value.toUpperCase() }))}
                placeholder="24AAACC1206D1ZM"
                className={cn(inputClass, 'font-mono')}
              />
            </Field>

            <div className="border-t border-line pt-5">
              <Label className="mb-2 flex items-center gap-1.5">
                <Tag size={12} /> Coupon
              </Label>
              <div className="flex gap-2">
                <input
                  value={coupon}
                  onChange={(event) => setCoupon(event.target.value.toUpperCase())}
                  placeholder="DEMO20"
                  className={inputClass}
                />
                <Button
                  variant="ghost"
                  disabled={!coupon.trim()}
                  loading={checkCoupon.pending}
                  onClick={() => checkCoupon.run().catch(() => {})}
                >
                  Apply
                </Button>
              </div>
              {discount && (
                <p className="mt-2 border border-student/30 bg-student-dim px-3 py-2 text-xs text-student">
                  {money(discount.discount)} off — you'll pay {money(discount.price)}
                </p>
              )}
              {couponError && <p className="mt-2 text-xs text-red-700">{couponError}</p>}
            </div>
          </div>

          {save.error && Object.keys(save.fieldErrors).length === 0 && (
            <p className="mt-5 whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
              {save.error.message}
            </p>
          )}
        </div>

        <footer className="flex items-center justify-between gap-3 border-t border-line px-6 py-5">
          <span className="font-display text-sm font-semibold text-ink">
            {money(discount ? discount.price : plan.price)}
          </span>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
            <Button
              variant="blue"
              loading={save.pending}
              disabled={!form.legal_name.trim() || !form.address_line.trim() || !form.city.trim() || form.pincode.length !== 6}
              onClick={() => save.run().catch(() => {})}
            >
              Continue to payment
            </Button>
          </div>
        </footer>
      </div>
    </div>
  )
}
