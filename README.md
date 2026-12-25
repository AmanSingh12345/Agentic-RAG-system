# Agentic RAG System

Version 1.0.0. Built for lab purposes.

Ask questions about a GitHub repository and get answers with citations. Everything runs on your own machine with
Docker: the language models, the vector database and web search. External sources are only ever read.

How it works: [ARCHITECTURE.md](ARCHITECTURE.md)

## Lab procedure

### 0. What you need

- Docker Desktop (running) and Git
- At least 8 GB of memory for Docker, and roughly 20 GB of free disk for images and models
- Internet access (first build, model downloads, GitHub and web search)
- Free ports: 5173, 8001, 5433, 6333, 6334, 6379, 8080, 11434

Commands below are for Git Bash, Linux or macOS. Run them from the project folder.

### 1. Get the code

```bash
git clone https://github.com/AmanSingh12345/Agentic-RAG-system.git
cd Agentic-RAG-system
cp .env.example .env
```

### 2. Fill in the secrets in `.env`

Set `JWT_SECRET`, `POSTGRES_PASSWORD`, `QDRANT_API_KEY` and `SEARXNG_SECRET`. Generate each value with:

```bash
docker run --rm python:3.11-slim python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use a different value for each, and delete the `# ...` comment on a line when you fill it in. The keys under
`# --- Optional ---` can stay empty. `GITHUB_TOKEN` is needed only for private repositories: use a fine-grained
token with **Contents: Read-only** and nothing else. Never commit `.env`.

### 3. Build and start

```bash
docker compose up -d --build
docker compose ps
```

The first build downloads several GB and can take 20 minutes or more.

### 4. Create the database tables

```bash
docker compose exec backend alembic upgrade head
docker compose restart backend
```

### 5. Download the models

```bash
docker exec rag_ollama ollama pull qwen2.5:0.5b   # grading, rewriting, judging
docker exec rag_ollama ollama pull qwen2.5:1.5b   # standard answers
docker exec rag_ollama ollama pull qwen2.5:3b     # complex or uncited answers
```

### 6. Create the admin account

```bash
docker compose exec backend python -m app.cli --email you@example.com
```

Type a password of at least 12 characters when asked.

### 7. Log in and add a repository

1. Open http://localhost:5173 and log in.
2. On **Sources**, add a repository, for example owner `argoproj`, repository `argocd-example-apps`.
3. Approve it. Nothing is fetched before an admin approves.
4. Wait until the status is **ready**. Start with a small repository; large ones take hours.

### 8. Ask questions

On **Chat**, select the repository and try:

| Question | What you should see |
|---|---|
| what is this repository about? | An answer from the README |
| what is argo roll out? | An answer with a citation such as `[E1]` |
| what is argoCD? | Possibly a request to search external websites |
| how old are you? | "Sorry, I can help only with topics related to the repository." |

The first answer is slow while the search and verification models download. Answers from a small model on CPU vary,
so your results may differ.

### 9. Review held answers

Low-confidence answers wait on the **Reviews** page, where an admin or reviewer approves, edits or rejects them.
**Usage** shows the token ledger.

### 10. Stop, restart, reset

```bash
docker compose stop        # stop
docker compose up -d       # start again
docker compose down -v     # delete all data, including downloaded models
```

## Run the tests

```bash
docker compose exec backend python -m pytest tests/unit -q
```

## Troubleshooting

| Problem | Fix |
|---|---|
| "Site can't be reached" | Check Docker Desktop is running, then `docker compose ps` |
| A container will not start: port in use | Another program holds the port; stop it or change the left-hand number in `docker-compose.yml`. For the backend, change `VITE_API_BASE_URL` to match |
| "Something went wrong" at login | `VITE_API_BASE_URL` in `.env` must be the backend address; then `docker compose up -d --force-recreate frontend` |
| Changed `.env` but nothing happens | `docker compose up -d` (a plain restart does not reload it) |
| Source shows "failed" after a restart | Indexing does not resume; delete the source and add it again |
| Backend errors | `docker compose logs backend --tail 100` |

## Known limits

- Indexing cannot resume after a restart, and large repositories take hours on a CPU.
- Only GitHub repositories can be added in the app. PDF and image parsing exists in code but has no upload screen.
- The admin command creates admin accounts only; there is no screen for adding reviewer or user accounts.
- A small local model can be wrong. Check important answers against the cited files.

This is a lab setup with development servers. Do not expose it to the internet as it is.
