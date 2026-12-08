-- Runs last, once, on an empty volume. A NULL password can't authenticate over
-- the network, so the superuser is reachable only via the container's local
-- socket (trust auth): docker compose exec postgres psql -U postgres
ALTER ROLE postgres PASSWORD NULL;
