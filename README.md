# Menitue AI · v2

An original, local-first AI workspace with a procedural 3D neural core, liquid-light typography, a curved interactive mode ribbon, and streaming conversations. No frontend build step or npm dependencies.

## Run on Windows, macOS or Linux

1. Install Node.js 20+ and Ollama if not installed.
2. Open a terminal and run `ollama pull qwen2.5:3b`, then start Ollama if it is not already running.
3. Clone this repository and run `npm start`.
4. Open **http://127.0.0.1:8788** and use Connection settings to select a model.

The Ollama and FreeLLMAPI providers default to local ports 11434 and 3001. FreeLLMAPI must expose an OpenAI-compatible /v1 API. Its running configuration determines available models. The OpenAI-compatible remote provider requires deliberate server-side configuration and may incur charges; no paid service is enabled by default.

Environment variables (set in your terminal before starting Node):
- `PORT` = 8788
- `OLLAMA_URL` = http://127.0.0.1:11434
- `GATEWAY_URL` = http://127.0.0.1:3001/v1
- `GATEWAY_API_KEY` = optional gateway credential
- `OPENAI_BASE_URL` = https://api.openai.com/v1
- `OPENAI_API_KEY` = optional configured provider credential

The HTTP server binds to loopback. API credentials remain in the server environment; never commit them. The app keeps conversations and attached text in browser local storage. A remote provider receives conversation content as necessary for inference. Use local Ollama for private local-only inference. Voice recognition depends on browser support and may be processed by the browser provider. No pretend AI responses: an offline provider produces an explicit error. Text attachments only; images and PDFs are not supported yet.

## Features

- Canvas-generated animated neural core with depth projection and pointer interaction.
- Liquid-light text hover and perspective ribbon of selectable workspace modes.
- Responsive sidebar, light/dark themes, local conversation history.
- Real streaming chat, stop generation, model discovery, copy and read aloud.
- Text attachments and optional browser voice dictation.
- Chat, code, structured thinking and creative modes via different system prompts.
- `npm test` runs local mock-provider integration tests.

## Visual references

The application is independently implemented and does not use third-party logos, visual assets, source code, or proprietary page layouts. Interaction inspirations:
- Lilyasha — Liquid Lens / Glass Text Hover
- Ol-ivier — Curved WebGL Ribbon Gallery (our implementation uses CSS perspective, not WebGL)
- Kam UIX — interactive gallery browsing and selection
- Couldbeumur — canvas-assisted AI chat concept

## Project scope

This is a replacement web workspace, not the previous CLI. The original CLI is preserved in the repository backup branch. ## GitHub Pages deployment

Run `npm run build:pages` to generate the static website in `docs/`. The GitHub Pages publishing source is the main branch's /docs folder. The hosted website uses Groq or OpenRouter via the provider's browser-accessible HTTPS API, with a user-supplied key held in page memory only. No shared paid API credential, Render service, or backend is required. Use the free model list on OpenRouter; Groq usage depends on your account limits. The local server remains available for Ollama and local gateway use. Never commit an API key. For higher-security production use, prefer a privately authenticated server over client-side credentials.
