"""Start the server: python -m network"""

import uvicorn

from network.app import create_app
from network.config import load_settings

if __name__ == "__main__":
    settings = load_settings()
    # 127.0.0.1 means only this computer can connect.
    uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.port,
                access_log=False)
