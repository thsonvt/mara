-- Show model activity without exposing keys, prompts or customer details.
SELECT k.key_alias, s.status, s.model_group, s.prompt_tokens, s.completion_tokens,
       s.request_duration_ms, s.session_id,
       (length(s.messages::text) > 4 OR length(s.proxy_server_request::text) > 4) AS has_input,
       length(s.response::text) > 4 AS has_output
FROM "LiteLLM_SpendLogs" s
JOIN "LiteLLM_VerificationToken" k ON k.token = s.api_key
WHERE k.key_alias IN ('mara-planner','mara-profile','mara-product')
ORDER BY s."startTime" DESC LIMIT 20;
