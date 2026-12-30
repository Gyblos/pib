# Model providers

pib has the providers and models of [pi](https://github.com/earendil-works/pi)'s catalog that take a key: 40 providers and 1,719 models. Set the variable of yours and start pib, or add the key to [`auth.json`](#keys-in-a-file).

```sh
export GEMINI_API_KEY=...
pib --list-models                       # what you can use now
pib --model google/gemini-4-argon       # provider/model
pib --model openai/gpt-6.2-sol:high     # and thinking level
```

Without `--model`, pib uses the model in your settings, else the first provider below that has a key.

| Provider | Name | What to set |
|---|---|---|
| Anthropic | `anthropic` | `ANTHROPIC_AUTH_TOKEN` or `ANTHROPIC_API_KEY` |
| OpenAI | `openai` | `OPENAI_API_KEY` |
| Google | `google` | `GEMINI_API_KEY` |
| OpenRouter | `openrouter` | `OPENROUTER_API_KEY` |
| Amazon Bedrock | `amazon-bedrock` | `AWS_BEARER_TOKEN_BEDROCK`, or [an AWS account](#amazon-bedrock-and-google-vertex-ai) |
| Google Vertex AI | `google-vertex` | `GOOGLE_CLOUD_API_KEY`, or [a Google Cloud account](#amazon-bedrock-and-google-vertex-ai) |
| Azure | `azure` | `AZURE_OPENAI_API_KEY`, and `AZURE_OPENAI_BASE_URL` or `AZURE_OPENAI_RESOURCE_NAME` |
| Mistral | `mistral` | `MISTRAL_API_KEY` |
| xAI | `xai` | `XAI_API_KEY` |
| DeepSeek | `deepseek` | `DEEPSEEK_API_KEY` |
| Groq | `groq` | `GROQ_API_KEY` |
| Cerebras | `cerebras` | `CEREBRAS_API_KEY` |
| Moonshot AI | `moonshotai` | `MOONSHOT_API_KEY` |
| Moonshot AI CN | `moonshotai-cn` | `MOONSHOT_API_KEY` |
| Kimi For Coding | `kimi-coding` | `KIMI_API_KEY` |
| Z.AI | `zai` | `ZAI_API_KEY` |
| Z.AI Coding CN | `zai-coding-cn` | `ZAI_CODING_CN_API_KEY` |
| MiniMax | `minimax` | `MINIMAX_API_KEY` |
| MiniMax CN | `minimax-cn` | `MINIMAX_CN_API_KEY` |
| Meta | `meta` | `META_API_KEY` |
| Radius | `radius` | `RADIUS_API_KEY` |
| Vercel AI Gateway | `vercel-ai-gateway` | `AI_GATEWAY_API_KEY` |
| Cloudflare AI Gateway | `cloudflare-ai-gateway` | `CLOUDFLARE_API_KEY`, `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_GATEWAY_ID` |
| Cloudflare Workers AI | `cloudflare-workers-ai` | `CLOUDFLARE_API_KEY` and `CLOUDFLARE_ACCOUNT_ID` |
| Hugging Face | `huggingface` | `HF_TOKEN` |
| Fireworks | `fireworks` | `FIREWORKS_API_KEY` |
| Together | `together` | `TOGETHER_API_KEY` |
| Baseten | `baseten` | `BASETEN_API_KEY` |
| NVIDIA | `nvidia` | `NVIDIA_API_KEY` |
| OpenCode Zen | `opencode` | `OPENCODE_API_KEY` |
| OpenCode Go | `opencode-go` | `OPENCODE_API_KEY` |
| Ant Ling | `ant-ling` | `ANT_LING_API_KEY` |
| Qwen Token Plan Team | `qwen-token-plan` | `QWEN_TOKEN_PLAN_TEAM_API_KEY` or `QWEN_TOKEN_PLAN_API_KEY` |
| Qwen Token Plan Team CN | `qwen-token-plan-cn` | `QWEN_TOKEN_PLAN_TEAM_CN_API_KEY` or `QWEN_TOKEN_PLAN_CN_API_KEY` |
| Qwen Token Plan Individual | `qwen-token-plan-individual` | `QWEN_TOKEN_PLAN_INDIVIDUAL_API_KEY` or `QWEN_TOKEN_PLAN_API_KEY` |
| Qwen Token Plan Individual CN | `qwen-token-plan-individual-cn` | `QWEN_TOKEN_PLAN_INDIVIDUAL_CN_API_KEY` or `QWEN_TOKEN_PLAN_CN_API_KEY` |
| Xiaomi | `xiaomi` | `XIAOMI_API_KEY` |
| Xiaomi Token Plan CN | `xiaomi-token-plan-cn` | `XIAOMI_TOKEN_PLAN_CN_API_KEY` |
| Xiaomi Token Plan AMS | `xiaomi-token-plan-ams` | `XIAOMI_TOKEN_PLAN_AMS_API_KEY` |
| Xiaomi Token Plan SGP | `xiaomi-token-plan-sgp` | `XIAOMI_TOKEN_PLAN_SGP_API_KEY` |

**GitHub Copilot and ChatGPT subscriptions** need a sign-in that pib does not have yet. `pib --engine pi` can use them through your installed pi.

## How well tested they are

Only Anthropic has been tried with its real service. For the others, a test builds the same requests with pib and with the real pi, for every model, and checks that they are the same and that both understand the same replies ([how](../CONTRIBUTING.md#tests)). If one fails for you, please [open an issue](https://github.com/Gyblos/pi-blood/issues).

pib differs from pi on purpose in a few things:

- With Anthropic's own API it uses the current API version and `fallbacks: "default"`.
- pib uses Anthropic's [message threads](usage.md#good-to-know) as pi does, with three additions: if the model declines a request, pib repeats it without a thread, so that the API can try the fallback model; if the API can't keep the conversation, pib stops asking for it; and it also goes on from replies signed with the dated name of the model.
- It says that it is pib, not pi, and does not send the headers with which pi credits its site at OpenRouter and other routers.
- With Radius, the list of models is the one in the catalog, not the one that the gateway publishes.

## Amazon Bedrock and Google Vertex AI

**Amazon Bedrock** also takes `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (with `AWS_SESSION_TOKEN` if they are temporary), or `AWS_PROFILE`. A profile that has no keys of its own, such as one with single sign-on, a role or a container's credentials, needs the `aws` command, version 2. The region comes from the model's ARN, `AWS_REGION`, `AWS_DEFAULT_REGION` or the profile; without any, it is the model's usual one.

**Google Vertex AI** also takes the credentials of `gcloud auth application-default login`, or a service account's file in `GOOGLE_APPLICATION_CREDENTIALS`. Both need `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION`. Service accounts need the `openssl` command. Other kinds of credentials, such as workload identity federation, are not supported.

## Keys in a file

`auth.json`, in the [configuration directory](usage.md#keys-and-configuration), can hold the keys and settings instead of the environment:

```json
{
  "openai": { "type": "api_key", "key": "sk-..." },
  "azure": { "type": "api_key", "key": "$MY_AZURE_KEY", "env": { "AZURE_OPENAI_RESOURCE_NAME": "my-resource" } }
}
```

A value can be the key itself, a variable (`$NAME` or `${NAME}`) or a command that prints it (`!op read ...`). `$$` stands for a dollar sign.

## Your own servers and models

`models.json`, next to it, adds providers and models or changes the ones in the catalog, in [pi's format](https://github.com/earendil-works/pi):

```json
{
  "providers": {
    "ollama": {
      "baseUrl": "http://localhost:11434/v1",
      "api": "openai-completions",
      "apiKey": "ollama",
      "models": [{ "id": "qwen3-coder", "contextWindow": 128000, "input": ["text"] }]
    }
  }
}
```

`api` is one of `anthropic-messages`, `openai-completions`, `openai-responses`, `azure-openai-responses`, `google-generative-ai`, `google-vertex`, `mistral-conversations`, `bedrock-converse-stream` or `pi-messages`. Add `"image"` to `input` if the model can see, and `"cost"` if you want to use a [spending limit](usage.md#spending-limit).
