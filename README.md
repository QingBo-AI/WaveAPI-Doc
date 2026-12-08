# WaveAPI Documentation

WaveAPI is QingBo's unified AI model API gateway — a single OpenAI-compatible endpoint to access leading text, image, video, and audio models including GPT, Claude, Gemini, Seedance, Veo, Kling, HappyWan, Nano Banana, MiniMax, and more.

- **Documentation**: [docs.qingbo.dev](https://docs.qingbo.dev)
- **Portal & Model Market**: [wave.qingbo.ai](https://wave.qingbo.ai)
- **Console & API Keys**: [wave.qingbo.ai/dashboard/keys](https://wave.qingbo.ai/dashboard/keys)
- **API Base URL**: `https://api.qingbo.ai/v1`

## Features

- **OpenAI Compatible** — Drop-in replacement for OpenAI SDK, just change the `base_url`
- **Multi-Model Access** — One API key for text, image, video, and audio generation models
- **Unified Task System** — Async task management for image, video, and music generation via `/v1/tasks`, with fail-closed capability validation and `X-WaveAPI-Max-Cost-USD` budget protection
- **Real-Time Pricing & Quote** — Live USD quote via `/api/qingbo/portal/quote` and bounded spend-quote via `/waveapi/public/spend_quote`
- **Multi-Language Docs** — Available in Simplified Chinese and English

## Documentation Structure

```
cn/          # Simplified Chinese (primary)
en/          # English
```

Each language contains:
- **Docs** — Getting started, authentication, core concepts (sync/async, task system, streaming)
- **API Reference** — Text generation, image generation, video generation, audio, tools, task management

## Development

```bash
pnpm install
npx mint dev
```

Preview at `http://localhost:3000`.

## Tech Stack

Built with [Mintlify](https://mintlify.com) using the `maple` theme.

## License

Proprietary. All rights reserved.
