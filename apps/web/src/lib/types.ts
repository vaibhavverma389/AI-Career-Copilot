export type ApplicationStatus =
  | "saved"
  | "drafted"
  | "applied"
  | "assessment"
  | "interview"
  | "offered"
  | "rejected"
  | "withdrawn";

export type WorkMode = "remote" | "hybrid" | "onsite" | "unknown";
export type EligibilityStatus = "pass" | "fail" | "unknown";

export type DraftType =
  | "tailored_resume"
  | "cover_letter"
  | "internship_email"
  | "recruiter_message"
  | "linkedin_outreach"
  | "interview_followup"
  | "hr_inquiry";

export interface UserPreferences {
  target_roles: string[];
  preferred_locations: string[];
  work_modes: Array<"remote" | "hybrid" | "onsite">;
  expected_compensation_min: number | null;
  expected_compensation_max: number | null;
  compensation_currency: string;
  requires_visa_sponsorship: boolean | null;
  work_authorization: string | null;
  theme: "light" | "dark" | "system";
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  headline: string;
  university: string;
  degree: string;
  graduation_year: number | null;
  github_url: string | null;
  linkedin_url: string | null;
  portfolio_url: string | null;
  ai_consent_granted: boolean;
  ai_consent_at: string | null;
  email_verified: boolean;
  is_demo: boolean;
  auth_provider: string;
  preferences: UserPreferences;
  created_at: string;
  updated_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
  verification_token_preview?: string | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface EducationItem {
  institution: string;
  degree: string;
  field_of_study: string;
  graduation_year: number | null;
  gpa: string | null;
  verified: boolean;
}

export interface ExperienceItem {
  company: string;
  role: string;
  employment_type: string;
  start_date: string;
  end_date: string;
  location: string;
  bullets: string[];
  skills: string[];
  verified: boolean;
}

export interface ProjectItem {
  name: string;
  summary: string;
  tech_stack: string[];
  bullets: string[];
  url: string | null;
  metrics: string[];
  verified: boolean;
}

export interface CertificationItem {
  name: string;
  issuer: string;
  year: string | null;
  verified: boolean;
}

export interface SkillCategoryGroup {
  category: string;
  skills: string[];
}

export interface ExtractedResumeData {
  summary: string;
  technical_skills: string[];
  skill_categories: SkillCategoryGroup[];
  education: EducationItem[];
  work_experience: ExperienceItem[];
  internships: ExperienceItem[];
  projects: ProjectItem[];
  certifications: CertificationItem[];
  achievements: string[];
  verified_metrics: string[];
}

export interface ResumeQualityReport {
  overall_score: number;
  completeness_score: number;
  impact_score: number;
  formatting_score: number;
  missing_sections: string[];
  formatting_recommendations: string[];
  keyword_suggestions: string[];
  strengths: string[];
}

export interface EvidenceChunk {
  id: string;
  chunk_type: string;
  title: string;
  content: string;
  extracted_skills: string[];
  is_verified: boolean;
  embedding_model: string | null;
  embedding_dim: number | null;
}

export interface ResumeSummary {
  id: string;
  title: string;
  version: number;
  parent_resume_id: string | null;
  is_primary: boolean;
  source_type: string;
  original_filename: string | null;
  is_verified: boolean;
  quality_score: number;
  skill_count: number;
  project_count: number;
  chunk_count: number;
  model_version: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResumeDetail {
  id: string;
  title: string;
  version: number;
  parent_resume_id: string | null;
  is_primary: boolean;
  source_type: string;
  original_filename: string | null;
  raw_text: string;
  parsed_data: ExtractedResumeData;
  quality_report: ResumeQualityReport;
  is_verified: boolean;
  verified_at: string | null;
  prompt_injection_flags: string[];
  model_version: string | null;
  embedding_model: string | null;
  embedding_dim: number | null;
  chunks: EvidenceChunk[];
  created_at: string;
  updated_at: string;
}

export interface JobRecord {
  id: string;
  company_name: string;
  title: string;
  official_url: string | null;
  raw_description: string;
  content_hash: string;
  location: string;
  work_mode: WorkMode;
  experience_level: string;
  compensation_text: string;
  compensation_min: number | null;
  compensation_max: number | null;
  application_deadline: string | null;
  graduation_eligibility: string;
  application_method: string;
  verification_status: string;
  is_bookmarked: boolean;
  is_demo: boolean;
  prompt_injection_flags: string[];
  model_version: string | null;
  required_skills: string[];
  preferred_skills: string[];
  eligibility_constraints: string[];
  unknown_fields: string[];
  duplicate_warning: string | null;
  created_at: string;
  updated_at: string;
}

export interface EligibilityCheck {
  criterion: string;
  status: EligibilityStatus;
  reason: string;
  expected: string;
  candidate_value: string;
}

export interface RelevantProjectMatch {
  chunk_id: string;
  project_name: string;
  similarity: number;
  matched_skills: string[];
  excerpt: string;
}

export interface EvidenceCitation {
  requirement: string;
  requirement_kind: string;
  chunk_id: string | null;
  chunk_title: string;
  chunk_type: string;
  excerpt: string;
  match_method: string;
  similarity: number;
}

export interface LearningRecommendation {
  skill: string;
  priority: string;
  rationale: string;
  suggested_action: string;
}

export interface MatchRecord {
  id: string;
  resume_id: string;
  job_id: string;
  resume_title: string;
  job_title: string;
  company_name: string;
  overall_score: number;
  required_skills_score: number;
  project_relevance_score: number;
  preferred_skills_score: number;
  score_disclaimer: string;
  eligibility_status: EligibilityStatus;
  eligibility_checks: EligibilityCheck[];
  matched_skills: string[];
  missing_skills: string[];
  relevant_projects: RelevantProjectMatch[];
  evidence_citations: EvidenceCitation[];
  learning_recommendations: LearningRecommendation[];
  scoring_rubric_version: string;
  model_version: string;
  embedding_model: string;
  embedding_dim: number;
  used_fallback: boolean;
  created_at: string;
}

export interface TailoringChangeItem {
  id: string;
  section: "summary" | "project" | "experience" | "keywords";
  target_name: string;
  original_text: string;
  suggested_text: string;
  rationale: string;
  evidence_chunk_ids: string[];
  evidence_excerpt: string;
  status: "pending" | "accepted" | "rejected";
}

export interface DraftRecord {
  id: string;
  resume_id: string | null;
  job_id: string | null;
  match_id: string | null;
  draft_type: DraftType;
  title: string;
  content: string;
  structured_payload: {
    selected_projects?: string[];
    keyword_recommendations?: string[];
    summary_suggestion?: string;
    changes?: TailoringChangeItem[];
    fact_check_passed?: boolean;
    fact_check_warnings?: string[];
    tone?: string;
    recipient_name?: string;
  };
  citations: Array<{
    chunk_id: string;
    chunk_type: string;
    title: string;
    excerpt: string;
  }>;
  approval_status: "pending_review" | "approved" | "rejected";
  approved_at: string | null;
  model_version: string;
  used_fallback: boolean;
  human_review_notice: string;
  created_at: string;
  updated_at: string;
}

export interface ApplicationEvent {
  id: string;
  from_status: string | null;
  to_status: string;
  note: string;
  created_at: string;
}

export interface ApplicationRecord {
  id: string;
  job_id: string;
  resume_id: string | null;
  match_id: string | null;
  status: ApplicationStatus;
  company_name: string;
  role_title: string;
  official_url: string | null;
  applied_at: string | null;
  deadline_date: string | null;
  follow_up_date: string | null;
  notes: string;
  match_score: number | null;
  events: ApplicationEvent[];
  created_at: string;
  updated_at: string;
}

export interface AnalyticsSummary {
  total_applications: number;
  pending_applications: number;
  interviews: number;
  offers: number;
  rejections: number;
  average_match_score: number | null;
  total_jobs_saved: number;
  total_resumes: number;
  status_breakdown: Array<{ status: string; count: number }>;
  application_trends: Array<{ period: string; applications: number; interviews: number }>;
  most_requested_skills: Array<{ skill: string; count: number }>;
  skill_gaps: Array<{ skill: string; count: number }>;
  upcoming_deadlines: Array<{
    id: string;
    source: string;
    company_name: string;
    role_title: string;
    deadline_date: string;
    status: string;
  }>;
}
