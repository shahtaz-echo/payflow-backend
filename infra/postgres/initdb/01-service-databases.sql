-- Runs once, when Postgres initializes an empty volume.
-- One database + one role per service. Roles start WITHOUT a password:
-- infra/scripts/bootstrap-secrets.sh generates the passwords and stores them
-- in Secrets Manager, so no DB password ever lives in a file or env var.

CREATE ROLE payflow LOGIN;
CREATE DATABASE payflow OWNER payflow;

CREATE ROLE provider LOGIN;
CREATE DATABASE provider OWNER provider;

-- Services can't connect to each other's databases (owners keep access).
REVOKE CONNECT ON DATABASE payflow FROM PUBLIC;
REVOKE CONNECT ON DATABASE provider FROM PUBLIC;
REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;
