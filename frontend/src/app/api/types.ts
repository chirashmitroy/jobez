/**
 * Response shapes, copied from the backend's generated ENDPOINTS.md.
 *
 * Money is a string everywhere ("250000.00") so paise never go through a float.
 * Dates are ISO strings. Ids are numbers.
 */

export type WorkMode = 'ONSITE' | 'REMOTE' | 'HYBRID' | 'BOTH'
export type KycStatus = 'NONE' | 'PENDING' | 'VERIFIED' | 'FAILED'
export type Standing = 'NORMAL' | 'RESTRICTED' | 'BANNED'
export type ProjectStatus = 'DRAFT' | 'ACTIVE' | 'NEGOTIATING' | 'COMPLETED'
export type ApplicationStatus = 'PENDING' | 'SHORTLISTED' | 'ACCEPTED' | 'REJECTED'
export type ApplicationOutcome = 'NONE' | 'COMPLETED' | 'ABANDONED' | 'CANCELLED_AFTER_ACCEPT'
export type SkillLevel = 'SELF' | 'DOCUMENT' | 'CONFIRMED' | 'ASSESSED' | 'PLATFORM'
export type PlanTier = 'STANDARD' | 'INSURED' | 'INSURED_PLUS'
export type SubscriptionStatus = 'PENDING' | 'ACTIVE' | 'FAILED' | 'CANCELLED'
export type DistanceRule = 'STRICT' | 'FLEXIBLE'
export type ConsentPurpose =
  | 'ACCOUNT'
  | 'MARKETPLACE'
  | 'LOCATION'
  | 'VERIFICATION'
  | 'ANALYTICS'
  | 'MARKETING'

export type Profile = {
  id: number
  email: string
  first_name: string
  last_name: string
  avatar_url: string
  bio: string
  company_name: string
  work_mode: WorkMode
  phone: string
  kyc_status: KycStatus
  gstin: string
  standing: Standing
  restricted_until: string | null
}

export type PrivacyNotice = {
  version: string
  url: string
  summary: string
  effective_at: string
}

/** What /api/auth/me/, /dev-login/ and /google/ all return. */
export type Session = {
  profile: Profile
  phone_verified: boolean
  kyc_status: KycStatus
  has_active_plan: boolean
  consent_required: boolean
  notice: PrivacyNotice | null
  erasure_pending: boolean
}

export type Lookup = { id: number; name: string; slug: string }

export type Skill = Lookup & { category: string; is_technical: boolean }

export type MySkill = {
  id: number
  skill: number
  skill_name: string
  years_experience: string
  level: SkillLevel
  assessed_until: string | null
}

export type Requirement = {
  skill_id: number
  skill_name: string
  is_mandatory: boolean
  min_years: string | null
}

export type Project = {
  id: number
  owner: { id: number; name: string }
  title: string
  description: string
  other_info: string
  project_type: string
  industry: string
  deadline: string | null
  work_mode: WorkMode
  location_name: string
  latitude: string | null
  longitude: string | null
  distance_rule: DistanceRule
  max_distance_km: string
  rising_talent_enabled: boolean
  payment_amount: string
  currency: string
  payment_terms: string
  terms_and_conditions: string
  status: ProjectStatus
  applicant_count: number
  requirements: Requirement[]
  is_new: boolean
  distance_km: number | null
  under_review: boolean
  created_at: string
}

export type Application = {
  id: number
  project: number
  project_title: string
  status: ApplicationStatus
  cover_note: string
  quoted_amount: string | null
  timeline_days: number | null
  outcome: ApplicationOutcome
  payment_status_note: string
  created_at: string
}

/** One row of the ranked applicants screen. */
export type RankedApplicant = {
  application_id: number
  applicant: { id: number; name: string; avatar_url: string; work_mode: WorkMode }
  proposal: { cover_note: string; quoted_amount: string | null; timeline_days: number | null }
  status: ApplicationStatus
  final_score: number
  reasons: string[]
  is_rising: boolean
  distance_km: number | null
  eligible: boolean
  ineligible_reason: string
  scoring: boolean
  conversation_id: number | null
}

/**
 * The applicants endpoint pages with `?page=N` but answers with no `count` or
 * `next` — only `tab`, `page` and `results`. A full page therefore means
 * "there may be more", which is how the UI has to decide to show Load more.
 */
export type ApplicantsPage = {
  tab: string
  page: number
  results: RankedApplicant[]
}

export const APPLICANTS_PAGE_SIZE = 20

/** The "why is this person ranked here?" breakdown. */
export type ScoreBreakdown = {
  application_id: number
  eligible: boolean
  ineligible_reason: string
  is_rising: boolean
  fit: number
  reputation: number
  proximity: number
  verification: number
  proposal: number
  responsiveness: number
  bonus: number
  penalty: number
  dampener: number
  final_score: number
  distance_km: number | null
  reasons: string[]
  config_version: number
  scored_at: string
}

export type PublicProfile = {
  id: number
  name: string
  avatar_url: string
  bio: string
  company_name: string
  work_mode: WorkMode
  member_since: string
  rating: number | null
  completed_projects: number
  review_count: number
  skills: { skill_id: number; name: string; years_experience: string; level: SkillLevel }[]
  badges: string[]
  fmc_statement: string
}

export type Review = {
  id: number
  rating: number
  comment: string
  reviewer_name?: string
  project_title?: string
  created_at: string
}

export type Conversation = {
  conversation_id: number
  kind: 'DIRECT' | 'GROUP'
  name: string
  member_names: string[]
  unread_count: number
  last_message_at: string | null
  application_id: number | null
  safety_warning: string | null
}

export type Message = {
  id: number
  conversation: number
  sender: number
  sender_name: string
  body: string
  has_attachment: boolean
  attachment_name: string
  risk_decision: 'ALLOW' | 'WARN' | 'BLOCK'
  created_at: string
}

export type Notification = {
  id: number
  category: string
  title: string
  body: string
  data: Record<string, number | string>
  is_read: boolean
  read_at: string | null
  created_at: string
}

export type Plan = {
  id: number
  tier: PlanTier
  display_name: string
  duration_months: number
  price: string
  currency: string
  features: string[]
  verification_quota: number
  assessment_quota: number
}

export type Subscription = {
  id: number
  plan: Plan
  status: SubscriptionStatus
  starts_at: string | null
  ends_at: string | null
  cancel_requested_at: string | null
  created_at: string
}

/** PATCH /api/applications/{id}/ answers with this narrow shape, not the row. */
export type ApplicationStatusPatch = { id: number; status: ApplicationStatus }

export type Checkout = {
  provider: string
  order_id: string
  amount: number // paise
  currency: string
  key_id: string
  checkout_url: string
}

export type CheckoutResponse = {
  subscription: Subscription
  checkout: Checkout
}

export type PortfolioItem = {
  id: number
  title: string
  url: string
  description: string
}

/* Paging shapes ----------------------------------------------------------- */

export type NumberedPage<T> = {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export type CursorPage<T> = {
  next: string | null
  previous: string | null
  results: T[]
}
