# # ruff: noqa: I001, E402
# from dotenv import load_dotenv

# load_dotenv()

# from src.api import protected_routes
# from src.api.response_models import MessageResponse

# # Handle potential circular import for app
# try:
#     import sys
#     import os

#     sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
#     from app import app
# except ImportError:
#     app = None
# from src.app_config.run_local import run_local


# @app.get("/status", response_model=MessageResponse)
# async def status() -> dict:
#     return {"message": "UP"}


# @app.get("/", response_model=MessageResponse)
# async def root() -> dict:
#     return {"message": "Hello VividWorld! version: 8"}


# # add the protected routes to the app
# app.include_router(protected_routes)

# if __name__ == "__main__":
#     run_local()
