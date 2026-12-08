import os 
import uvicorn
from src.app import app


def main():
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("src.app:app", host="0.0.0.0", port=port, reload=True)



if __name__ == "__main__":
    main()
