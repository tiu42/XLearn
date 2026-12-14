from fastapi import FastAPI

app = FastAPI(title="XLearn API")

@app.get("/health")
def health():
    return {"status":"ok"}