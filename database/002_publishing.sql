-- Run once after the initial seven-table schema.
ALTER TABLE public.scheduled_posts
ADD COLUMN IF NOT EXISTS made_for_kids boolean;

-- Existing rows must be explicitly reviewed; new API schedules require a value.
