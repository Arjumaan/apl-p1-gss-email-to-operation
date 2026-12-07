"""Create the GSS schema from section 7 of AGENTS.md."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table departments (code text primary key, name text not null)
        """
    )
    op.execute(
        """
        create table mailboxes (
          id serial primary key, address text unique not null, display_name text,
          imap_host text, imap_port int, smtp_host text, smtp_port int, username text,
          department_hint text references departments(code), active boolean default true)
        """
    )
    op.execute(
        """
        create table users (
          id serial primary key, name text not null, email text unique not null,
          role text not null check (role in ('staff','manager','admin')),
          department text references departments(code), password_hash text not null)
        """
    )
    op.execute(
        """
        create table jobs (
          id bigserial primary key, reference_no text unique not null,
          dept_code text references departments(code), type text, customer_name text,
          status text default 'open', created_at timestamptz default now())
        """
    )
    op.execute(
        """
        create table emails (
          id bigserial primary key, mailbox_id int references mailboxes(id),
          message_id text unique not null, in_reply_to text, references_header text, thread_id text,
          from_addr text, from_name text, to_addrs text, subject text, body_text text,
          has_attachments boolean default false, attachment_names text[],
          received_at timestamptz, job_id bigint references jobs(id),
          status text default 'new' check (status in ('new','understood','routed','drafted','needs_review','done','error')),
          error_detail text, created_at timestamptz default now())
        """
    )
    op.execute(
        """
        create table classifications (
          id bigserial primary key, email_id bigint unique references emails(id) on delete cascade,
          category text, urgency text, intent text, customer_name text, existing_reference text,
          summary text, confidence numeric, extracted jsonb default '{}', rule_hits jsonb default '{}',
          model text, latency_ms int, corrected_category text, created_at timestamptz default now())
        """
    )
    op.execute(
        """
        create table reference_counters (
          dept_code text, year int, last_value int default 0, primary key (dept_code, year))
        """
    )
    op.execute(
        """
        create table tasks (
          id bigserial primary key, job_id bigint references jobs(id), email_id bigint references emails(id),
          department text references departments(code), title text, priority text,
          owner_user_id int references users(id),
          status text default 'open' check (status in ('open','in_progress','done')),
          due_at timestamptz, escalated boolean default false, completed_at timestamptz,
          created_at timestamptz default now(), unique (email_id))
        """
    )
    op.execute(
        """
        create table drafts (
          id bigserial primary key, email_id bigint unique references emails(id),
          subject text, body text, edited_body text,
          status text default 'pending' check (status in ('pending','approved','rejected','sent')),
          approved_by int references users(id), approved_at timestamptz, sent_at timestamptz,
          created_at timestamptz default now())
        """
    )
    op.execute(
        """
        create table followups (
          id bigserial primary key, job_id bigint references jobs(id), step int, due_at timestamptz,
          status text default 'scheduled' check (status in ('scheduled','task_created','cancelled')),
          unique (job_id, step))
        """
    )
    op.execute(
        """
        create table sla_rules (
          category text, priority text, due_minutes int, escalate_after_minutes int,
          primary key (category, priority))
        """
    )
    op.execute(
        """
        create table audit_log (
          id bigserial primary key, actor text, action text, target_type text, target_id text,
          detail jsonb default '{}', created_at timestamptz default now())
        """
    )


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("sla_rules")
    op.drop_table("followups")
    op.drop_table("drafts")
    op.drop_table("tasks")
    op.drop_table("reference_counters")
    op.drop_table("classifications")
    op.drop_table("emails")
    op.drop_table("jobs")
    op.drop_table("users")
    op.drop_table("mailboxes")
    op.drop_table("departments")
