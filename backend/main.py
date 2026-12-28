from fastapi import FastAPI

app = FastAPI(title="Gestão de demandas")

@app.get("/health")
def health():
    return {"status": "ok"}
