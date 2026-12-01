import uvicorn

from gtmlab_agent.app import create_app

if __name__ == "__main__":
    # keep-alive above the ALB idle timeout (design §8)
    uvicorn.run(create_app(), host="0.0.0.0", port=8000, timeout_keep_alive=320)
