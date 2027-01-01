# Model providers

pib has the providers and models of [pi](https://github.com/earendil-works/pi)'s catalog that take a key: 40 providers and 1,719 models. Type `/login` in pib to [connect one](#connecting-an-account), or set its variable before you start.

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

## Connecting an account

`/login` lists the providers: sign-ins and plans first, then the ones that take a key. `/login openrouter` goes straight to one. A key that you paste shows as dots, and is kept neither in the history nor in the session. `/logout` disconnects.

Outside the interface:

```sh
pib auth                                  # what is connected
pib auth login chatgpt                    # sign in with the browser
pib auth login deepseek                   # paste a key
pass show openai | pib auth login openai --api-key
pib auth logout chatgpt
```

Everything goes to [`auth.json`](#keys-in-a-file), which only you can read. What is there goes before the environment variable of the same provider; pib tells you when both are set. New threads and leaders use the account too. The leaders already open take it at once, or with `/reload` if they were at work, as does another pib that is open.

> [!NOTE]
> The sign-ins of ChatGPT and OpenRouter follow the pages of both, and are tested against a server that imitates them. **Nobody has used them with a real account yet.** The same goes for the plans below. If one fails for you, please [open an issue](https://github.com/gilbertsahumada/pib/issues), without the address of the sign-in page.

### ChatGPT

`/login openai` → "Continue with ChatGPT" uses the Codex allowance of your ChatGPT plan, in the way that [OpenAI documents for open-source apps](https://developers.openai.com/siwc/token-sharing-open-source) that run on your computer. pib presents itself as pib, and OpenAI gives it an identity of its own, which you can revoke in ChatGPT's settings.

1. The browser opens OpenAI's page. Allow pib to use your plan; without that permission there is nothing to connect.
2. The page returns to pib, at an address of this computer. If pib is on another machine, over SSH for instance, the browser ends on a page that does not load: copy its whole address and paste it into pib.
3. Choose one of the plan's models: `/model openai/`.

The plan's limits are shared with your other apps that use it. When you reach them, pib says so and does not insist: wait, look at [your usage](https://chatgpt.com/settings/usage), or use a key with `/login openai`. pib never moves on to a key by itself, because that costs money. If there are threads at work, [everything pauses](usage.md#with-a-plan) and Enter tries again.

pib renews the sign-in by itself. If you use the same `auth.json` with pi (`PI_CODING_AGENT_DIR`), pi does not know this kind of sign-in: let only pib use it.

### OpenRouter

`/login openrouter` → "Continue with OpenRouter" opens [OpenRouter's page](https://openrouter.ai/docs/guides/overview/auth/oauth), where you allow pib and can set a limit. It creates an ordinary key, which is charged to your OpenRouter credit. `/logout` forgets it here; delete it in [your keys](https://openrouter.ai/settings/keys) to end it.

### Plans that work with a key

Get the key on the plan's page and paste it in `/login`. The plan is paid already, so pib shows costs as `~$0.21 plan`: what the same would cost with a key, and nothing is charged. A [spending limit](usage.md#with-a-plan) works on that number.

| Plan | Name in pib | Good to know |
|---|---|---|
| [Kimi Code](https://www.kimi.com/code/docs/en/) | `kimi-coding` | For interactive use only, [says Kimi](https://www.kimi.com/code/docs/en/kimi-code/community-guidelines.html): not for `pib -p` in scripts. Outside China the address is `https://api.kimi.ai/coding/v1`: see below |
| [OpenCode Go](https://opencode.ai/docs/go/) | `opencode-go` | |
| Qwen Token Plan | `qwen-token-plan`, `qwen-token-plan-individual`, and both with `-cn` | One for each kind of plan and region |
| Xiaomi MiMo Token Plan | `xiaomi-token-plan-cn`, `-ams`, `-sgp` | One for each region |
| MiniMax | `minimax`, `minimax-cn` | The keys that start with `sk-cp-` |
| [Mistral](https://docs.mistral.ai/admin/billing-usage/subscriptions) Pro, Max and Team | `mistral` | An ordinary key, which uses the plan's monthly API allowance first. Its keys all look the same, so pib shows the API's prices |
| [Fireworks Fire Pass](https://docs.fireworks.ai/firepass) | `fireworks` | The keys that start with `fpk_`. Closed to new subscriptions |
| [GLM Coding Plan](https://docs.z.ai/devpack/overview) of Z.AI | `zai`, `zai-coding-cn` | Its keys look like the others, so pib shows the API's prices. Z.AI allows the plan [only in the tools that it lists](https://docs.z.ai/devpack/tool/others), and pib is not one of them |

A Fire Pass key only opens the routes that the pass covers, now `accounts/fireworks/routers/kimi-fast-latest`, so pib offers no other Fireworks model with it. The pass is for personal use that is not production. If Fireworks changes the route, add the new one to [`models.json`](#your-own-servers-and-models).

To use another address of a provider, put it in `models.json`: `{"providers": {"kimi-coding": {"baseUrl": "https://api.kimi.ai/coding/v1"}}}`.

### Sign-ins that pib does not have

pib only signs in as itself. pi and others reach some plans with the identity of another program, and pib does not do that. What is missing for each:

| Plan | What its owner says | What it would take |
|---|---|---|
| GitHub Copilot | "[You create a GitHub OAuth App (or GitHub App), users authorize it, and you pass their access token to the SDK.](https://docs.github.com/en/copilot/how-tos/copilot-sdk/setup/github-oauth)" | Registering pib at GitHub, and running Copilot's SDK, since no other way to the models is documented |
| Claude (Pro, Max...) | "[Anthropic does not permit third-party developers to offer Claude.ai login into their own applications](https://code.claude.com/docs/en/legal-and-compliance)" | Not allowed. Use an API key |
| SuperGrok (xAI) | "[OAuth applications are currently available to select partners.](https://docs.grok.com/build/agents-window/security/oauth-applications.md)" | xAI accepting pib as a partner |
| Kimi Code, without a key | "[you need to manually configure an API Key to complete authentication.](https://www.kimi.com/code/docs/en/)" | Nothing: use a key |
| Google AI Ultra | "[Only connect your Google AI Ultra plan to the officially listed eligible apps](https://aistudio.google.com/docs/google-ai-plan-in-other-apps.md)" | pib's authors [asking Google](https://aistudio.google.com/docs/google-ai-ultra-coding-agent-interest.md) to be listed |
| Muse Code (Meta) | "[It works only through the Muse Code CLI](https://dev.meta.ai/docs/muse-code/subscriptions.md)" | Not allowed. Use an API key |

`pib --engine pi` uses the ones that your installed pi has.

## How well tested they are

Only Anthropic has been tried with its real service, with a key. For the others, a test builds the same requests with pib and with the real pi, for every model, and checks that they are the same and that both understand the same replies ([how](../CONTRIBUTING.md#tests)). If one fails for you, please [open an issue](https://github.com/gilbertsahumada/pib/issues).

pib differs from pi on purpose in a few things:

- With Anthropic's own API it uses the current API version and `fallbacks: "default"`.
- pib uses Anthropic's [message threads](usage.md#good-to-know) as pi does, with three additions: if the model declines a request, pib repeats it without a thread, so that the API can try the fallback model; if the API can't keep the conversation, pib stops asking for it; and it also goes on from replies signed with the dated name of the model.
- It says that it is pib, not pi, and does not send the headers with which pi credits its site at OpenRouter and other routers.
- With [a plan](#plans-that-work-with-a-key), it says that the cost is not charged. It is the same number as in pi, except for the plans of Qwen and Xiaomi, which have no prices: pi shows $0, and pib what others ask for the same model.
- With Radius, the list of models is the one in the catalog, not the one that the gateway publishes.

## Amazon Bedrock and Google Vertex AI

**Amazon Bedrock** also takes `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (with `AWS_SESSION_TOKEN` if they are temporary), or `AWS_PROFILE`. A profile that has no keys of its own, such as one with single sign-on, a role or a container's credentials, needs the `aws` command, version 2. The region comes from the model's ARN, `AWS_REGION`, `AWS_DEFAULT_REGION` or the profile; without any, it is the model's usual one.

**Google Vertex AI** also takes the credentials of `gcloud auth application-default login`, or a service account's file in `GOOGLE_APPLICATION_CREDENTIALS`. Both need `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION`. Service accounts need the `openssl` command. Other kinds of credentials, such as workload identity federation, are not supported.

## Keys in a file

`auth.json`, in the [configuration directory](usage.md#keys-and-configuration), is where `/login` saves. You can also write it yourself, with keys and settings:

```json
{
  "openai": { "type": "api_key", "key": "sk-..." },
  "azure": { "type": "api_key", "key": "$MY_AZURE_KEY", "env": { "AZURE_OPENAI_RESOURCE_NAME": "my-resource" } }
}
```

A value can be the key itself, a variable (`$NAME` or `${NAME}`) or a command that prints it (`!op read ...`). `$$` stands for a dollar sign. A ChatGPT sign-in is there too, as `"type": "oauth"`: leave that one to pib. The model's tools `read`, `grep`, `write` and `edit` don't reach this file, [though `bash` can](usage.md#pibs-own-configuration).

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
