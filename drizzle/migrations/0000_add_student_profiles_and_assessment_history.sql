CREATE TABLE public.profiles (
  id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  full_name text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

GRANT SELECT ON public.profiles TO authenticated;
GRANT ALL ON public.profiles TO service_role;

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Students can view their own profile"
ON public.profiles FOR SELECT TO authenticated
USING (id = (select auth.uid()));

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  INSERT INTO public.profiles (id, full_name)
  VALUES (new.id, COALESCE(NULLIF(TRIM(new.raw_user_meta_data ->> 'full_name'), ''), 'Student'));
  RETURN new;
END;
$$;

CREATE TRIGGER on_auth_user_created
AFTER INSERT ON auth.users
FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

CREATE TABLE public.assessment_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  machine jsonb NOT NULL,
  profile jsonb NOT NULL,
  results jsonb NOT NULL
);

GRANT SELECT, INSERT, DELETE ON public.assessment_history TO authenticated;
GRANT ALL ON public.assessment_history TO service_role;

ALTER TABLE public.assessment_history ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Students can view their own assessments"
ON public.assessment_history FOR SELECT TO authenticated
USING (user_id = (select auth.uid()));

CREATE POLICY "Students can save their own assessments"
ON public.assessment_history FOR INSERT TO authenticated
WITH CHECK (user_id = (select auth.uid()));

CREATE POLICY "Students can delete their own assessments"
ON public.assessment_history FOR DELETE TO authenticated
USING (user_id = (select auth.uid()));

CREATE INDEX assessment_history_user_created_idx
ON public.assessment_history (user_id, created_at DESC);