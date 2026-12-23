-- Add password login without changing existing accounts or corpus data.
ALTER TABLE week4.app_users
ADD COLUMN IF NOT EXISTS password_hash text;
