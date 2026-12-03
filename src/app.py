from fastapi import FastAPI


app = FastAPI(
    title="My FastAPI Application",
    description="A simple FastAPI application for managing expenses",
    version="1.0.0"
)


@app.get("/")
def read_root():
    return {"message": "Welcome to the FastAPI application!"}

@app.get("/health")
def read_health():
    return {"status": "app is healthy"}

