import pytest
import os

# Set minimal env vars so Settings doesn't fail on missing required fields
os.environ.setdefault("SLACK_BOT_TOKEN", "xoxb-test")
os.environ.setdefault("SLACK_APP_TOKEN", "xapp-test")
os.environ.setdefault("SLACK_SIGNING_SECRET", "test-secret")
os.environ.setdefault("MOHAN_SLACK_USER_ID", "U12345")
os.environ.setdefault("OPENAI_API_KEY", "sk-test")
