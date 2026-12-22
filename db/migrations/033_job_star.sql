CREATE TABLE IF NOT EXISTS app_job_star (
  user_id bigint NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  job_key text NOT NULL CHECK (length(job_key) BETWEEN 3 AND 256),
  saved_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(user_id, job_key)
);
