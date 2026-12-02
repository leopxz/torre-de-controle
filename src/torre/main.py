from fastapi import FastAPI

app = FastAPI(title="Torre de Controle")


@app.get("/health", summary="Verifica se a API está no ar", tags=["sistema"])
def health() -> dict[str, str]:
    return {"status": "ok"}
