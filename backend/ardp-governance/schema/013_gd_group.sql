CREATE TABLE IF NOT EXISTS ardp.gov_gd_group (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    gdb_job_id uuid UNIQUE,
    name varchar(200) NOT NULL,
    status varchar(20) NOT NULL CHECK (status IN ('CREATING', 'READY', 'FAILED', 'DELETING', 'DELETED')),
    input_uri text NOT NULL UNIQUE,
    report_uri text,
    status_msg text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    last_status_checked_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS gov_gd_group_one_creating ON ardp.gov_gd_group ((true)) WHERE status = 'CREATING';
CREATE INDEX IF NOT EXISTS gov_gd_group_status_created ON ardp.gov_gd_group (status, created_at DESC);
