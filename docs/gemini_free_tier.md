# Gemini API Free Tier Limits & Multi-Provider Notes (Week 1)

Per `master-plan.md` ("Gemini free tier limits: check before Week 7") and `prem.md` ("Confirm free tier limits and record them in the plan"):

## Gemini API Free Tier Baseline (Google AI Studio)
- **Scope**: Enforced per Google Cloud / AI Studio **project** (creating multiple API keys under one project shares the same quota).
- **Reset Schedule**: Requests Per Day (RPD) reset daily at midnight Pacific Time (PT).
- **Rate-Limit Dimensions**:
  - **RPM (Requests Per Minute)**: Typically **5–15 RPM** on free-tier Flash/Flash-Lite/preview models (`HTTP 429` if exceeded).
  - **TPM (Input Tokens Per Minute)**: Typically **250,000 TPM** on standard Flash-class free-tier models.
  - **RPD (Requests Per Day)**: Typically **50–500 RPD** depending on model tier; heavier/flagship models are generally paid-tier only.
- **Data Privacy Note**: On the free tier, Google may use API inputs/outputs for product improvement. Never send unredacted secrets, credentials, tokens, or PII — `ai_engine/redaction.py` runs deterministically before every LLM call.
- **Live Project Check**: Verify your project's current live limits in Google AI Studio: https://aistudio.google.com/rate-limit

## Multi-Provider Fallback Strategy
To stay resilient against free-tier `429` rate limits during demos and testing, `ai_engine/providers.py` supports:
1. **Google Gemini** (`GEMINI_API_KEY` / `GOOGLE_API_KEY`) — primary
2. **OpenAI** (`OPENAI_API_KEY`)
3. **Anthropic** (`ANTHROPIC_API_KEY`)
4. **Groq** (`GROQ_API_KEY`)
5. **OpenRouter** (`OPENROUTER_API_KEY`)
6. **Mistral / DeepSeek / Together** (`MISTRAL_API_KEY`, `DEEPSEEK_API_KEY`, `TOGETHER_API_KEY`)
7. **Ollama / Local OpenAI-compatible** (`OLLAMA_BASE_URL`)
8. **Deterministic Offline Fallback** (`MockLLMProvider`, when explicitly selected or in offline test mode)
