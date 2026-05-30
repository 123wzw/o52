from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "ClipSync"
    elasticsearch_url: str = "http://localhost:9200"
    elasticsearch_index: str = "clipsync_entries"
    ws_heartbeat_interval: int = 30
    max_clipboard_size: int = 10 * 1024 * 1024

    class Config:
        env_file = ".env"


settings = Settings()
