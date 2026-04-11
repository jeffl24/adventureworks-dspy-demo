# import asyncio
# import sys

# import uvicorn


# def run_local() -> None:
#     """
#     Run a local instance of the application.
#     @return: None
#     """

#     #This is needed when running reload=False, as the reload option sets up the correct event loop config
#     if sys.platform == "win32":
#         asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

#     uvicorn.run(
#         "src.server.server:app",
#         port=8000,
#         host="127.0.0.1",
#         log_level="debug",
#         reload=False,
#     )


# if __name__ == "__main__":
#     run_local()
