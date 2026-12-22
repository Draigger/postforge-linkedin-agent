# PostForge

Turns a rough idea into a finished LinkedIn post, checks it, and publishes it only after you approve.

![PostForge showing a post and the "see more" line](docs/screenshot.png)

## What it does

- Writes one post in a proven shape: hook, problem, shift, steps, and an optional invitation to comment.
- Shows roughly where LinkedIn hides the text behind "see more".
- Checks length (120 to 220 words), hashtags (5 at most), numbers you did not supply, and signs of a made-up personal story. If a check fails, it asks the model for one rewrite, then shows you what is left.
- Lets you edit, copy, or publish through LinkedIn's official API.

The checks catch common patterns, not every invented claim. Read the post before publishing.

## Run it

Needs Python 3.12 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS or Linux
pip install -r requirements.txt
uvicorn app.main:app --port 8102
```

Open http://localhost:8102. With no setup it runs in demo mode with a template post.

## Make it sound like you

Edit `profile.md`: who you are, who reads you, and what you believe.

## Connect a free AI model

Copy `.env.example` to `.env`, then choose one:

- **Groq (fast, online):** create a free key at https://console.groq.com/keys and set `GROQ_API_KEY`. Free use has request limits.
- **Ollama (private, offline):** install [Ollama](https://ollama.com), then run `ollama pull qwen3.5:4b`.

## Connect LinkedIn (optional)

1. Create an app at https://www.linkedin.com/developers/apps. LinkedIn asks you to link it to a company page.
2. Add the products "Share on LinkedIn" and "Sign In with LinkedIn using OpenID Connect".
3. Under Auth, add the redirect URL `http://localhost:8102/auth/callback`.
4. Put the client ID and secret in `.env`, restart, and choose **Connect LinkedIn** after writing a post.

The sign-in token is stored in `.data/`, which Git ignores.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```
