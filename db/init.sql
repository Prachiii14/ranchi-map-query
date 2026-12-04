-- Read-only role used by the API for LLM-generated queries
CREATE ROLE nl_reader LOGIN PASSWORD 'reader' NOSUPERUSER NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE ranchi TO nl_reader;
GRANT USAGE ON SCHEMA public TO nl_reader;
ALTER ROLE nl_reader SET statement_timeout = '5s';
ALTER ROLE nl_reader SET default_transaction_read_only = on;
