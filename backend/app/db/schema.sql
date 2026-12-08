-- Run this in Supabase SQL editor to set up the database schema.
-- Supabase Auth handles the auth.users table automatically.

-- Student profile: one per user
CREATE TABLE IF NOT EXISTS profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT DEFAULT '',
    college TEXT DEFAULT '',
    degree TEXT DEFAULT '',
    branch TEXT DEFAULT '',
    cgpa TEXT DEFAULT '',
    graduation_year TEXT DEFAULT '',
    skills JSONB DEFAULT '[]',          -- ["Python", "React", ...]
    projects JSONB DEFAULT '[]',        -- [{title, description, tech, link}]
    internships JSONB DEFAULT '[]',     -- [{company, role, duration, description}]
    achievements JSONB DEFAULT '[]',    -- ["Won hackathon X", ...]
    linkedin_url TEXT DEFAULT '',
    github_url TEXT DEFAULT '',
    -- Gmail OAuth tokens (encrypted at rest by Supabase)
    gmail_access_token TEXT,
    gmail_refresh_token TEXT,
    gmail_token_expiry TIMESTAMPTZ,
    gmail_connected BOOLEAN DEFAULT FALSE,
    -- Placement email filter
    placement_sender_email TEXT DEFAULT '',
    placement_subject_keywords JSONB DEFAULT '["placement", "recruitment", "drive", "hiring"]',
    -- Subscription
    stripe_customer_id TEXT,
    subscription_plan TEXT DEFAULT 'free',  -- 'free' | 'pro'
    applications_this_month INT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Jobs detected from placement emails
CREATE TABLE IF NOT EXISTS jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    -- Parsed from email
    company_name TEXT NOT NULL,
    role TEXT DEFAULT '',
    ctc TEXT DEFAULT '',
    eligibility TEXT DEFAULT '',
    required_skills JSONB DEFAULT '[]',
    deadline TEXT DEFAULT '',
    apply_url TEXT DEFAULT '',
    -- Raw email data
    email_subject TEXT DEFAULT '',
    email_from TEXT DEFAULT '',
    email_body TEXT DEFAULT '',
    email_date TIMESTAMPTZ,
    gmail_message_id TEXT UNIQUE,
    -- Research
    research_summary JSONB,             -- {about, culture, tech_focus, interview_tips}
    -- Pipeline status
    status TEXT DEFAULT 'new',          -- new | parsing | researching | cv_ready | form_analyzed | ready_for_review | applying | applied | skipped | failed
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Applications: one per job, tracks the actual submission
CREATE TABLE IF NOT EXISTS applications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    job_id UUID NOT NULL UNIQUE REFERENCES jobs(id) ON DELETE CASCADE,
    -- CV
    cv_storage_path TEXT,               -- Supabase Storage path to tailored CV PDF
    cv_tailored_content JSONB,          -- {summary, skills, projects, achievements} tailored text
    -- Form
    form_fields JSONB DEFAULT '[]',     -- [{label, type, value, required}] detected fields
    form_type TEXT DEFAULT 'unknown',   -- 'google_form' | 'company_site' | 'email'
    form_screenshot_path TEXT,          -- Supabase Storage path to form screenshot
    -- Approval
    approved_at TIMESTAMPTZ,
    approved_by UUID REFERENCES auth.users(id),
    -- Submission
    submitted_at TIMESTAMPTZ,
    confirmation_screenshot_path TEXT,
    submission_notes TEXT,
    -- Status
    status TEXT DEFAULT 'pending_review', -- pending_review | approved | submitted | failed | skipped
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Enable Row Level Security
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE applications ENABLE ROW LEVEL SECURITY;

-- RLS policies: users can only see/modify their own rows
CREATE POLICY "profiles: own rows" ON profiles FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "jobs: own rows" ON jobs FOR ALL USING (auth.uid() = user_id);
CREATE POLICY "applications: own rows" ON applications FOR ALL USING (auth.uid() = user_id);

-- Service role bypasses RLS (used by backend), but still needs table privileges.
-- The frontend only uses Supabase for login, so no other role is granted access.
GRANT USAGE ON SCHEMA public TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.profiles, public.jobs, public.applications TO service_role;

-- Updated_at trigger
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER profiles_updated_at BEFORE UPDATE ON profiles FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER jobs_updated_at BEFORE UPDATE ON jobs FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER applications_updated_at BEFORE UPDATE ON applications FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Supabase Storage buckets (run in Supabase dashboard > Storage)
-- Create bucket: 'cvs'          (private, per-user CVs)
-- Create bucket: 'screenshots'  (private, form screenshots)
