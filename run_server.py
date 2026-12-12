"""Single-command launcher for the Maobidao Skill Agent web app."""

import uvicorn

from backend.config import load_settings


def main() -> None:
    s = load_settings()
    print(f"Starting 猫笔刀 Skill Agent at http://{s.app_host}:{s.app_port}")
    print(f"Loaded .env: {s.env_exists} | Provider: {s.resolved_provider} ({s.llm_model})")
    uvicorn.run("backend.app:app", host=s.app_host, port=s.app_port, reload=False)


if __name__ == "__main__":
    main()
